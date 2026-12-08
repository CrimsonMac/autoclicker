"""Linux: virtual pointer and keyboard on /dev/uinput.

The pointer reports absolute coordinates, which the compositor maps onto the
whole desktop (all monitors, logical pixels). That makes "click at x, y" exact
on Wayland without asking the compositor for anything.
"""

import threading
import time

from evdev import AbsInfo, UInput
from evdev import ecodes as e

ABS_MAX = 65535
DEVICE_PREFIX = "Autoclicker "

BUTTONS = {
    "left": e.BTN_LEFT,
    "right": e.BTN_RIGHT,
    "middle": e.BTN_MIDDLE,
    "back": e.BTN_SIDE,
    "forward": e.BTN_EXTRA,
}
BUTTON_BY_CODE = {code: name for name, code in BUTTONS.items()}


class _UInput(UInput):
    """UInput that doesn't wait to open its own /dev/input node.

    python-evdev polls up to 2 s for the new event node to become readable,
    which never happens without read access to input devices (and isn't needed
    to write events).
    """

    def _find_device(self, fd):
        return None


class Injector:
    def __init__(self):
        self._lock = threading.RLock()
        self._pointer = None
        self._keyboard = None
        self._layout = (0, 0, 1, 1)
        self._held_keys: set[int] = set()
        self._held_buttons: set[int] = set()
        self._wheel = [0, 0]
        self._last_abs = (0, 0)  # the kernel's state for our axes; uinput starts at 0
        self.error: str | None = None

    @property
    def ready(self) -> bool:
        return self._pointer is not None and self._keyboard is not None

    def open(self) -> bool:
        if self.ready:
            return True
        try:
            self._pointer = _UInput(
                {
                    e.EV_KEY: list(BUTTONS.values()),
                    e.EV_ABS: [
                        (e.ABS_X, AbsInfo(0, 0, ABS_MAX, 0, 0, 0)),
                        (e.ABS_Y, AbsInfo(0, 0, ABS_MAX, 0, 0, 0)),
                    ],
                    e.EV_REL: [e.REL_WHEEL, e.REL_HWHEEL, e.REL_WHEEL_HI_RES, e.REL_HWHEEL_HI_RES],
                },
                name=DEVICE_PREFIX + "Pointer",
            )
            self._keyboard = _UInput({e.EV_KEY: list(range(1, 256))}, name=DEVICE_PREFIX + "Keyboard")
            self.error = None
        except Exception as ex:  # UInputError, PermissionError, missing module
            self.close()
            self.error = str(ex) or ex.__class__.__name__
        return self.ready

    def close(self) -> None:
        with self._lock:
            for dev in (self._pointer, self._keyboard):
                if dev is not None:
                    try:
                        dev.close()
                    except OSError:
                        pass
            self._pointer = self._keyboard = None
            self._last_abs = (0, 0)

    def set_layout(self, x: int, y: int, w: int, h: int) -> None:
        self._layout = (x, y, max(w, 1), max(h, 1))

    def prepare(self) -> None:
        """Map the absolute axes onto the current desktop (all screens, logical pixels)."""
        from PyQt6.QtCore import QRect
        from PyQt6.QtGui import QGuiApplication

        rect = QRect()
        for screen in QGuiApplication.screens():
            rect = rect.united(screen.geometry())
        if rect.isValid():
            self.set_layout(rect.x(), rect.y(), rect.width(), rect.height())

    # --- pointer -------------------------------------------------------
    def move(self, x: float, y: float) -> None:
        lx, ly, w, h = self._layout
        # libinput maps an axis value v to v * size / (ABS_MAX + 1). Aim a
        # quarter pixel in so both rounding and truncation land on (x, y).
        ax = min(ABS_MAX, round((min(max(x - lx, 0), w - 1) + 0.25) * (ABS_MAX + 1) / w))
        ay = min(ABS_MAX, round((min(max(y - ly, 0), h - 1) + 0.25) * (ABS_MAX + 1) / h))
        with self._lock:
            if not self._pointer:
                return
            if (ax, ay) == self._last_abs:
                # The kernel drops absolute events that repeat the axis' current
                # value, so after the real mouse moved the cursor, moving back to
                # the same point would do nothing. Step one unit (~0.06 px) away
                # first, so the real position counts as a change.
                self._pointer.write(e.EV_ABS, e.ABS_X, ax - 1 if ax else ax + 1)
                self._pointer.syn()
            self._pointer.write(e.EV_ABS, e.ABS_X, ax)
            self._pointer.write(e.EV_ABS, e.ABS_Y, ay)
            self._pointer.syn()
            self._last_abs = (ax, ay)

    def button(self, button, down: bool) -> None:
        code = BUTTONS.get(button, button)
        with self._lock:
            if not self._pointer:
                return
            self._pointer.write(e.EV_KEY, code, 1 if down else 0)
            self._pointer.syn()
            (self._held_buttons.add if down else self._held_buttons.discard)(code)

    def click(self, button="left", count: int = 1, hold: float = 0.015, gap: float = 0.04) -> None:
        for i in range(count):
            if i:
                time.sleep(gap)
            self.button(button, True)
            time.sleep(hold)
            self.button(button, False)

    def scroll(self, dy: int = 0, dx: int = 0) -> None:
        """Scroll in high-resolution units: 120 = one wheel notch, positive = up/right."""
        with self._lock:
            if not self._pointer:
                return
            for value, hi, lo, idx in ((dy, e.REL_WHEEL_HI_RES, e.REL_WHEEL, 0), (dx, e.REL_HWHEEL_HI_RES, e.REL_HWHEEL, 1)):
                if not value:
                    continue
                self._pointer.write(e.EV_REL, hi, int(value))
                self._wheel[idx] += int(value)
                notches = int(self._wheel[idx] / 120)
                if notches:
                    self._pointer.write(e.EV_REL, lo, notches)
                    self._wheel[idx] -= notches * 120
            self._pointer.syn()

    # --- keyboard ------------------------------------------------------
    def key(self, code: int, down: bool) -> None:
        with self._lock:
            if not self._keyboard:
                return
            self._keyboard.write(e.EV_KEY, int(code), 1 if down else 0)
            self._keyboard.syn()
            (self._held_keys.add if down else self._held_keys.discard)(int(code))

    def tap(self, code: int, hold: float = 0.015) -> None:
        self.key(code, True)
        time.sleep(hold)
        self.key(code, False)

    def release_all(self) -> None:
        for code in list(self._held_buttons):
            self.button(code, False)
        for code in list(self._held_keys):
            self.key(code, False)
