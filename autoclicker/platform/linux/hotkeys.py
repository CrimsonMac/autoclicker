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
        self.extra: dict[str, str] = {}  # profile hotkeys: action name -> title
        self.available = False
        self.error: str | None = None

    def _aid(self, name: str):
        title = ACTIONS[name][0] if name in ACTIONS else self.extra.get(name, name)
        return strings([COMPONENT, name, APP_NAME, title])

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
            for name in self.extra:
                self._register_extra(name)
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

    def _register_extra(self, name: str) -> None:
        """Register a profile hotkey (no default key) and read the key kglobalaccel stored for it."""
        aid = self._aid(name)
        self._kga("doRegister", aid)
        self._kga("setShortcut", aid, ints([]), uint(_IS_DEFAULT))
        self.keys[name] = self._first(self._kga("setShortcut", aid, ints([]), uint(_SET_PRESENT)))

    def set_actions(self, extra: dict[str, str]) -> None:
        """Set the profile hotkeys that exist (name -> title). Removed ones are forgotten."""
        if extra == self.extra:
            return
        old, self.extra = self.extra, dict(extra)
        if self.available:
            try:
                for name in old.keys() - extra.keys():
                    self._kga("unregister", COMPONENT, name)
                for name, title in extra.items():
                    if old.get(name) != title:  # new, or renamed (updates the name in System Settings)
                        self._register_extra(name)
            except DBusError as ex:
                self.error = str(ex)
        for name in old.keys() - extra.keys():
            self.keys.pop(name, None)
        self.changed.emit()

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
