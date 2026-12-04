"""Linux backend: uinput for input, evdev + KWin for recording, kglobalaccel for hotkeys."""

import shlex
from pathlib import Path

from PyQt6.QtCore import QProcess
from PyQt6.QtDBus import QDBusConnection

from ... import APP_ID
from .hotkeys import Hotkeys
from .inhibit import Inhibitor
from .inject import Injector
from .recorder import Recorder, can_record

__all__ = ["Hotkeys", "Inhibitor", "Injector", "Recorder"]

NAME = "linux"
HOTKEY_HINT = "Work everywhere, even in games. Also listed in System Settings → Shortcuts."
RULES_SOURCE = Path(__file__).resolve().parent / "70-autoclicker.rules"
RULES_FILE = "/etc/udev/rules.d/70-autoclicker.rules"


def init() -> None:
    # KWin's cursor script calls back into this name; failure only affects recording.
    QDBusConnection.sessionBus().registerService(APP_ID)


def scan_to_code(native_scan_code: int):
    """Qt's native scan code is the XKB keycode: the input event code plus 8."""
    code = native_scan_code - 8
    return code if code > 0 else None


def cursor_pos():
    return None  # Wayland doesn't expose it; the picker uses Qt's coordinates


def access(inj: Injector, recorder: Recorder, hotkeys: Hotkeys) -> list[dict]:
    rec_ok = can_record()
    cursor_err = recorder.cursor.error
    return [
        {
            "title": "Clicking and typing",
            "ok": inj.ready,
            "detail": "Ready" if inj.ready else f"Can't create virtual input devices: {inj.error}",
            "action": None if inj.ready else "Allow…",
        },
        {
            "title": "Recording macros",
            "ok": rec_ok,
            "detail": "Ready" if rec_ok else "Needs one-time access to read your keyboard and mouse.",
            "action": None if rec_ok else "Allow…",
        },
        {
            "title": "Global hotkeys",
            "ok": hotkeys.available,
            "detail": "Registered with KDE" if hotkeys.available else f"Unavailable: {hotkeys.error}",
            "action": None,
        },
        {
            "title": "Cursor position (KWin)",
            "ok": cursor_err is None,
            "detail": "Used while recording" if cursor_err is None else cursor_err,
            "action": None,
        },
    ]


def grant(parent, done) -> None:
    """Install the udev rule with pkexec; calls done(ok) when finished."""
    script = (
        f"install -Dm644 {shlex.quote(str(RULES_SOURCE))} {RULES_FILE} && "
        "udevadm control --reload-rules && "
        "udevadm trigger --action=change --subsystem-match=input --subsystem-match=misc && "
        "udevadm settle --timeout=5"
    )
    proc = QProcess(parent)

    def finished(code, _status):
        proc.deleteLater()
        done(code == 0)

    proc.finished.connect(finished)
    proc.start("pkexec", ["/bin/sh", "-c", script])
