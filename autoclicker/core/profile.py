"""Clicker profiles and the run settings every profile (clicker or macro) carries.

Run settings decide how a profile starts and behaves around a run:

    delay_mode    "add"      the profile's start delays are added to the global ones
                  "replace"  the profile's start delays are used instead of the global ones
    start_delay   seconds before starting from the on-screen button
    hotkey_delay  seconds before starting from the hotkey
    hold_ms       how long clicks and key presses are held; 0 = the global setting
    window        "global" | "hide" | "keep": hide the window while running?
    show_after    bring a hidden window back when the run ends
    notify        tray notification when a run ends while the window is hidden

Delays are never negative: anything below zero (or not a number) counts as zero.
"""

import copy
import uuid

DELAY_MODES = ("add", "replace")
WINDOW_MODES = ("global", "hide", "keep")
MAX_DELAY_S = 3600
MAX_HOLD_MS = 1000

DEFAULT_RUN = {
    "delay_mode": "add",
    "start_delay": 0,
    "hotkey_delay": 0,
    "hold_ms": 0,
    "window": "global",
    "show_after": True,
    "notify": True,
}

DEFAULT_CLICKER = {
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
}


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def _non_negative(value, cap: int) -> int:
    try:
        number = int(float(value))
    except (TypeError, ValueError, OverflowError):
        return 0
    return min(max(number, 0), cap)


def run_settings(data: dict | None) -> dict:
    """Complete, cleaned-up run settings from whatever was stored."""
    data = data if isinstance(data, dict) else {}
    out = copy.deepcopy(DEFAULT_RUN)
    out["delay_mode"] = data.get("delay_mode") if data.get("delay_mode") in DELAY_MODES else "add"
    out["start_delay"] = _non_negative(data.get("start_delay", 0), MAX_DELAY_S)
    out["hotkey_delay"] = _non_negative(data.get("hotkey_delay", 0), MAX_DELAY_S)
    out["hold_ms"] = _non_negative(data.get("hold_ms", 0), MAX_HOLD_MS)
    out["window"] = data.get("window") if data.get("window") in WINDOW_MODES else "global"
    out["show_after"] = bool(data.get("show_after", True))
    out["notify"] = bool(data.get("notify", True))
    return out


def combine_delay(global_s, profile_s, mode: str) -> int:
    """The start delay a run uses. "add": global + profile; "replace": profile only."""
    g = _non_negative(global_s, MAX_DELAY_S)
    p = _non_negative(profile_s, MAX_DELAY_S)
    return p if mode == "replace" else g + p


def start_delay(behaviour: dict, run: dict, from_button: bool) -> int:
    run = run_settings(run)
    if from_button:
        return combine_delay(behaviour.get("start_delay", 0), run["start_delay"], run["delay_mode"])
    return combine_delay(behaviour.get("hotkey_delay", 0), run["hotkey_delay"], run["delay_mode"])


def hold_seconds(behaviour: dict, run: dict) -> float:
    ms = run_settings(run)["hold_ms"] or _non_negative(behaviour.get("hold_ms", 15), MAX_HOLD_MS) or 15
    return ms / 1000


def hides_window(behaviour: dict, run: dict) -> bool:
    mode = run_settings(run)["window"]
    return bool(behaviour.get("minimize_on_start", True)) if mode == "global" else mode == "hide"


def clicker_profile(data: dict | None, name: str = "Default") -> dict:
    """A complete clicker profile: id, name, the clicker settings and run settings."""
    data = data if isinstance(data, dict) else {}
    out = copy.deepcopy(DEFAULT_CLICKER)
    for key in DEFAULT_CLICKER:
        if key in data:
            out[key] = copy.deepcopy(data[key])
    out["id"] = str(data.get("id") or new_id())
    out["name"] = str(data.get("name") or name).strip() or name
    out["run"] = run_settings(data.get("run"))
    return out
