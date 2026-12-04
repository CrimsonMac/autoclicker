"""Linux: global hotkeys through KDE's shortcut service (kglobalaccel).

They work while any window has focus, need no input permissions, and show up
in System Settings > Shortcuts like any other app's shortcuts. kglobalaccel
also stores them, so nothing is kept in Autoclicker's own settings.
"""

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBusConnection

from ... import APP_NAME
from ...core.actions import ACTIONS, key_code, key_text
from .dbus import DBusError, call, ints, strings, uint

COMPONENT = "autoclicker"

_IS_DEFAULT = 1
_SET_PRESENT = 2
_NO_AUTOLOADING = 4

_SERVICE = "org.kde.kglobalaccel"


class Hotkeys(QObject):
    activated = pyqtSignal(str)
    changed = pyqtSignal()

    def __init__(self, saved: dict | None = None, save=None, parent=None):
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
                reply = self._kga("setShortcut", aid, ints([default.value]), uint(_SET_PRESENT))
                self.keys[name] = self._first(reply)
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

    def unregister(self) -> None:
        pass  # kglobalaccel keeps them, so they stay listed in System Settings

    @pyqtSlot(str, str, "qlonglong")
    def _pressed(self, component, action, _timestamp):
        if component == COMPONENT:
            self.activated.emit(action)

    def set_key(self, name: str, key: int) -> int:
        try:
            keys = ints([key] if key else [])
            reply = self._kga("setShortcut", self._aid(name), keys, uint(_SET_PRESENT | _NO_AUTOLOADING))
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

    def ignore_codes(self) -> set[int]:
        return {c for c in (key_code(k) for k in self.keys.values()) if c is not None}
