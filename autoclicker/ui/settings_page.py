from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QKeySequenceEdit, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import __version__
from ..core.actions import ACTIONS
from ..platform import backend
from .theme import OK, WARN
from .widgets import Card, label, row, spin


class HotkeyEdit(QKeySequenceEdit):
    """Single-key shortcut editor that pauses global shortcuts while focused."""

    committed = pyqtSignal(int)

    def __init__(self, on_focus=None, parent=None):
        super().__init__(parent)
        self.setMaximumSequenceLength(1)
        self.setClearButtonEnabled(True)
        self._on_focus = on_focus
        self.editingFinished.connect(self._commit)
        self.setFixedWidth(150)

    def _commit(self):
        seq = self.keySequence()
        self.committed.emit(seq[0].toCombined() if seq.count() else 0)

    def focusInEvent(self, event):  # noqa: N802
        if self._on_focus:
            self._on_focus(True)
        super().focusInEvent(event)

    def focusOutEvent(self, event):  # noqa: N802
        if self._on_focus:
            self._on_focus(False)
        super().focusOutEvent(event)


class StatusRow(QWidget):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.dot = QLabel("●")
        self.dot.setFixedWidth(14)
        lay.addWidget(self.dot)
        text = QVBoxLayout()
        text.setSpacing(1)
        self.title = QLabel(title)
        self.detail = label("", "caption")
        self.detail.setWordWrap(True)
        text.addWidget(self.title)
        text.addWidget(self.detail)
        lay.addLayout(text, 1)
        self.action = QPushButton()
        self.action.hide()
        lay.addWidget(self.action)

    def set_state(self, ok: bool, detail: str) -> None:
        self.dot.setStyleSheet(f"color: {OK if ok else WARN};")
        self.detail.setText(detail)


class SettingsPage(QWidget):
    behaviour_changed = pyqtSignal()
    hotkey_changed = pyqtSignal(str, int)
    grant_requested = pyqtSignal()
    check_updates_requested = pyqtSignal()
    profile_hotkeys_requested = pyqtSignal()

    def __init__(self, block_shortcuts=None, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        card = Card("Hotkeys")
        card.body.addWidget(label(backend.HOTKEY_HINT, "hint"))
        self.hotkeys: dict[str, HotkeyEdit] = {}
        for name, (title, _) in ACTIONS.items():
            edit = HotkeyEdit(block_shortcuts)
            edit.committed.connect(lambda key, n=name: self.hotkey_changed.emit(n, key))
            self.hotkeys[name] = edit
            card.body.addLayout(row(title.replace(" / ", "/"), edit, caption_width=190))
        lay.addWidget(card)

        card = Card("Profile hotkeys")
        self.profile_hotkeys = QPushButton("Set up…")
        self.profile_hotkeys.setToolTip("Give each clicker profile and macro its own key that starts it from anywhere.")
        self.profile_hotkeys.clicked.connect(self.profile_hotkeys_requested)
        card.header.addWidget(self.profile_hotkeys)
        lay.addWidget(card)

        card = Card("Global delays")
        hint = label("Used by every clicker profile and macro. Each one's Run settings can add to these or replace them.", "hint")
        hint.setWordWrap(True)
        card.body.addWidget(hint)
        self.start_delay = spin(0, 3600, suffix=" s", special="0 s", width=90)
        self.start_delay.setToolTip("Countdown when you start with the on-screen button, so you can move the cursor first.")
        card.body.addLayout(row("Start delay (button)", self.start_delay, caption_width=190))
        self.hotkey_delay = spin(0, 3600, suffix=" s", special="0 s", width=90)
        self.hotkey_delay.setToolTip(
            "Wait this long after the clicker or play hotkey before starting, e.g. to turn the screens off first. "
            "Press the hotkey again to cancel. Recording always starts immediately."
        )
        card.body.addLayout(row("Start delay (hotkey)", self.hotkey_delay, caption_width=190))
        lay.addWidget(card)

        card = Card("Behaviour")
        self.hold = spin(1, 1000, suffix=" ms", width=90)
        self.hold.setToolTip(
            "How long each click or key press is held down. Raise it if a game misses clicks. "
            "A profile can set its own."
        )
        card.body.addLayout(row("Click hold time", self.hold, caption_width=190))
        self.keep_awake = QCheckBox("Keep the PC awake and unlocked while running")
        self.minimize = QCheckBox("Hide the window while running or recording (it stays in the tray)")
        card.body.addWidget(self.keep_awake)
        card.body.addWidget(self.minimize)
        lay.addWidget(card)
        for sig in (
            self.start_delay.valueChanged,
            self.hotkey_delay.valueChanged,
            self.hold.valueChanged,
            self.keep_awake.toggled,
            self.minimize.toggled,
        ):
            sig.connect(self.behaviour_changed)

        card = Card("Updates")
        self.check_updates = QCheckBox("Check for a new version when Autoclicker starts")
        self.check_updates.setToolTip("Asks GitHub for the latest release once at start. Nothing else is sent.")
        self.check_updates.toggled.connect(self.behaviour_changed)
        check_now = QPushButton("Check now")
        check_now.clicked.connect(self.check_updates_requested)
        line = QHBoxLayout()
        line.addWidget(self.check_updates)
        line.addStretch(1)
        line.addWidget(check_now)
        card.body.addLayout(line)
        lay.addWidget(card)

        card = Card("Access")
        self._access_card = card
        self._access_rows: list[StatusRow] = []
        lay.addWidget(card)

        lay.addWidget(label(f"Autoclicker {__version__}", "caption"))
        lay.addStretch(1)

    def set_behaviour(self, b: dict) -> None:
        for w in (self.start_delay, self.hotkey_delay, self.hold, self.keep_awake, self.minimize):
            w.blockSignals(True)
        self.start_delay.setValue(int(b["start_delay"]))
        self.hotkey_delay.setValue(int(b["hotkey_delay"]))
        self.hold.setValue(int(b["hold_ms"]))
        self.keep_awake.setChecked(bool(b["keep_awake"]))
        self.minimize.setChecked(bool(b["minimize_on_start"]))
        self.check_updates.blockSignals(True)
        self.check_updates.setChecked(bool(b.get("check_updates", True)))
        self.check_updates.blockSignals(False)
        for w in (self.start_delay, self.hotkey_delay, self.hold, self.keep_awake, self.minimize):
            w.blockSignals(False)

    def behaviour(self) -> dict:
        return {
            "start_delay": self.start_delay.value(),
            "hotkey_delay": self.hotkey_delay.value(),
            "hold_ms": self.hold.value(),
            "keep_awake": self.keep_awake.isChecked(),
            "minimize_on_start": self.minimize.isChecked(),
            "check_updates": self.check_updates.isChecked(),
        }

    def set_access(self, rows: list[dict]) -> None:
        while len(self._access_rows) < len(rows):
            row_widget = StatusRow("")
            row_widget.action.clicked.connect(self.grant_requested)
            self._access_card.body.addWidget(row_widget)
            self._access_rows.append(row_widget)
        for widget, info in zip(self._access_rows, rows):
            widget.title.setText(info["title"])
            widget.set_state(info["ok"], info["detail"])
            widget.action.setVisible(bool(info.get("action")))
            if info.get("action"):
                widget.action.setText(info["action"])
        for widget in self._access_rows[len(rows):]:
            widget.hide()

    def set_hotkeys(self, keys: dict[str, int]) -> None:
        for name, edit in self.hotkeys.items():
            edit.blockSignals(True)
            edit.setKeySequence(QKeySequence(keys.get(name, 0)))
            edit.blockSignals(False)
