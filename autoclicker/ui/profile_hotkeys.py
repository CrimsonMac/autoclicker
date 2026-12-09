"""Window for giving each clicker profile and macro its own global hotkey."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

from ..core.actions import profile_action
from .settings_page import HotkeyEdit
from .widgets import Card, label, row


class ProfileHotkeysDialog(QDialog):
    hotkey_changed = pyqtSignal(str, int)  # action name, key (0 = none)

    def __init__(self, clicker_profiles: list[tuple[str, str]], macros: list[tuple[str, str]], keys: dict[str, int],
                 block_shortcuts=None, parent=None):
        """`clicker_profiles` and `macros` are (id, name) pairs."""
        super().__init__(parent)
        self.setWindowTitle("Profile hotkeys")
        self.setMinimumSize(460, 420)
        self.resize(500, 560)
        self.edits: dict[str, HotkeyEdit] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 14)
        outer.setSpacing(10)
        hint = label(
            "Give a profile its own key to start it from anywhere, even in a game. Press the key again to stop it. "
            "Starting this way uses the profile's hotkey start delay.", "hint"
        )
        hint.setWordWrap(True)
        outer.addWidget(hint)

        body = QWidget()
        body.setObjectName("hotkeyList")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        for title, kind, items in (("Clicker profiles", "clicker", clicker_profiles), ("Macros", "macro", macros)):
            card = Card(title)
            if not items:
                card.body.addWidget(label("None yet.", "muted"))
            for item_id, name in items:
                action = profile_action(kind, item_id)
                edit = HotkeyEdit(block_shortcuts)
                edit.setKeySequence(QKeySequence(keys.get(action, 0)))
                edit.committed.connect(lambda key, a=action: self.hotkey_changed.emit(a, key))
                self.edits[action] = edit
                caption = QLabel(name)
                caption.setToolTip(name)
                caption.setFixedWidth(230)
                caption.setTextFormat(Qt.TextFormat.PlainText)
                line = row(None, caption, edit)
                card.body.addLayout(line)
            lay.addWidget(card)
        lay.addStretch(1)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(body)
        area.setStyleSheet("QScrollArea, QWidget#hotkeyList { background: transparent; }")
        outer.addWidget(area, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

    def set_keys(self, keys: dict[str, int]) -> None:
        """Show the keys actually in use (a taken key ends up empty)."""
        for action, edit in self.edits.items():
            edit.blockSignals(True)
            edit.setKeySequence(QKeySequence(keys.get(action, 0)))
            edit.blockSignals(False)
