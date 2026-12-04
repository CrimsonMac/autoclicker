"""Windows: clicks, keys and scrolling with SendInput.

Positions are physical desktop pixels (the process is per-monitor DPI aware
through Qt), mapped onto the whole virtual desktop so every monitor works.
Keys go out as scan codes, which games read more reliably than virtual keys.
"""

import threading
import time

from ...core.keys import WIN_VK, to_windows_scan
from . import win32 as w

_BUTTONS = {
    "left": (w.MOUSEEVENTF_LEFTDOWN, w.MOUSEEVENTF_LEFTUP, 0),
    "right": (w.MOUSEEVENTF_RIGHTDOWN, w.MOUSEEVENTF_RIGHTUP, 0),
    "middle": (w.MOUSEEVENTF_MIDDLEDOWN, w.MOUSEEVENTF_MIDDLEUP, 0),
    "back": (w.MOUSEEVENTF_XDOWN, w.MOUSEEVENTF_XUP, w.XBUTTON1),
    "forward": (w.MOUSEEVENTF_XDOWN, w.MOUSEEVENTF_XUP, w.XBUTTON2),
}


class Injector:
    def __init__(self):
        self._lock = threading.RLock()
        self._held_keys: set[int] = set()
        self._held_buttons: set[str] = set()
        self.error: str | None = None
        self.ready = False

    def open(self) -> bool:
        self.ready = True
        return True

    def close(self) -> None:
        self.ready = False

    def prepare(self) -> None:
        pass  # the virtual desktop is read on every move

    def move(self, x: float, y: float) -> None:
        vx, vy, vw, vh = w.virtual_screen()
        nx = int((min(max(x - vx, 0), vw - 1) + 0.5) * 65536 / max(vw, 1))
        ny = int((min(max(y - vy, 0), vh - 1) + 0.5) * 65536 / max(vh, 1))
        flags = w.MOUSEEVENTF_MOVE | w.MOUSEEVENTF_ABSOLUTE | w.MOUSEEVENTF_VIRTUALDESK
        with self._lock:
            w.send(w.mouse_input(flags, min(nx, 65535), min(ny, 65535)))

    def button(self, button: str, down: bool) -> None:
        if button not in _BUTTONS:
            return
        down_flag, up_flag, data = _BUTTONS[button]
        with self._lock:
            w.send(w.mouse_input(down_flag if down else up_flag, data=data))
            (self._held_buttons.add if down else self._held_buttons.discard)(button)

    def click(self, button="left", count: int = 1, hold: float = 0.015, gap: float = 0.04) -> None:
        for i in range(count):
            if i:
                time.sleep(gap)
            self.button(button, True)
            time.sleep(hold)
            self.button(button, False)

    def scroll(self, dy: int = 0, dx: int = 0) -> None:
        """Same units as Windows: 120 = one wheel notch, positive = up/right."""
        with self._lock:
            if dy:
                w.send(w.mouse_input(w.MOUSEEVENTF_WHEEL, data=int(dy)))
            if dx:
                w.send(w.mouse_input(w.MOUSEEVENTF_HWHEEL, data=int(dx)))

    def key(self, code: int, down: bool) -> None:
        code = int(code)
        scan = to_windows_scan(code)
        if scan is None:
            if code not in WIN_VK:
                return
            event = w.key_input(vk=WIN_VK[code], flags=0 if down else w.KEYEVENTF_KEYUP)
        else:
            flags = w.KEYEVENTF_SCANCODE | (w.KEYEVENTF_EXTENDEDKEY if scan[1] else 0)
            if not down:
                flags |= w.KEYEVENTF_KEYUP
            event = w.key_input(scan=scan[0], flags=flags)
        with self._lock:
            w.send(event)
            (self._held_keys.add if down else self._held_keys.discard)(code)

    def tap(self, code: int, hold: float = 0.015) -> None:
        self.key(code, True)
        time.sleep(hold)
        self.key(code, False)

    def release_all(self) -> None:
        for button in list(self._held_buttons):
            self.button(button, False)
        for code in list(self._held_keys):
            self.key(code, False)
