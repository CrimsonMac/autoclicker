from PyQt6.QtCore import Qt, pyqtSignal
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

from ..core.inject import key_name
from ..core.macro import Macro, MacroStore, unique_name
from .widgets import Card, KeyCapture, TimeFields, dspin, label, row, spin

BUTTON_LABEL = {"left": "Left", "right": "Right", "middle": "Middle", "back": "Back", "forward": "Forward"}


def _fmt_ms(ms: int) -> str:
    if ms < 1000:
        return f"{ms} ms"
    s = ms / 1000
    if s < 60:
        return f"{s:.2f} s".replace(".00 s", " s")
    m, s = divmod(int(round(s)), 60)
    return f"{m}m {s:02d}s"


def group_rows(steps: list[dict]) -> list[tuple[int, int, str, str]]:
    """Collapse raw steps into readable rows: (first, last, action, detail)."""
    rows, i, n = [], 0, len(steps)
    while i < n:
        s, j = steps[i], i
        kind = s["type"]
        if kind == "move":
            while j + 1 < n and steps[j + 1]["type"] == "move":
                j += 1
            last = steps[j]
            if j > i:
                took = sum(int(steps[k].get("delay", 0)) for k in range(i + 1, j + 1))
                rows.append((i, j, "Mouse path", f"{j - i + 1} points → {last['x']}, {last['y']}  ·  {_fmt_ms(took)}"))
            else:
                rows.append((i, j, "Move to", f"{s['x']}, {s['y']}"))
        elif kind == "button":
            name = BUTTON_LABEL.get(s["button"], s["button"])
            nxt = steps[i + 1] if i + 1 < n else None
            if s["down"] and nxt and nxt["type"] == "button" and nxt["button"] == s["button"] and not nxt["down"]:
                j = i + 1
                rows.append((i, j, f"{name} click", f"held {_fmt_ms(int(nxt.get('delay', 0)))}"))
            else:
                rows.append((i, j, f"{name} {'press' if s['down'] else 'release'}", "hold / drag" if s["down"] else ""))
        elif kind == "key":
            nxt = steps[i + 1] if i + 1 < n else None
            if s["down"] and nxt and nxt["type"] == "key" and nxt["code"] == s["code"] and not nxt["down"]:
                j = i + 1
                rows.append((i, j, f"Press {key_name(s['code'])}", f"held {_fmt_ms(int(nxt.get('delay', 0)))}"))
            else:
                rows.append((i, j, f"{key_name(s['code'])} {'down' if s['down'] else 'up'}", ""))
        elif kind == "scroll":
            total_y, total_x = int(s.get("dy", 0)), int(s.get("dx", 0))
            while (
                j + 1 < n and steps[j + 1]["type"] == "scroll" and int(steps[j + 1].get("delay", 0)) < 250
                and (int(steps[j + 1].get("dy", 0)) > 0) == (total_y > 0)
            ):
                j += 1
                total_y += int(steps[j].get("dy", 0))
                total_x += int(steps[j].get("dx", 0))
            if total_y:
                rows.append((i, j, f"Scroll {'up' if total_y > 0 else 'down'}", f"{abs(total_y) / 120:g} notches"))
            else:
                rows.append((i, j, f"Scroll {'right' if total_x > 0 else 'left'}", f"{abs(total_x) / 120:g} notches"))
        elif kind == "click":
            name = BUTTON_LABEL.get(s.get("button", "left"), "Left")
            where = f"at {s['x']}, {s['y']}" if s.get("x") is not None else "at cursor"
            rows.append((i, j, f"{name} {'double-click' if int(s.get('count', 1)) == 2 else 'click'}", where))
        elif kind == "tap":
            rows.append((i, j, f"Press {key_name(s['code'])}", ""))
        else:
            rows.append((i, j, "Wait", ""))
        i = j + 1
    return rows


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
    record_clicked = pyqtSignal()
    pick_requested = pyqtSignal(object)  # callback(x, y)

    def __init__(self, store: MacroStore, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.store = store
        self.macros: list[Macro] = []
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
        self.tree.setToolTip("Double-click a row to change its wait time.")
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
        copy = Macro(unique_name([x.name for x in self.macros], m.name + " copy"),
                     [dict(s) for s in m.steps], dict(m.playback))
        self.store.save(copy)
        self.macros.append(copy)
        self.macros.sort(key=lambda x: x.name.lower())
        self._fill_combo(copy.name)

    def delete_macro(self) -> None:
        m = self.current()
        if not m:
            return
        if QMessageBox.question(self, "Delete macro", f"Delete “{m.name}”? This can't be undone.") != QMessageBox.StandardButton.Yes:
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
        self._rows = group_rows(m.steps)
        items = []
        for first, last, action, detail in self._rows:
            item = QTreeWidgetItem([_fmt_ms(int(m.steps[first].get("delay", 0))), action, detail])
            item.setData(0, Qt.ItemDataRole.UserRole, (first, last))
            item.setForeground(0, Qt.GlobalColor.gray)
            items.append(item)
        self.tree.addTopLevelItems(items)
        total = m.duration_ms()
        self.summary.setText(f"{len(self._rows)} actions  ·  {_fmt_ms(total)} per run" if m.steps else "empty")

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

    def _edit_delay(self, item: QTreeWidgetItem, _col=0):
        m = self.current()
        first, _ = item.data(0, Qt.ItemDataRole.UserRole)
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

    def set_recording(self, on: bool, hotkey: str) -> None:
        self.record.setProperty("recording", on)
        self.record.style().unpolish(self.record)
        self.record.style().polish(self.record)
        suffix = f"   {hotkey}" if hotkey else ""
        self.record.setText(("■  Stop recording" if on else "●  Record") + suffix)
        for w in (self.combo, self.tree, self.rec_path, self.rec_keys):
            w.setEnabled(not on)
