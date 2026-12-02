from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME
from ..core.macro import MacroStore
from .clicker_page import ClickerPage
from .macro_page import MacroPage
from .settings_page import SettingsPage
from .widgets import Segmented

PAGES = [("clicker", "Clicker"), ("macros", "Macros"), ("settings", "Settings")]


def _scroll(widget: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    holder = QWidget()
    holder.setObjectName("page")
    lay = QVBoxLayout(holder)
    lay.setContentsMargins(18, 4, 18, 18)
    lay.addWidget(widget)
    area.setWidget(holder)
    return area


class MainWindow(QMainWindow):
    primary_clicked = pyqtSignal()
    page_changed = pyqtSignal(str)
    closing = pyqtSignal()

    def __init__(self, store: MacroStore, parent=None):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.resize(520, 780)
        self.setMinimumSize(460, 520)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        head = QHBoxLayout()
        head.setContentsMargins(18, 16, 18, 12)
        brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        head.addWidget(brand)
        head.addStretch(1)
        self.nav = Segmented(PAGES, object_name="nav")
        self.nav.changed.connect(self.set_page)
        head.addWidget(self.nav)
        lay.addLayout(head)

        self.banner = QFrame()
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(14, 10, 10, 10)
        self.banner_text = QLabel()
        self.banner_text.setWordWrap(True)
        bl.addWidget(self.banner_text, 1)
        self.banner_button = QPushButton()
        bl.addWidget(self.banner_button)
        self.banner.hide()
        holder = QHBoxLayout()
        holder.setContentsMargins(18, 0, 18, 10)
        holder.addWidget(self.banner)
        lay.addLayout(holder)

        self.clicker = ClickerPage()
        self.macros = MacroPage(store)
        self.settings = SettingsPage()
        self.stack = QStackedWidget()
        self._pages = {"clicker": self.clicker, "macros": self.macros, "settings": self.settings}
        for key, _ in PAGES:
            self.stack.addWidget(_scroll(self._pages[key]))
        lay.addWidget(self.stack, 1)

        footer = QFrame()
        footer.setObjectName("footer")
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(18, 12, 18, 14)
        fl.setSpacing(14)
        self.status = QLabel()
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        fl.addWidget(self.status, 1)
        self.primary = QPushButton("Start")
        self.primary.setObjectName("primary")
        self.primary.setMinimumWidth(180)
        self.primary.setCursor(Qt.CursorShape.PointingHandCursor)
        self.primary.clicked.connect(self.primary_clicked)
        fl.addWidget(self.primary)
        lay.addWidget(footer)

        self._banner_cb = None
        self.banner_button.clicked.connect(lambda: self._banner_cb and self._banner_cb())

    def page(self) -> str:
        return self.nav.value()

    def set_page(self, key: str) -> None:
        if key not in self._pages:
            key = "clicker"
        self.nav.set_value(key)
        self.stack.setCurrentIndex([k for k, _ in PAGES].index(key))
        self.page_changed.emit(key)

    def set_primary(self, text: str, running: bool, enabled: bool = True) -> None:
        self.primary.setText(text)
        self.primary.setEnabled(enabled)
        if self.primary.property("running") != running:
            self.primary.setProperty("running", running)
            self.primary.style().unpolish(self.primary)
            self.primary.style().polish(self.primary)

    def set_status(self, text: str, running: bool = False) -> None:
        self.status.setText(text)
        if self.status.property("state") != ("running" if running else ""):
            self.status.setProperty("state", "running" if running else "")
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)

    def show_banner(self, text: str, button: str | None = None, callback=None) -> None:
        self.banner_text.setText(text)
        self.banner_button.setVisible(bool(button))
        if button:
            self.banner_button.setText(button)
        self._banner_cb = callback
        self.banner.show()

    def hide_banner(self) -> None:
        self.banner.hide()

    def closeEvent(self, event):  # noqa: N802
        self.closing.emit()
        super().closeEvent(event)
