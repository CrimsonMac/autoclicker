"""The "Run settings" card shared by clicker profiles and macros."""

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QCheckBox

from ..core.profile import MAX_DELAY_S, MAX_HOLD_MS, combine_delay, run_settings
from .widgets import Card, Segmented, label, row, spin


class RunSettingsCard(Card):
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__("Run settings", parent)
        self._globals = {"start_delay": 3, "hotkey_delay": 0, "hold_ms": 15, "minimize_on_start": True}

        self.mode = Segmented([("add", "Add to global"), ("replace", "Replace global")])
        self.mode.setToolTip(
            "Add: this profile's delays come on top of the global ones in Settings.\n"
            "Replace: only this profile's delays count (0 = start right away)."
        )
        self.body.addLayout(row("Start delay", self.mode))
        # Minimum 0: negative delays can't be typed or stepped to.
        self.start_delay = spin(0, MAX_DELAY_S, suffix=" s", special="0 s", width=90)
        self.start_delay.setToolTip("Seconds before starting from the on-screen button.")
        self.hotkey_delay = spin(0, MAX_DELAY_S, suffix=" s", special="0 s", width=90)
        self.hotkey_delay.setToolTip("Seconds before starting from the hotkey.")
        self.body.addLayout(row("", label("Button", "muted"), self.start_delay, label("Hotkey", "muted"), self.hotkey_delay))
        self.delay_hint = label("", "hint")
        self.delay_hint.setWordWrap(True)
        self.body.addWidget(self.delay_hint)

        self.hold = spin(0, MAX_HOLD_MS, suffix=" ms", special="global", width=110)
        self.hold.setToolTip(
            "How long each click or key press is held down. Empty = the global setting.\n"
            "Recorded presses in a macro keep the time they were really held."
        )
        self.body.addLayout(row("Click hold", self.hold))

        self.window = Segmented([("global", "Global"), ("hide", "Hide"), ("keep", "Keep open")])
        self.window.setToolTip("Hide the window while it runs from the on-screen button?")
        self.body.addLayout(row("Window", self.window))
        self.show_after = QCheckBox("Bring the window back when it finishes")
        self.notify = QCheckBox("Notify me when it finishes while the window is hidden")
        self.body.addWidget(self.show_after)
        self.body.addWidget(self.notify)

        self.mode.changed.connect(self._sync)
        for sig in (self.start_delay.valueChanged, self.hotkey_delay.valueChanged):
            sig.connect(self._sync)
        for sig in (
            self.mode.changed, self.start_delay.valueChanged, self.hotkey_delay.valueChanged, self.hold.valueChanged,
            self.window.changed, self.show_after.toggled, self.notify.toggled,
        ):
            sig.connect(self.changed)
        self._sync()

    def set_globals(self, behaviour: dict) -> None:
        self._globals = dict(behaviour)
        self._sync()

    def _sync(self, *_) -> None:
        add = self.mode.value() == "add"
        for box in (self.start_delay, self.hotkey_delay):
            box.setPrefix("+ " if add else "")
            box.setSpecialValueText("+ 0 s" if add else "0 s")  # what 0 (or an empty box) shows
        g = self._globals
        mode = self.mode.value()
        button = combine_delay(g.get("start_delay", 0), self.start_delay.value(), mode)
        hotkey = combine_delay(g.get("hotkey_delay", 0), self.hotkey_delay.value(), mode)

        self.delay_hint.setText(f"Total wait: {button} s from the button, {hotkey} s from the hotkey.")
        self.hold.setSpecialValueText(f"global ({int(g.get('hold_ms', 15))} ms)")

    def set_value(self, run: dict) -> None:
        run = run_settings(run)
        widgets = (self.start_delay, self.hotkey_delay, self.hold, self.show_after, self.notify)
        for w in widgets:
            w.blockSignals(True)
        self.mode.set_value(run["delay_mode"])
        self.start_delay.setValue(run["start_delay"])
        self.hotkey_delay.setValue(run["hotkey_delay"])
        self.hold.setValue(run["hold_ms"])
        self.window.set_value(run["window"])
        self.show_after.setChecked(run["show_after"])
        self.notify.setChecked(run["notify"])
        for w in widgets:
            w.blockSignals(False)
        self._sync()

    def value(self) -> dict:
        return run_settings({
            "delay_mode": self.mode.value(),
            "start_delay": self.start_delay.value(),
            "hotkey_delay": self.hotkey_delay.value(),
            "hold_ms": self.hold.value(),
            "window": self.window.value(),
            "show_after": self.show_after.isChecked(),
            "notify": self.notify.isChecked(),
        })
