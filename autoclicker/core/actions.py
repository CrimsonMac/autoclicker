"""The global hotkey actions and helpers shared by the hotkey backends."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence

from .keys import code_from_qt_name

ACTIONS = {
    "toggle-clicker": ("Start / stop clicker", Qt.Key.Key_F6),
    "toggle-record": ("Start / stop macro recording", Qt.Key.Key_F7),
    "toggle-macro": ("Play / stop macro", Qt.Key.Key_F8),
}


def key_text(key: int) -> str:
    return QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText) if key else ""


def key_code(key: int):
    """Key code of a hotkey's main key, so recordings can leave it out."""
    if not key:
        return None
    return code_from_qt_name(QKeySequence(key).toString(QKeySequence.SequenceFormat.PortableText))
