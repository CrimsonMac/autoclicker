"""Global hotkeys through KDE's shortcut service (kglobalaccel).

They work while any window has focus, need no input permissions, and show up
in System Settings > Shortcuts like any other app's shortcuts.
"""

from evdev import ecodes as e
from PyQt6.QtCore import QObject, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBusConnection
from PyQt6.QtGui import QKeySequence

from .. import APP_NAME
from .dbus import DBusError, call, ints, strings, uint

COMPONENT = "autoclicker"
ACTIONS = {
    "toggle-clicker": ("Start / stop clicker", Qt.Key.Key_F6),
    "toggle-record": ("Start / stop macro recording", Qt.Key.Key_F7),
    "toggle-macro": ("Play / stop macro", Qt.Key.Key_F8),
}

_IS_DEFAULT = 1
_SET_PRESENT = 2
_NO_AUTOLOADING = 4

_SERVICE = "org.kde.kglobalaccel"


def key_text(key: int) -> str:
    return QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText) if key else ""


def evdev_code(key: int):
    """Best-effort evdev code of a hotkey's main key, so recordings can skip it."""
    if not key:
        return None
    text = QKeySequence(key).toString(QKeySequence.SequenceFormat.PortableText)
    main = text.split("+")[-1].upper().replace(" ", "")
    return e.ecodes.get("KEY_" + main)


class Hotkeys(QObject):
    activated = pyqtSignal(str)
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.keys: dict[str, int] = {name: 0 for name in ACTIONS}
        self.available = False
        self.error: str | None = None

    @staticmethod
    def _aid(name: str):
        return strings([COMPONENT, name, APP_NAME, ACTIONS[name][0]])

    @staticmethod
    def _kga(method, *args):
        return call(_SERVICE, "/kglobalaccel", "org.kde.KGlobalAccel", method, *args)

    @staticmethod
    def _first(reply) -> int:
        try:
            return int(reply[0][0])
        except (IndexError, TypeError, ValueError):
            return 0

    def register(self) -> bool:
        try:
            for name, (_, default) in ACTIONS.items():
                aid = self._aid(name)
                self._kga("doRegister", aid)
                self._kga("setShortcut", aid, ints([default.value]), uint(_IS_DEFAULT))
                self.keys[name] = self._first(self._kga("setShortcut", aid, ints([default.value]), uint(_SET_PRESENT)))
            path = self._kga("getComponent", COMPONENT)[0]
            path = path.path() if hasattr(path, "path") else str(path)
            QDBusConnection.sessionBus().connect(
                _SERVICE, path, "org.kde.kglobalaccel.Component", "globalShortcutPressed", self._pressed
            )
            self.available = True
        except (DBusError, IndexError) as ex:
            self.available = False
            self.error = str(ex)
        self.changed.emit()
        return self.available

    @pyqtSlot(str, str, "qlonglong")
    def _pressed(self, component, action, _timestamp):
        if component == COMPONENT:
            self.activated.emit(action)

    def set_key(self, name: str, key: int) -> int:
        try:
            reply = self._kga("setShortcut", self._aid(name), ints([key] if key else []), uint(_SET_PRESENT | _NO_AUTOLOADING))
            self.keys[name] = self._first(reply)
        except DBusError as ex:
            self.error = str(ex)
        self.changed.emit()
        return self.keys[name]

    def block(self, on: bool) -> None:
        """Suspend all global shortcuts while the user types a new one."""
        try:
            self._kga("blockGlobalShortcuts", bool(on))
        except DBusError:
            pass

    def text(self, name: str) -> str:
        return key_text(self.keys.get(name, 0))

    def evdev_codes(self) -> set[int]:
        return {c for c in (evdev_code(k) for k in self.keys.values()) if c is not None}
