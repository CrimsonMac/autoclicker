"""Small helpers for typed session-bus calls with QtDBus."""

from PyQt6.QtCore import QMetaType
from PyQt6.QtDBus import QDBusArgument, QDBusConnection, QDBusMessage

_T = QMetaType.Type


class DBusError(RuntimeError):
    pass


def _ready() -> None:
    # Qt sets up its D-Bus argument types with the first connection. An argument
    # built before that can't be sent ("Marshalling failed: Unregistered type").
    QDBusConnection.sessionBus()


def strings(values) -> QDBusArgument:
    _ready()
    arg = QDBusArgument()
    arg.add([str(v) for v in values], _T.QStringList.value)
    return arg


def ints(values) -> QDBusArgument:
    _ready()
    arg = QDBusArgument()
    arg.beginArray(QMetaType(_T.Int.value))
    for v in values:
        arg.add(int(v), _T.Int.value)
    arg.endArray()
    return arg


def uint(value: int) -> QDBusArgument:
    _ready()
    arg = QDBusArgument()
    arg.add(int(value), _T.UInt.value)
    return arg


def call(service: str, path: str, interface: str, method: str, *args):
    msg = QDBusMessage.createMethodCall(service, path, interface, method)
    msg.setArguments(list(args))
    reply = QDBusConnection.sessionBus().call(msg)
    if reply.type() == QDBusMessage.MessageType.ErrorMessage:
        raise DBusError(reply.errorMessage())
    return reply.arguments()
