"""Windows: macro recording with low-level mouse and keyboard hooks.

The hooks run on their own thread with a message loop, as Windows requires.
They see the cursor position directly, and skip events Autoclicker sent itself.
"""

import ctypes
import threading
import time

from ...core.keys import from_windows_scan
from . import win32 as w

_BUTTON_MESSAGES = {
    w.WM_LBUTTONDOWN: ("left", True),
    w.WM_LBUTTONUP: ("left", False),
    w.WM_RBUTTONDOWN: ("right", True),
    w.WM_RBUTTONUP: ("right", False),
    w.WM_MBUTTONDOWN: ("middle", True),
    w.WM_MBUTTONUP: ("middle", False),
}
_KEY_DOWN = (w.WM_KEYDOWN, w.WM_SYSKEYDOWN)


class Recorder:
    def __init__(self):
        self._lock = threading.Lock()
        self._events: list[tuple] = []
        self._held: set[int] = set()
        self._thread: threading.Thread | None = None
        self._tid = 0
        self._ready = threading.Event()
        self._error: str | None = None
        self._procs = ()
        self.ignore_keys: set[int] = set()
        self.keys = True
        self.mouse = True
        self.started_at = 0.0
        self.warning: str | None = None

    @property
    def active(self) -> bool:
        return self._thread is not None

    def available(self) -> bool:
        return True

    def start(self, keys: bool = True, mouse: bool = True) -> None:
        if self.active:
            return
        self.keys, self.mouse = keys, mouse
        self._events, self._held, self._error = [], set(), None
        self._ready.clear()
        self.started_at = time.monotonic()
        self._thread = threading.Thread(target=self._run, name="recorder", daemon=True)
        self._thread.start()
        self._ready.wait(2.0)
        if self._error:
            self.stop()
            raise PermissionError(self._error)

    def _add(self, *event) -> None:
        with self._lock:
            self._events.append(event)

    def _run(self) -> None:
        self._tid = w.kernel32.GetCurrentThreadId()
        w.ensure_message_queue()
        module = w.kernel32.GetModuleHandleW(None)
        mouse_proc, key_proc = w.HOOKPROC(self._on_mouse), w.HOOKPROC(self._on_key)
        self._procs = (mouse_proc, key_proc)  # keep the callbacks alive
        hooks = []
        if self.mouse:
            hooks.append(w.user32.SetWindowsHookExW(w.WH_MOUSE_LL, mouse_proc, module, 0))
        if self.keys:
            hooks.append(w.user32.SetWindowsHookExW(w.WH_KEYBOARD_LL, key_proc, module, 0))
        if not all(hooks):
            self._error = f"Couldn't install input hooks (error {ctypes.get_last_error()})"
        self._ready.set()
        msg = w.W.MSG()
        while not self._error and w.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        for hook in hooks:
            if hook:
                w.user32.UnhookWindowsHookEx(hook)

    def _on_mouse(self, n_code, wparam, lparam):
        if n_code >= 0:
            try:
                info = ctypes.cast(lparam, ctypes.POINTER(w.MSLLHOOKSTRUCT)).contents
                if info.dwExtraInfo != w.EXTRA_INFO:
                    self._mouse_event(wparam, info)
            except Exception:  # never break the system's input chain
                pass
        return w.user32.CallNextHookEx(None, n_code, wparam, lparam)

    def _mouse_event(self, message: int, info) -> None:
        t = time.monotonic()
        x, y = info.pt.x, info.pt.y
        if message == w.WM_MOUSEMOVE:
            self._add(t, "move", x, y)
        elif message in _BUTTON_MESSAGES:
            self._add(t, "move", x, y)
            self._add(t, "button", *_BUTTON_MESSAGES[message])
        elif message in (w.WM_XBUTTONDOWN, w.WM_XBUTTONUP):
            which = (info.mouseData >> 16) & 0xFFFF
            name = "back" if which == w.XBUTTON1 else "forward"
            self._add(t, "move", x, y)
            self._add(t, "button", name, message == w.WM_XBUTTONDOWN)
        elif message == w.WM_MOUSEWHEEL:
            self._add(t, "scroll", w.hiword_signed(info.mouseData), 0)
        elif message == w.WM_MOUSEHWHEEL:
            self._add(t, "scroll", 0, w.hiword_signed(info.mouseData))

    def _on_key(self, n_code, wparam, lparam):
        if n_code >= 0:
            try:
                info = ctypes.cast(lparam, ctypes.POINTER(w.KBDLLHOOKSTRUCT)).contents
                if info.dwExtraInfo != w.EXTRA_INFO:
                    self._key_event(wparam, info)
            except Exception:
                pass
        return w.user32.CallNextHookEx(None, n_code, wparam, lparam)

    def _key_event(self, message: int, info) -> None:
        code = from_windows_scan(info.scanCode, bool(info.flags & w.LLKHF_EXTENDED), info.vkCode)
        if code is None or code in self.ignore_keys:
            return
        down = message in _KEY_DOWN
        if down:
            if code in self._held:  # autorepeat
                return
            self._held.add(code)
        else:
            self._held.discard(code)
        self._add(time.monotonic(), "key", code, down)

    def stop(self) -> list[tuple]:
        if not self.active:
            return []
        if self._tid:
            w.user32.PostThreadMessageW(self._tid, w.WM_QUIT, 0, 0)
        self._thread.join(2.0)
        self._thread = None
        self._tid = 0
        with self._lock:
            events = sorted(self._events, key=lambda ev: ev[0])
            self._events = []
        return events

    def shutdown(self) -> None:
        self.stop()
