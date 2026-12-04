"""Full-screen crosshair overlay on every monitor: click anywhere to pick a point."""

from PyQt6.QtCore import QObject, QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from ..platform import backend
from .theme import ACCENT


class _Overlay(QWidget):
    def __init__(self, screen, picker: "Picker"):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self._picker = picker
        self._screen_geo: QRect = screen.geometry()
        self._pos: QPoint | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setWindowTitle("Pick a position")
        self.setScreen(screen)
        self.setGeometry(self._screen_geo)

    def global_pos(self, local: QPoint) -> QPoint:
        """Desktop position in the backend's coordinates (physical pixels on Windows)."""
        native = backend.cursor_pos()
        if native is not None:
            return QPoint(*native)
        return self._screen_geo.topLeft() + local

    def paintEvent(self, _event):  # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(8, 8, 10, 110))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(self.font())
        font.setPointSizeF(11)
        p.setFont(font)
        hint = "Click to pick this position  ·  Esc or right-click to cancel"
        box = QRect(0, 28, self.width(), 40)
        p.setPen(QColor(236, 236, 239))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, hint)
        if self._pos is None:
            return
        x, y = self._pos.x(), self._pos.y()
        p.setPen(QPen(QColor(ACCENT), 1))
        p.drawLine(0, y, self.width(), y)
        p.drawLine(x, 0, x, self.height())
        p.setPen(QPen(QColor(255, 255, 255), 2))
        p.drawEllipse(QPoint(x, y), 9, 9)
        g = self.global_pos(self._pos)
        text = f"{g.x()}, {g.y()}"
        tag = QRect(x + 16, y + 14, 110, 28)
        if tag.right() > self.width():
            tag.moveRight(x - 16)
        if tag.bottom() > self.height():
            tag.moveBottom(y - 14)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ACCENT))
        p.drawRoundedRect(tag, 7, 7)
        p.setPen(QColor(255, 255, 255))
        p.drawText(tag, Qt.AlignmentFlag.AlignCenter, text)

    def mouseMoveEvent(self, event):  # noqa: N802
        self._pos = event.position().toPoint()
        self.update()

    def leaveEvent(self, _event):  # noqa: N802
        self._pos = None
        self.update()

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            g = self.global_pos(event.position().toPoint())
            self._picker.finish(g.x(), g.y())
        else:
            self._picker.finish(None, None)

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self._picker.finish(None, None)


class Picker(QObject):
    picked = pyqtSignal(int, int)
    cancelled = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._overlays: list[_Overlay] = []

    @property
    def active(self) -> bool:
        return bool(self._overlays)

    def start(self) -> None:
        if self._overlays:
            return
        for screen in QGuiApplication.screens():
            ov = _Overlay(screen, self)
            self._overlays.append(ov)
            ov.showFullScreen()

    def finish(self, x, y) -> None:
        overlays, self._overlays = self._overlays, []
        for ov in overlays:
            ov.close()
        if x is None:
            self.cancelled.emit()
        else:
            self.picked.emit(x, y)
