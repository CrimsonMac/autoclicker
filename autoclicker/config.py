"""Persistent settings, stored as JSON in the config directory (see paths.py)."""

import copy
import json
import os

from .core.profile import clicker_profile
from .paths import CONFIG_DIR, CONFIG_FILE

DEFAULTS = {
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
    "clicker_profiles": [],
    "clicker_profile": None,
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


def _clean(raw: dict) -> dict:
    cfg = _merge(DEFAULTS, raw)
    profiles = raw.get("clicker_profiles")
    if not isinstance(profiles, list) or not profiles:
        # Before profiles there was one set of clicker settings: it becomes "Default".
        profiles = [raw.get("clicker") or {}]
    cfg["clicker_profiles"] = [clicker_profile(p) for p in profiles if isinstance(p, dict)] or [clicker_profile({})]
    ids = [p["id"] for p in cfg["clicker_profiles"]]
    if cfg["clicker_profile"] not in ids:
        cfg["clicker_profile"] = ids[0]
    return cfg


def load() -> dict:
    try:
        with open(CONFIG_FILE, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        raw = {}
    return _clean(raw if isinstance(raw, dict) else {})


def save(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)
    os.replace(tmp, CONFIG_FILE)
