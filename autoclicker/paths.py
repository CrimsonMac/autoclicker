import os
from pathlib import Path


def _xdg(var: str, fallback: str) -> Path:
    value = os.environ.get(var)
    return Path(value) if value else Path.home() / fallback


CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config") / "autoclicker"
DATA_DIR = _xdg("XDG_DATA_HOME", ".local/share") / "autoclicker"
MACRO_DIR = DATA_DIR / "macros"
CONFIG_FILE = CONFIG_DIR / "config.json"

PKG_DIR = Path(__file__).resolve().parent
RES_DIR = PKG_DIR / "resources"
