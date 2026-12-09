import copy

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QInputDialog,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.macro import unique_name
from ..core.profile import clicker_profile, new_id
from .run_settings import RunSettingsCard
from .widgets import Card, KeyCapture, Segmented, TimeFields, dspin, label, row, spin


class ClickerPage(QWidget):
    """The clicker settings, kept as named profiles. Everything on the page belongs to the selected profile."""

    changed = pyqtSignal()
    pick_requested = pyqtSignal()
    list_changed = pyqtSignal()  # profiles added, renamed or deleted

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.profiles: list[dict] = [clicker_profile({})]
        self._index = 0
        self._loading = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # Profile selector
        top = QHBoxLayout()
        top.setSpacing(8)
        self.combo = QComboBox()
        self.combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.combo.setToolTip("Clicker profile. Every setting on this page is saved per profile.")
        self.combo.currentIndexChanged.connect(self._on_select)
        top.addWidget(self.combo)
        new_btn = QPushButton("+  New")
        new_btn.clicked.connect(self.new_profile)
        top.addWidget(new_btn)
        more = QPushButton("⋯")
        more.setFixedWidth(40)
        menu = QMenu(more)
        menu.addAction("Rename…", self.rename_profile)
        menu.addAction("Duplicate", self.duplicate_profile)
        menu.addSeparator()
        menu.addAction("Delete…", self.delete_profile)
        more.setMenu(menu)
        top.addWidget(more)
        lay.addLayout(top)

        # Interval
        card = Card("Click interval")
        self.interval = TimeFields(("h", "m", "s", "ms"))
        card.body.addWidget(self.interval)
        self.jitter = dspin(0, 3600, decimals=3, step=0.05, prefix="± ", suffix=" s", width=120)
        self.jitter.setToolTip("Each wait is randomly made up to this much shorter or longer.")
        card.body.addLayout(row("Random offset", self.jitter))
        lay.addWidget(card)

        # Action
        card = Card("Action")
        self.action = Segmented([("mouse", "Mouse click"), ("key", "Key press")])
        card.body.addLayout(row(None, self.action))
        self.action_stack = QStackedWidget()
        mouse = QWidget()
        ml = QVBoxLayout(mouse)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(10)
        self.button = Segmented([("left", "Left"), ("right", "Right"), ("middle", "Middle")])
        self.click_type = Segmented([("single", "Single"), ("double", "Double")])
        ml.addLayout(row("Button", self.button))
        ml.addLayout(row("Click type", self.click_type))
        key = QWidget()
        kl = QVBoxLayout(key)
        kl.setContentsMargins(0, 0, 0, 0)
        self.key = KeyCapture()
        kl.addLayout(row("Key", self.key))
        kl.addStretch(1)
        self.action_stack.addWidget(mouse)
        self.action_stack.addWidget(key)
        card.body.addWidget(self.action_stack)
        lay.addWidget(card)

        # Position
        card = Card("Position")
        self.position = Segmented([("current", "Wherever the cursor is"), ("fixed", "Fixed location")])
        card.body.addLayout(row(None, self.position))
        self.fixed = QWidget()
        fl = QVBoxLayout(self.fixed)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(10)
        self.x = spin(0, 99999, prefix="X  ", width=96)
        self.y = spin(0, 99999, prefix="Y  ", width=96)
        self.pick = QPushButton("⌖  Pick on screen")
        self.pick.clicked.connect(self.pick_requested)
        fl.addLayout(row("Point", self.x, self.y, self.pick))
        self.spread = spin(0, 500, prefix="± ", suffix=" px", width=96)
        self.spread.setToolTip("Click a random spot within this distance of the point.")
        fl.addLayout(row("Random spread", self.spread))
        card.body.addWidget(self.fixed)
        lay.addWidget(card)

        # Stop
        card = Card("Stop after")
        self.run_time = TimeFields(("h", "m", "s"), blank_zero=True)
        card.body.addLayout(row("Run time", self.run_time))
        self.max_clicks = spin(0, 99_999_999, special="–", width=120)
        card.body.addLayout(row("Clicks", self.max_clicks))
        card.body.addWidget(label("Leave both empty to keep going until you stop it.", "hint"))
        lay.addWidget(card)

        self.run = RunSettingsCard()
        lay.addWidget(self.run)
        lay.addStretch(1)

        self.action.changed.connect(self._sync)
        self.position.changed.connect(self._sync)
        for sig in (
            self.interval.changed, self.jitter.valueChanged, self.action.changed, self.button.changed,
            self.click_type.changed, self.key.key_changed, self.position.changed, self.x.valueChanged,
            self.y.valueChanged, self.spread.valueChanged, self.run_time.changed, self.max_clicks.valueChanged,
        ):
            sig.connect(self._edited)
        self.run.changed.connect(self._edited)
        self._fill_combo()

    def _sync(self, *_):
        self.action_stack.setCurrentIndex(0 if self.action.value() == "mouse" else 1)
        self.fixed.setVisible(self.position.value() == "fixed")

    def set_point(self, x: int, y: int) -> None:
        self.x.setValue(x)
        self.y.setValue(y)
        self.position.set_value("fixed")
        self._sync()
        self._edited()

    # --- profiles ------------------------------------------------------
    def set_profiles(self, profiles: list[dict], current_id: str | None) -> None:
        self.profiles = [clicker_profile(p) for p in profiles] or [clicker_profile({})]
        self.profiles.sort(key=lambda p: p["name"].lower())
        self._index = next((i for i, p in enumerate(self.profiles) if p["id"] == current_id), 0)
        self._fill_combo()

    def current(self) -> dict:
        return self.profiles[self._index]

    def _fill_combo(self, select_id: str | None = None) -> None:
        if select_id is not None:
            self._index = next((i for i, p in enumerate(self.profiles) if p["id"] == select_id), 0)
        self.combo.blockSignals(True)
        self.combo.clear()
        for p in self.profiles:
            self.combo.addItem(p["name"])
        self.combo.setCurrentIndex(self._index)
        self.combo.blockSignals(False)
        self.set_config(self.current())
        self.list_changed.emit()

    def select(self, profile_id: str) -> dict | None:
        """Make the profile with this id the current one."""
        idx = next((i for i, p in enumerate(self.profiles) if p["id"] == profile_id), -1)
        if idx >= 0 and idx != self.combo.currentIndex():
            self.combo.setCurrentIndex(idx)
        return self.profiles[idx] if idx >= 0 else None

    def _on_select(self, idx: int) -> None:
        if 0 <= idx < len(self.profiles) and idx != self._index:
            self._index = idx
            self.set_config(self.current())
            self.changed.emit()

    def _edited(self, *_) -> None:
        if self._loading:
            return
        profile = self.current()
        profile.update(self.get_config())
        self.changed.emit()

    def _add(self, profile: dict) -> None:
        self.profiles.append(profile)
        self.profiles.sort(key=lambda p: p["name"].lower())
        self._fill_combo(profile["id"])
        self.changed.emit()

    def new_profile(self) -> None:
        name, ok = QInputDialog.getText(
            self, "New clicker profile", "Name:", text=unique_name([p["name"] for p in self.profiles], "Profile")
        )
        name = name.strip()
        if ok and name:
            self._add(clicker_profile({"name": unique_name([p["name"] for p in self.profiles], name)}))

    def rename_profile(self) -> None:
        p = self.current()
        name, ok = QInputDialog.getText(self, "Rename profile", "Name:", text=p["name"])
        name = name.strip()
        if ok and name and name != p["name"]:
            p["name"] = unique_name([x["name"] for x in self.profiles if x is not p], name)
            self.profiles.sort(key=lambda x: x["name"].lower())
            self._fill_combo(p["id"])
            self.changed.emit()

    def duplicate_profile(self) -> None:
        p = copy.deepcopy(self.current())
        p["id"] = new_id()
        p["name"] = unique_name([x["name"] for x in self.profiles], p["name"] + " copy")
        self._add(p)

    def delete_profile(self) -> None:
        p = self.current()
        if len(self.profiles) == 1:
            QMessageBox.information(self, "Delete profile", "This is the only clicker profile, so it can't be deleted.")
            return
        answer = QMessageBox.question(self, "Delete profile", f"Delete the clicker profile “{p['name']}”? This can't be undone.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.profiles.remove(p)
        self._index = min(self._index, len(self.profiles) - 1)
        self._fill_combo()
        self.changed.emit()

    # --- settings of the current profile --------------------------------
    def get_config(self) -> dict:
        return {
            "interval": self.interval.value(),
            "jitter": self.jitter.value(),
            "action": self.action.value(),
            "button": self.button.value(),
            "click_type": self.click_type.value(),
            "key": self.key.code(),
            "position": self.position.value(),
            "x": self.x.value(),
            "y": self.y.value(),
            "spread": self.spread.value(),
            "run_time": self.run_time.value(),
            "max_clicks": self.max_clicks.value(),
            "run": self.run.value(),
        }

    def set_config(self, c: dict) -> None:
        self._loading = True
        try:
            self._load(c)
        finally:
            self._loading = False

    def _load(self, c: dict) -> None:
        widgets = (self.jitter, self.x, self.y, self.spread, self.max_clicks)
        for w in widgets:
            w.blockSignals(True)
        self.interval.set_value(c["interval"])
        self.jitter.setValue(float(c["jitter"]))
        self.action.set_value(c["action"])
        self.button.set_value(c["button"])
        self.click_type.set_value(c["click_type"])
        self.key.set_code(c["key"])
        self.position.set_value(c["position"])
        self.x.setValue(int(c["x"]))
        self.y.setValue(int(c["y"]))
        self.spread.setValue(int(c["spread"]))
        self.run_time.set_value(c["run_time"])
        self.max_clicks.setValue(int(c["max_clicks"]))
        for w in widgets:
            w.blockSignals(False)
        self.run.set_value(c.get("run"))
        self._sync()

    def validate(self) -> str | None:
        if self.interval.seconds() <= 0:
            return "Set a click interval first."
        if self.action.value() == "key" and self.key.code() is None:
            return "Pick the key to press first."
        return None
