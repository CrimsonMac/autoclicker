"""Linux: macro recording from the real keyboard and mouse (/dev/input/event*).

Buttons, wheel and keys come straight from the kernel devices. Wayland doesn't
tell clients where the cursor is, so its position comes from KWin (kwin.py).
"""

import glob
import os
import select
import threading
import time

from evdev import InputDevice
from evdev import ecodes as e

from .inject import BUTTON_BY_CODE, DEVICE_PREFIX
from .kwin import CursorTracker


def event_nodes() -> list[str]:
    return sorted(glob.glob("/dev/input/event*"))


def can_record() -> bool:
    nodes = event_nodes()
    return bool(nodes) and all(os.access(p, os.R_OK) for p in nodes)


class Recorder:
    def __init__(self):
        self._lock = threading.Lock()
        self._events: list[tuple] = []
        self._devices: list[tuple[InputDevice, bool]] = []
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._offset = 0.0
        self.cursor = CursorTracker()
        self.cursor.moved.connect(self.add_move)
        self.ignore_keys: set[int] = set()
        self.keys = True
        self.mouse = True
        self.started_at = 0.0
        self.warning: str | None = None

    @property
    def active(self) -> bool:
        return self._thread is not None

    def available(self) -> bool:
        return can_record()

    def start(self, keys: bool = True, mouse: bool = True) -> None:
        if self.active:
            return
        self.keys, self.mouse = keys, mouse
        self._devices = []
        for path in event_nodes():
            try:
                dev = InputDevice(path)
            except OSError:
                continue
            if dev.name.startswith(DEVICE_PREFIX):
                dev.close()
                continue
            caps = dev.capabilities()
            key_caps = caps.get(e.EV_KEY, [])
            rel_caps = caps.get(e.EV_REL, [])
            is_keyboard = e.KEY_A in key_caps or e.KEY_ENTER in key_caps
            is_mouse = e.BTN_LEFT in key_caps or e.REL_WHEEL in rel_caps
            if not (is_keyboard or is_mouse):
                dev.close()
                continue
            self._devices.append((dev, e.REL_WHEEL_HI_RES in rel_caps))
        if not self._devices:
            raise PermissionError("No readable keyboard or mouse devices")
        self._events = []
        self._offset = time.time() - time.monotonic()
        self._stop.clear()
        self.started_at = time.monotonic()
        self._thread = threading.Thread(target=self._loop, name="recorder", daemon=True)
        self._thread.start()
        self.warning = None
        if mouse and not self.cursor.start():
            self.warning = "Cursor positions are unavailable; clicks will replay wherever the cursor is."

    def _add(self, *event) -> None:
        with self._lock:
            self._events.append(event)

    def add_move(self, x: int, y: int) -> None:
        if self.active and self.mouse:
            self._add(time.monotonic(), "move", x, y)

    def _loop(self) -> None:
        by_fd = {dev.fd: (dev, hires) for dev, hires in self._devices}
        while not self._stop.is_set() and by_fd:
            try:
                ready, _, _ = select.select(list(by_fd), [], [], 0.1)
            except (OSError, ValueError):
                break
            for fd in ready:
                dev, hires = by_fd[fd]
                try:
                    for ev in dev.read():
                        self._handle(ev, hires)
                except OSError:  # unplugged
                    by_fd.pop(fd, None)

    def _handle(self, ev, hires: bool) -> None:
        t = ev.timestamp() - self._offset
        if ev.type == e.EV_KEY:
            if ev.value == 2:  # autorepeat
                return
            if ev.code in BUTTON_BY_CODE:
                if self.mouse:
                    self._add(t, "button", BUTTON_BY_CODE[ev.code], bool(ev.value))
            elif ev.code < 0x100:
                if self.keys and ev.code not in self.ignore_keys:
                    self._add(t, "key", ev.code, bool(ev.value))
        elif ev.type == e.EV_REL and self.mouse:
            if ev.code == e.REL_WHEEL_HI_RES:
                self._add(t, "scroll", ev.value, 0)
            elif ev.code == e.REL_HWHEEL_HI_RES:
                self._add(t, "scroll", 0, ev.value)
            elif not hires and ev.code == e.REL_WHEEL:
                self._add(t, "scroll", ev.value * 120, 0)
            elif not hires and ev.code == e.REL_HWHEEL:
                self._add(t, "scroll", 0, ev.value * 120)

    def stop(self) -> list[tuple]:
        if not self.active:
            return []
        self._stop.set()
        self._thread.join(1.0)
        self._thread = None
        self.cursor.stop()
        for dev, _ in self._devices:
            try:
                dev.close()
            except OSError:
                pass
        self._devices = []
        with self._lock:
            events = sorted(self._events, key=lambda ev: ev[0])
            self._events = []
        return events

    def shutdown(self) -> None:
        self.stop()
        self.cursor.shutdown()
