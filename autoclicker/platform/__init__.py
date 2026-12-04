"""Platform backends.

Each backend module provides the same names:

    Injector   open(), ready, error, prepare(), move(), button(), click(),
               scroll(), key(), tap(), release_all(), close()
    Recorder   start(keys, mouse), stop() -> events, active, started_at,
               ignore_keys, warning, available(), shutdown()
    Hotkeys    QObject with activated(str) and changed() signals, register(),
               unregister(), set_key(), block(), text(), ignore_codes(), keys
    Inhibitor  acquire(reason), release()
    NAME, HOTKEY_HINT, init(), scan_to_code(), cursor_pos(), access(), grant()

Coordinates are desktop pixels as the backend sees them: logical pixels on
Linux, physical pixels on Windows. Keys are Linux input event codes
(see core/keys.py) everywhere.
"""

import sys

if sys.platform == "win32":
    from . import windows as backend
elif sys.platform.startswith("linux"):
    from . import linux as backend
else:
    raise ImportError(f"Autoclicker doesn't support {sys.platform} yet")

__all__ = ["backend"]
