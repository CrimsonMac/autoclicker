"""Keep the session awake and unlocked while something is running."""

from ... import APP_NAME
from .dbus import DBusError, call, uint

_TARGETS = [
    ("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver"),
    ("org.freedesktop.PowerManagement", "/org/freedesktop/PowerManagement/Inhibit", "org.freedesktop.PowerManagement.Inhibit"),
]


class Inhibitor:
    def __init__(self):
        self._cookies: list[tuple[tuple, int]] = []

    @property
    def active(self) -> bool:
        return bool(self._cookies)

    def acquire(self, reason: str) -> None:
        if self._cookies:
            return
        for target in _TARGETS:
            try:
                cookie = call(*target, "Inhibit", APP_NAME, reason)[0]
                self._cookies.append((target, int(cookie)))
            except (DBusError, IndexError, TypeError, ValueError):
                continue

    def release(self) -> None:
        for target, cookie in self._cookies:
            try:
                call(*target, "UnInhibit", uint(cookie))
            except DBusError:
                pass
        self._cookies = []
