from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QPushButton, QStackedWidget, QVBoxLayout, QWidget

from .widgets import Card, KeyCapture, Segmented, TimeFields, dspin, label, row, spin


class ClickerPage(QWidget):
    changed = pyqtSignal()
    pick_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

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
        lay.addStretch(1)

        self.action.changed.connect(self._sync)
        self.position.changed.connect(self._sync)
        for sig in (
            self.interval.changed, self.jitter.valueChanged, self.action.changed, self.button.changed,
            self.click_type.changed, self.key.key_changed, self.position.changed, self.x.valueChanged,
            self.y.valueChanged, self.spread.valueChanged, self.run_time.changed, self.max_clicks.valueChanged,
        ):
            sig.connect(self.changed)
        self._sync()

    def _sync(self, *_):
        self.action_stack.setCurrentIndex(0 if self.action.value() == "mouse" else 1)
        self.fixed.setVisible(self.position.value() == "fixed")

    def set_point(self, x: int, y: int) -> None:
        self.x.setValue(x)
        self.y.setValue(y)
        self.position.set_value("fixed")
        self._sync()
        self.changed.emit()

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
        }

    def set_config(self, c: dict) -> None:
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
        self._sync()

    def validate(self) -> str | None:
        if self.interval.seconds() <= 0:
            return "Set a click interval first."
        if self.action.value() == "key" and self.key.code() is None:
            return "Pick the key to press first."
        return None
