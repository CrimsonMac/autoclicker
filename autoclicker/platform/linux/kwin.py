"""Cursor position from KWin.

Wayland doesn't let clients read the global cursor position, but a KWin script
can. While tracking is active, a tiny script pushes every cursor move to this
process over D-Bus. Nothing runs while tracking is off.
"""

from pathlib import Path

from PyQt6.QtCore import QObject, pyqtClassInfo, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBusConnection

from ... import APP_ID
from .dbus import DBusError, call

SCRIPT_NAME = "autoclicker-cursor"
SCRIPT_FILE = str(Path(__file__).resolve().parent / "cursor.js")
OBJECT_PATH = "/cursor"
INTERFACE = APP_ID + ".Cursor"


@pyqtClassInfo("D-Bus Interface", INTERFACE)
class _Receiver(QObject):
    def __init__(self, bridge: "CursorTracker"):
        super().__init__(bridge)
        self._bridge = bridge

    @pyqtSlot(int, int)
    def pos(self, x, y):
        self._bridge.moved.emit(x, y)

    @pyqtSlot(int, int, int, int)
    def geometry(self, x, y, w, h):
        self._bridge.geometry = (x, y, w, h)
        self._bridge.geometry_changed.emit(x, y, w, h)


class CursorTracker(QObject):
    moved = pyqtSignal(int, int)
    geometry_changed = pyqtSignal(int, int, int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._users = 0
        self.geometry: tuple[int, int, int, int] | None = None
        self.error: str | None = None
        self._receiver = _Receiver(self)
        QDBusConnection.sessionBus().registerObject(
            OBJECT_PATH, self._receiver, QDBusConnection.RegisterOption.ExportAllSlots
        )
        self._unload()  # leftover from a crash

    def _scripting(self, method, *args):
        return call("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", method, *args)

    def _unload(self):
        try:
            self._scripting("unloadScript", SCRIPT_NAME)
        except DBusError:
            pass

    def start(self) -> bool:
        self._users += 1
        if self._users > 1:
            return True
        try:
            script_id = self._scripting("loadScript", SCRIPT_FILE, SCRIPT_NAME)[0]
            if script_id < 0:
                self._unload()
                script_id = self._scripting("loadScript", SCRIPT_FILE, SCRIPT_NAME)[0]
            call("org.kde.KWin", f"/Scripting/Script{script_id}", "org.kde.kwin.Script", "run")
            self.error = None
            return True
        except (DBusError, IndexError, TypeError) as ex:
            self.error = str(ex)
            self._users = 0
            return False

    def stop(self) -> None:
        if self._users == 0:
            return
        self._users -= 1
        if self._users == 0:
            self._unload()

    def shutdown(self) -> None:
        self._users = 0
        self._unload()
