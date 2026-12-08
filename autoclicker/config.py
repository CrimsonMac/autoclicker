"""Persistent settings, stored as JSON in the config directory (see paths.py)."""

import copy
import json
import os

from .paths import CONFIG_DIR, CONFIG_FILE

DEFAULTS = {
    "clicker": {
        "interval": {"h": 0, "m": 0, "s": 0, "ms": 100},
        "jitter": 0.0,
        "action": "mouse",
        "button": "left",
        "click_type": "single",
        "key": None,
        "position": "current",
        "x": 0,
        "y": 0,
        "spread": 0,
        "run_time": {"h": 0, "m": 0, "s": 0},
        "max_clicks": 0,
    },
    "behaviour": {
        "start_delay": 3,
        "hotkey_delay": 0,
        "hold_ms": 15,
        "keep_awake": True,
        "minimize_on_start": True,
        "record_path": True,
        "record_keys": True,
        "check_updates": True,
    },
    "hotkeys": {},
    "last_macro": None,
    "skip_version": None,
    "page": "clicker",
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            # An empty default dict is free-form (e.g. hotkeys): keep it all.
            out[key] = _merge(out[key], value) if out[key] else dict(value)
        elif key in out:
            out[key] = value
    return out


def load() -> dict:
    try:
        with open(CONFIG_FILE, encoding="utf-8") as fh:
            return _merge(DEFAULTS, json.load(fh))
    except (OSError, ValueError):
        return copy.deepcopy(DEFAULTS)


def save(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)
    os.replace(tmp, CONFIG_FILE)
