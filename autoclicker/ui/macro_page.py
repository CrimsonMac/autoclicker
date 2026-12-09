import copy

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.macro import Macro, MacroError, MacroStore, fmt_ms, group_rows, playable, unique_name, uses
from .run_settings import RunSettingsCard
from .theme import ACCENT
from .widgets import Card, KeyCapture, TimeFields, dspin, label, row, spin


class MacroCallDialog(QDialog):
    """Pick a macro to run as a step, with its own repeat count, speed and wait."""

    def __init__(self, choices: list[Macro], step: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Run another macro")
        self._choices = choices
        step = step or {}
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        lay.addWidget(label("Runs the steps of another macro here, as if they were part of this one.", "muted"))
        self.macro = QComboBox()
        self.macro.setMinimumWidth(220)
        for m in choices:
            self.macro.addItem(m.name, m.id)
        idx = self.macro.findData(step.get("id"))
        self.macro.setCurrentIndex(max(idx, 0))
        lay.addLayout(row("Macro", self.macro, caption_width=110))
        self.repeat = spin(1, 99_999, suffix=" ×", width=96)
        self.repeat.setValue(int(step.get("repeat", 1)))
        lay.addLayout(row("Times", self.repeat, caption_width=110))
        self.speed = dspin(0.1, 10.0, decimals=2, step=0.1, suffix=" ×", width=96)
        self.speed.setToolTip("Speed of this macro here. The playing macro's own speed is applied on top.")
        lay.addLayout(row("Speed", self.speed, caption_width=110))
        self.delay = spin(0, 86_400_000, suffix=" ms", width=120)
        self.delay.setValue(int(step.get("delay", 0)))
        self.delay.setToolTip("Wait this long before it starts.")
        lay.addLayout(row("Wait before", self.delay, caption_width=110))
        if "speed" in step:
            self.speed.setValue(float(step["speed"]))
        else:
            self._default_speed()
            self.macro.currentIndexChanged.connect(self._default_speed)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(choices))
        lay.addWidget(buttons)

    def _default_speed(self, *_):
        idx = self.macro.currentIndex()
        if 0 <= idx < len(self._choices):
            self.speed.setValue(float(self._choices[idx].playback.get("speed", 1.0)))

    def step(self) -> dict:
        return {
            "type": "macro",
            "delay": self.delay.value(),
            "id": self.macro.currentData(),
            "repeat": self.repeat.value(),
            "speed": round(self.speed.value(), 2),
        }


class KeyDialog(QDialog):
    def __init__(self, parent=None, on_capture=None):
        super().__init__(parent)
        self.setWindowTitle("Key press")
        lay = QVBoxLayout(self)
        lay.addWidget(label("Click the box, then press the key to add.", "muted"))
        self.capture = KeyCapture()
        if on_capture:
            self.capture.capturing.connect(on_capture)
        lay.addWidget(self.capture)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)


class MacroPage(QWidget):
    changed = pyqtSignal()              # current macro edited -> save
    selected = pyqtSignal(str)          # current macro name
    list_changed = pyqtSignal()         # macros added, renamed or deleted
    record_clicked = pyqtSignal()
    pick_requested = pyqtSignal(object)  # callback(x, y)

    def __init__(self, store: MacroStore, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.store = store
        self.macros: list[Macro] = []
        self._playing: tuple | None = None  # (macro id, top-level step index) being played
        self.on_key_capture = None  # set by the window (blocks global shortcuts)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # Macro selector
        top = QHBoxLayout()
        top.setSpacing(8)
        self.combo = QComboBox()
        self.combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.combo.currentIndexChanged.connect(self._on_select)
        top.addWidget(self.combo)
        new_btn = QPushButton("+  New")
        new_btn.clicked.connect(self.new_macro)
        top.addWidget(new_btn)
        more = QPushButton("⋯")
        more.setFixedWidth(40)
        menu = QMenu(more)
        menu.addAction("Rename…", self.rename_macro)
        menu.addAction("Duplicate", self.duplicate_macro)
        menu.addSeparator()
        menu.addAction("Delete…", self.delete_macro)
        more.setMenu(menu)
        top.addWidget(more)
        lay.addLayout(top)

        # Recording + steps
        card = Card("Steps")
        self.summary = label("", "caption")
        card.header.addWidget(self.summary)
        rec = QHBoxLayout()
        rec.setSpacing(10)
        self.record = QPushButton("●  Record")
        self.record.setObjectName("record")
        self.record.clicked.connect(self.record_clicked)
        rec.addWidget(self.record)
        self.rec_path = QCheckBox("Mouse movement")
        self.rec_path.setToolTip("Record the cursor path, not just where clicks happen.")
        self.rec_keys = QCheckBox("Keyboard")
        rec.addWidget(self.rec_path)
        rec.addWidget(self.rec_keys)
        rec.addStretch(1)
        card.body.addLayout(rec)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["WAIT", "ACTION", "DETAILS"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setMinimumHeight(220)
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tree.itemDoubleClicked.connect(self._edit_delay)
        self.tree.setToolTip("Double-click a row to change its wait time, or a “Run” row to change what it runs.")
        card.body.addWidget(self.tree, 1)

        tools = QHBoxLayout()
        tools.setSpacing(6)
        add = QPushButton("+  Add step")
        add_menu = QMenu(add)
        add_menu.addAction("Click at cursor", lambda: self._add({"type": "click", "button": "left", "count": 1}))
        add_menu.addAction("Click at a point…", self._add_click_at)
        add_menu.addAction("Right click at cursor", lambda: self._add({"type": "click", "button": "right", "count": 1}))
        add_menu.addAction("Move to a point…", self._add_move)
        add_menu.addSeparator()
        add_menu.addAction("Scroll up…", lambda: self._add_scroll(1))
        add_menu.addAction("Scroll down…", lambda: self._add_scroll(-1))
        add_menu.addAction("Key press…", self._add_key)
        add_menu.addSeparator()
        add_menu.addAction("Wait…", self._add_wait)
        add_menu.addSeparator()
        add_menu.addAction("Run another macro…", self._add_macro_call)
        add.setMenu(add_menu)
        tools.addWidget(add)
        for text, tip, fn in (("↑", "Move up", lambda: self._move(-1)), ("↓", "Move down", lambda: self._move(1)),
                              ("Delete", "Delete selected rows", self._delete_rows)):
            b = QPushButton(text)
            b.setProperty("flat", True)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            tools.addWidget(b)
        tools.addStretch(1)
        clear = QPushButton("Clear all")
        clear.setProperty("flat", True)
        clear.clicked.connect(self._clear)
        tools.addWidget(clear)
        card.body.addLayout(tools)
        lay.addWidget(card, 1)

        delete_action = QAction(self.tree)
        delete_action.setShortcut(Qt.Key.Key_Delete)
        delete_action.triggered.connect(self._delete_rows)
        self.tree.addAction(delete_action)

        # Playback
        card = Card("Playback")
        self.repeat = spin(0, 999_999, special="∞", suffix=" ×", width=96)
        self.repeat.setToolTip("How many times to run the macro. Empty (∞) = until stopped.")
        card.body.addLayout(row("Repeat", self.repeat))
        self.run_time = TimeFields(("h", "m", "s"), blank_zero=True)
        card.body.addLayout(row("Run time", self.run_time))
        self.speed = dspin(0.1, 10.0, decimals=2, step=0.25, suffix=" ×", width=96)
        self.jitter = spin(0, 60_000, prefix="± ", suffix=" ms", width=110)
        self.jitter.setToolTip("Randomise waits before clicks and key presses (not mouse paths).")
        card.body.addLayout(row("Speed", self.speed, label("Random", "muted"), self.jitter))
        self.pause = spin(0, 3_600_000, suffix=" ms", width=110)
        card.body.addLayout(row("Between runs", self.pause))
        lay.addWidget(card)

        self.run = RunSettingsCard()
        self.run.changed.connect(self._run_changed)
        lay.addWidget(self.run)

        for w in (self.repeat, self.speed, self.jitter, self.pause):
            w.valueChanged.connect(self._playback_changed)
        self.run_time.changed.connect(self._playback_changed)

    # --- macro list ----------------------------------------------------
    def load(self, current: str | None) -> None:
        self.macros = self.store.load_all()
        if not self.macros:
            m = Macro("My macro")
            self.store.save(m)
            self.macros = [m]
        self._fill_combo(current)

    def _fill_combo(self, current: str | None) -> None:
        self.combo.blockSignals(True)
        self.combo.clear()
        for m in self.macros:
            self.combo.addItem(m.name)
        idx = next((i for i, m in enumerate(self.macros) if m.name == current), 0)
        self.combo.setCurrentIndex(idx)
        self.combo.blockSignals(False)
        self._on_select(idx)
        self.list_changed.emit()

    def select(self, macro_id: str) -> Macro | None:
        """Make the macro with this id the current one."""
        idx = next((i for i, m in enumerate(self.macros) if m.id == macro_id), -1)
        if idx >= 0 and idx != self.combo.currentIndex():
            self.combo.setCurrentIndex(idx)
        return self.macros[idx] if idx >= 0 else None

    def lookup(self, macro_id) -> Macro | None:
        return next((m for m in self.macros if m.id == macro_id), None)

    def playable_steps(self, macro: Macro) -> list[dict]:
        """The macro's steps with "Run macro" steps expanded. Raises MacroError."""
        return playable(macro.steps, self.lookup)

    # --- playback position ---------------------------------------------
    def highlight(self, macro_id: str | None, src: int | None) -> None:
        """Mark the row being played (None clears it)."""
        self._playing = (macro_id, src) if macro_id is not None and src is not None else None
        self._paint_playing()

    def _paint_playing(self) -> None:
        m = self.current()
        playing = self._playing if self._playing and m and self._playing[0] == m.id else None
        on = QColor(ACCENT)
        on.setAlpha(70)
        current = None
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            first, last = item.data(0, Qt.ItemDataRole.UserRole)
            hit = playing is not None and first <= playing[1] <= last
            if hit:
                current = item
            if hit or item.data(1, Qt.ItemDataRole.UserRole):
                brush = QBrush(on) if hit else QBrush()
                for col in range(3):
                    item.setBackground(col, brush)
                item.setData(1, Qt.ItemDataRole.UserRole, hit)
        if current is not None:
            self.tree.scrollToItem(current, QAbstractItemView.ScrollHint.EnsureVisible)

    def current(self) -> Macro | None:
        idx = self.combo.currentIndex()
        return self.macros[idx] if 0 <= idx < len(self.macros) else None

    def _on_select(self, _idx=None) -> None:
        m = self.current()
        if not m:
            return
        widgets = (self.repeat, self.speed, self.jitter, self.pause)
        for w in widgets:
            w.blockSignals(True)
        pb = m.playback
        self.repeat.setValue(int(pb.get("repeat", 1)))
        self.speed.setValue(float(pb.get("speed", 1.0)))
        self.jitter.setValue(int(pb.get("jitter_ms", 0)))
        self.pause.setValue(int(pb.get("loop_pause_ms", 0)))
        self.run_time.set_value(pb.get("run_time") or {})
        for w in widgets:
            w.blockSignals(False)
        self.run.blockSignals(True)
        self.run.set_value(pb.get("run"))
        self.run.blockSignals(False)
        self.refresh()
        self.selected.emit(m.name)

    def new_macro(self, name: str | None = None) -> Macro:
        name = name or unique_name([m.name for m in self.macros], "Macro")
        m = Macro(name)
        self.store.save(m)
        self.macros.append(m)
        self.macros.sort(key=lambda x: x.name.lower())
        self._fill_combo(m.name)
        return m

    def rename_macro(self) -> None:
        m = self.current()
        if not m:
            return
        name, ok = QInputDialog.getText(self, "Rename macro", "Name:", text=m.name)
        name = name.strip()
        if ok and name and name != m.name:
            m.name = unique_name([x.name for x in self.macros if x is not m], name)
            self.store.save(m)
            self.macros.sort(key=lambda x: x.name.lower())
            self._fill_combo(m.name)

    def duplicate_macro(self) -> None:
        m = self.current()
        if not m:
            return
        dup = Macro(unique_name([x.name for x in self.macros], m.name + " copy"),
                    copy.deepcopy(m.steps), copy.deepcopy(m.playback))
        self.store.save(dup)
        self.macros.append(dup)
        self.macros.sort(key=lambda x: x.name.lower())
        self._fill_combo(dup.name)

    def delete_macro(self) -> None:
        m = self.current()
        if not m:
            return
        users = [x.name for x in self.macros if x is not m and uses(x, m.id, self.lookup)]
        text = f"Delete “{m.name}”? This can't be undone."
        if users:
            text += "\n\nIt is run by " + ", ".join(f"“{n}”" for n in users) + ", which won't play until that step is removed."
        answer = QMessageBox.question(self, "Delete macro", text)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.store.delete(m)
        self.macros.remove(m)
        if not self.macros:
            self.new_macro("My macro")
        else:
            self._fill_combo(None)

    # --- steps ---------------------------------------------------------
    def refresh(self) -> None:
        m = self.current()
        self.tree.clear()
        if not m:
            return
        self._rows = group_rows(m.steps, {x.id: x.name for x in self.macros})
        items = []
        for first, last, action, detail in self._rows:
            item = QTreeWidgetItem([fmt_ms(int(m.steps[first].get("delay", 0))), action, detail])
            item.setData(0, Qt.ItemDataRole.UserRole, (first, last))
            item.setForeground(0, Qt.GlobalColor.gray)
            items.append(item)
        self.tree.addTopLevelItems(items)
        self._paint_playing()
        try:
            per_run = fmt_ms(round(sum(s["delay"] for s in self.playable_steps(m))))
        except MacroError:
            per_run = "can't play"
        self.summary.setText(f"{len(self._rows)} actions  ·  {per_run} per run" if m.steps else "empty")

    def set_steps(self, steps: list[dict]) -> None:
        m = self.current()
        if m:
            m.steps = steps
            self.refresh()
            self.changed.emit()

    def _selected_ranges(self) -> list[tuple[int, int]]:
        return sorted(it.data(0, Qt.ItemDataRole.UserRole) for it in self.tree.selectedItems())

    def _insert_at(self) -> int:
        ranges = self._selected_ranges()
        m = self.current()
        return ranges[-1][1] + 1 if ranges else len(m.steps)

    def _add(self, step: dict, delay: int = 100) -> None:
        m = self.current()
        if not m:
            return
        step = {"delay": delay, **step}
        at = self._insert_at()
        m.steps.insert(at, step)
        self.refresh()
        self.changed.emit()
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it.data(0, Qt.ItemDataRole.UserRole)[0] == at:
                self.tree.setCurrentItem(it)
                break

    def _add_click_at(self):
        self.pick_requested.emit(lambda x, y: self._add({"type": "click", "button": "left", "count": 1, "x": x, "y": y}))

    def _add_move(self):
        self.pick_requested.emit(lambda x, y: self._add({"type": "move", "x": x, "y": y}))

    def _add_scroll(self, direction: int):
        n, ok = QInputDialog.getInt(self, "Scroll", "Wheel notches:", 1, 1, 100)
        if ok:
            self._add({"type": "scroll", "dy": 120 * n * direction, "dx": 0})

    def _add_key(self):
        dlg = KeyDialog(self, self.on_key_capture)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.capture.code() is not None:
            self._add({"type": "tap", "code": dlg.capture.code()})

    def _add_wait(self):
        ms, ok = QInputDialog.getInt(self, "Wait", "Milliseconds:", 1000, 0, 86_400_000, 100)
        if ok:
            self._add({"type": "wait"}, delay=ms)

    def _call_choices(self, editing_id=None) -> list[Macro]:
        """Macros the current one can run without ending up running itself."""
        m = self.current()
        return [x for x in self.macros if x is not m and (x.id == editing_id or not uses(x, m.id, self.lookup))]

    def _add_macro_call(self):
        choices = self._call_choices()
        if not choices:
            QMessageBox.information(self, "Run another macro", "Make or record another macro first, then add it here.")
            return
        dlg = MacroCallDialog(choices, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            step = dlg.step()
            self._add(step, delay=step.pop("delay"))

    def _edit_delay(self, item: QTreeWidgetItem, _col=0):
        m = self.current()
        first, _ = item.data(0, Qt.ItemDataRole.UserRole)
        if m.steps[first].get("type") == "macro":
            dlg = MacroCallDialog(self._call_choices(m.steps[first].get("id")), m.steps[first], self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                m.steps[first] = dlg.step()
                self.refresh()
                self.changed.emit()
            return
        current = int(m.steps[first].get("delay", 0))
        ms, ok = QInputDialog.getInt(self, "Wait before this step", "Milliseconds:", current, 0, 86_400_000, 10)
        if ok:
            m.steps[first]["delay"] = ms
            self.refresh()
            self.changed.emit()

    def _delete_rows(self):
        m = self.current()
        ranges = self._selected_ranges()
        if not m or not ranges:
            return
        for first, last in reversed(ranges):
            del m.steps[first:last + 1]
        self.refresh()
        self.changed.emit()

    def _move(self, direction: int):
        m = self.current()
        ranges = self._selected_ranges()
        if not m or len(ranges) != 1:
            return
        rows = [(a, b) for a, b, *_ in self._rows]
        idx = rows.index(ranges[0])
        other = idx + direction
        if not 0 <= other < len(rows):
            return
        (a1, b1), (a2, b2) = sorted([rows[idx], rows[other]])
        block1, block2 = m.steps[a1:b1 + 1], m.steps[a2:b2 + 1]
        m.steps[a1:b2 + 1] = block2 + block1
        moved_first = a1 if direction < 0 else a1 + len(block2)
        self.refresh()
        self.changed.emit()
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it.data(0, Qt.ItemDataRole.UserRole)[0] == moved_first:
                self.tree.setCurrentItem(it)
                break

    def _clear(self):
        m = self.current()
        if m and m.steps and QMessageBox.question(self, "Clear macro", "Remove all steps?") == QMessageBox.StandardButton.Yes:
            self.set_steps([])

    def _playback_changed(self, *_):
        m = self.current()
        if not m:
            return
        m.playback.update({
            "repeat": self.repeat.value(),
            "speed": self.speed.value(),
            "jitter_ms": self.jitter.value(),
            "loop_pause_ms": self.pause.value(),
            "run_time": self.run_time.value(),
        })
        self.changed.emit()

    def _run_changed(self) -> None:
        m = self.current()
        if m:
            m.playback["run"] = self.run.value()
            self.changed.emit()

    def set_recording(self, on: bool, hotkey: str) -> None:
        self.record.setProperty("recording", on)
        self.record.style().unpolish(self.record)
        self.record.style().polish(self.record)
        suffix = f"   {hotkey}" if hotkey else ""
        self.record.setText(("■  Stop recording" if on else "●  Record") + suffix)
        for w in (self.combo, self.tree, self.rec_path, self.rec_keys):
            w.setEnabled(not on)
