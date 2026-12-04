"""Where settings and macros live.

Linux:   ~/.config/autoclicker and ~/.local/share/autoclicker (XDG)
Windows: %APPDATA%\\Autoclicker
"""

import os
import sys
from pathlib import Path


def _xdg(var: str, fallback: str) -> Path:
    value = os.environ.get(var)
    return Path(value) if value else Path.home() / fallback


if sys.platform == "win32":
    CONFIG_DIR = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Autoclicker"
    DATA_DIR = CONFIG_DIR
else:
    CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config") / "autoclicker"
    DATA_DIR = _xdg("XDG_DATA_HOME", ".local/share") / "autoclicker"

MACRO_DIR = DATA_DIR / "macros"
CONFIG_FILE = CONFIG_DIR / "config.json"

PKG_DIR = Path(__file__).resolve().parent
RES_DIR = PKG_DIR / "resources"
