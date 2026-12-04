from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QValidator
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QButtonGroup,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..core.keys import key_name
from ..platform import backend


def label(text: str, role: str | None = None) -> QLabel:
    lbl = QLabel(text)
    if role:
        lbl.setProperty("role", role)
    return lbl


class OptionalSpin(QSpinBox):
    """Spin box whose lowest value means "none": clearing the text selects it."""

    def _core(self, text: str) -> str:
        text = text.strip()
        prefix, suffix = self.prefix().strip(), self.suffix().strip()
        if prefix and text.startswith(prefix):
            text = text[len(prefix):]
        if suffix and text.endswith(suffix):
            text = text[: -len(suffix)]
        return text.strip()

    def _is_blank(self, text: str) -> bool:
        core = self._core(text)
        return core == "" or core == self.specialValueText().strip()

    def validate(self, text, pos):
        if self._is_blank(text):
            return QValidator.State.Acceptable, text, pos
        return super().validate(text, pos)

    def valueFromText(self, text):  # noqa: N802
        return self.minimum() if self._is_blank(text) else super().valueFromText(text)

    def fixup(self, text):
        return self.specialValueText() if self._is_blank(text) else super().fixup(text)


def spin(
    minimum=0, maximum=999, *, special: str | None = None, suffix: str = "", prefix: str = "", width: int | None = None
) -> QSpinBox:
    box = OptionalSpin() if special is not None else QSpinBox()
    box.setRange(minimum, maximum)
    box.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    box.setAlignment(Qt.AlignmentFlag.AlignCenter)
    box.setKeyboardTracking(False)
    if special is not None:
        box.setSpecialValueText(special)
    if suffix:
        box.setSuffix(suffix)
    if prefix:
        box.setPrefix(prefix)
    if width:
        box.setFixedWidth(width)
    return box


def dspin(
    minimum=0.0,
    maximum=999.0,
    decimals=2,
    step=0.1,
    *,
    suffix: str = "",
    prefix: str = "",
    special: str | None = None,
    width: int | None = None,
) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(minimum, maximum)
    box.setDecimals(decimals)
    box.setSingleStep(step)
    box.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    box.setAlignment(Qt.AlignmentFlag.AlignCenter)
    box.setKeyboardTracking(False)
    if suffix:
        box.setSuffix(suffix)
    if prefix:
        box.setPrefix(prefix)
    if special is not None:
        box.setSpecialValueText(special)
    if width:
        box.setFixedWidth(width)
    return box


def row(caption: str, *widgets, stretch: bool = True, caption_width: int = 96) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(8)
    if caption is not None:
        cap = label(caption, "muted")
        cap.setFixedWidth(caption_width)
        lay.addWidget(cap)
    for w in widgets:
        if isinstance(w, QWidget):
            lay.addWidget(w)
        else:
            lay.addLayout(w)
    if stretch:
        lay.addStretch(1)
    return lay


class Card(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 13, 16, 16)
        self.body.setSpacing(11)
        head = QHBoxLayout()
        head.setSpacing(6)
        self.title = QLabel(title.upper())
        self.title.setObjectName("cardTitle")
        head.addWidget(self.title)
        head.addStretch(1)
        self.header = head
        self.body.addLayout(head)


class Segmented(QFrame):
    changed = pyqtSignal(str)

    def __init__(self, options: list[tuple[str, str]], object_name: str = "segmented", expand: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName(object_name)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        for key, text in options:
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if expand:
                btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self._group.addButton(btn)
            self._buttons[key] = btn
            lay.addWidget(btn)
            btn.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
        if options:
            self._buttons[options[0][0]].setChecked(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding if expand else QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def value(self) -> str:
        for key, btn in self._buttons.items():
            if btn.isChecked():
                return key
        return ""

    def set_value(self, key: str, emit: bool = False) -> None:
        if key in self._buttons:
            self._buttons[key].setChecked(True)
            if emit:
                self.changed.emit(key)

    def button(self, key: str) -> QPushButton:
        return self._buttons[key]


class TimeFields(QWidget):
    """A row of number boxes (hours / minutes / seconds / ms) with captions."""

    changed = pyqtSignal()

    UNITS = {"h": ("hours", 999), "m": ("min", 59), "s": ("sec", 59), "ms": ("ms", 999)}

    def __init__(self, units=("h", "m", "s", "ms"), blank_zero: bool = False, parent=None):
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(3)
        self._boxes: dict[str, QSpinBox] = {}
        for col, unit in enumerate(units):
            caption, maximum = self.UNITS[unit]
            box = spin(0, maximum, special="–" if blank_zero else None)
            box.setMinimumWidth(62)
            box.valueChanged.connect(self.changed)
            grid.addWidget(box, 0, col)
            cap = label(caption, "caption")
            cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(cap, 1, col)
            self._boxes[unit] = box

    def value(self) -> dict:
        return {unit: box.value() for unit, box in self._boxes.items()}

    def set_value(self, values: dict) -> None:
        for unit, box in self._boxes.items():
            box.blockSignals(True)
            box.setValue(int(values.get(unit, 0)))
            box.blockSignals(False)

    def seconds(self) -> float:
        v = self.value()
        return v.get("h", 0) * 3600 + v.get("m", 0) * 60 + v.get("s", 0) + v.get("ms", 0) / 1000

    def setEnabled(self, on: bool) -> None:  # noqa: N802 (Qt naming)
        super().setEnabled(on)


class KeyCapture(QPushButton):
    """Click, then press any key. Stores the evdev key code."""

    key_changed = pyqtSignal(object)
    capturing = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._code = None
        self._active = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(150)
        self.clicked.connect(self._begin)
        self._refresh()

    def code(self):
        return self._code

    def set_code(self, code) -> None:
        self._code = code
        self._refresh()

    def _refresh(self):
        self.setText("Press a key…" if self._active else key_name(self._code))

    def _begin(self):
        self._active = True
        self.capturing.emit(True)
        self._refresh()
        self.setFocus()

    def _end(self):
        if self._active:
            self._active = False
            self.capturing.emit(False)
            self._refresh()

    def keyPressEvent(self, event):  # noqa: N802
        if not self._active:
            return super().keyPressEvent(event)
        code = backend.scan_to_code(event.nativeScanCode())
        if code:
            self._code = code
            self.key_changed.emit(code)
        self._end()

    def focusOutEvent(self, event):  # noqa: N802
        self._end()
        super().focusOutEvent(event)


def hline() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet("background: #26272e;")
    return line
