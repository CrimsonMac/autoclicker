"""Windows backend: SendInput, low-level hooks, RegisterHotKey."""

from ...core.keys import from_windows_scan
from . import win32
from .hotkeys import Hotkeys
from .inject import Injector
from .recorder import Recorder

__all__ = ["Hotkeys", "Inhibitor", "Injector", "Recorder"]

NAME = "windows"
HOTKEY_HINT = "Work everywhere, even in games. Pick keys no other program uses."


class Inhibitor:
    """Keep the PC awake and the display on while running."""

    def __init__(self):
        self.active = False

    def acquire(self, reason: str) -> None:
        win32.kernel32.SetThreadExecutionState(
            win32.ES_CONTINUOUS | win32.ES_SYSTEM_REQUIRED | win32.ES_DISPLAY_REQUIRED
        )
        self.active = True

    def release(self) -> None:
        if self.active:
            win32.kernel32.SetThreadExecutionState(win32.ES_CONTINUOUS)
            self.active = False


def init() -> None:
    pass


def scan_to_code(native_scan_code: int):
    """Qt's native scan code on Windows: the scan code, with 0x100 set for E0 keys."""
    return from_windows_scan(native_scan_code & 0xFF, bool(native_scan_code & 0x100))


def cursor_pos():
    return win32.cursor_pos()


def access(inj: Injector, recorder: Recorder, hotkeys: Hotkeys) -> list[dict]:
    return [
        {
            "title": "Clicking and typing",
            "ok": inj.ready,
            "detail": "Ready" if inj.ready else f"Unavailable: {inj.error}",
            "action": None,
        },
        {"title": "Recording macros", "ok": True, "detail": "Ready", "action": None},
        {
            "title": "Global hotkeys",
            "ok": hotkeys.available and not hotkeys.error,
            "detail": hotkeys.error or ("Registered" if hotkeys.available else "Not registered"),
            "action": None,
        },
        {
            "title": "Programs running as administrator",
            "ok": True,
            "detail": "Windows blocks input into them unless Autoclicker also runs as administrator.",
            "action": None,
        },
    ]


def grant(parent, done) -> None:
    done(True)
