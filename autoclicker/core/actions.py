"""The global hotkey actions and helpers shared by the hotkey backends."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence

from .keys import code_from_qt_name

ACTIONS = {
    "toggle-clicker": ("Start / stop clicker", Qt.Key.Key_F6),
    "toggle-record": ("Start / stop macro recording", Qt.Key.Key_F7),
    "toggle-macro": ("Play / stop macro", Qt.Key.Key_F8),
}


# Hotkeys that start one profile: "run-clicker:<profile id>" and "run-macro:<macro id>".
PROFILE_PREFIXES = ("run-clicker:", "run-macro:")


def profile_action(kind: str, profile_id: str) -> str:
    return f"run-{kind}:{profile_id}"


def parse_profile_action(name: str):
    """("clicker" | "macro", id) for a profile hotkey, else None."""
    for prefix in PROFILE_PREFIXES:
        if name.startswith(prefix) and len(name) > len(prefix):
            return prefix[4:-1], name[len(prefix):]
    return None


def key_text(key: int) -> str:
    return QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText) if key else ""


def key_code(key: int):
    """Key code of a hotkey's main key, so recordings can leave it out."""
    if not key:
        return None
    return code_from_qt_name(QKeySequence(key).toString(QKeySequence.SequenceFormat.PortableText))
