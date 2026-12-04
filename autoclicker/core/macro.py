"""Macro model, storage and conversion of raw recordings into steps.

A macro is a flat list of steps. Every step waits `delay` milliseconds, then
does one thing:

    move    x, y              move the cursor (logical desktop pixels)
    button  button, down      press or release a mouse button (drags work)
    click   button, count, [x, y]   full click, optionally at a position
    scroll  dy, dx            wheel, 120 = one notch, positive = up/right
    key     code, down        press or release a key (evdev code)
    tap     code              press and release a key
    wait                      only the delay
"""

import copy
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..paths import MACRO_DIR
from .keys import key_name

DEFAULT_PLAYBACK = {
    "repeat": 1,
    "run_time": {"h": 0, "m": 0, "s": 0},
    "speed": 1.0,
    "jitter_ms": 0,
    "loop_pause_ms": 0,
}

MOVE_SAMPLE_S = 0.010  # keep at most ~100 cursor samples per second


@dataclass
class Macro:
    name: str
    steps: list = field(default_factory=list)
    playback: dict = field(default_factory=lambda: copy.deepcopy(DEFAULT_PLAYBACK))
    path: Path | None = None

    def to_json(self) -> dict:
        return {"name": self.name, "version": 1, "playback": self.playback, "steps": self.steps}

    @classmethod
    def from_json(cls, data: dict, path: Path | None = None) -> "Macro":
        playback = copy.deepcopy(DEFAULT_PLAYBACK)
        playback.update(data.get("playback") or {})
        return cls(name=data.get("name") or "Macro", steps=list(data.get("steps") or []), playback=playback, path=path)

    def duration_ms(self) -> int:
        return sum(int(s.get("delay", 0)) for s in self.steps)


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", name).strip("-").lower()
    return slug or "macro"


class MacroStore:
    def __init__(self, directory: Path = MACRO_DIR):
        self.dir = directory

    def load_all(self) -> list[Macro]:
        macros = []
        for path in sorted(self.dir.glob("*.json")):
            try:
                with open(path, encoding="utf-8") as fh:
                    macros.append(Macro.from_json(json.load(fh), path))
            except (OSError, ValueError):
                continue
        macros.sort(key=lambda m: m.name.lower())
        return macros

    def save(self, macro: Macro) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        target = self.dir / f"{_slug(macro.name)}.json"
        n = 2
        while target.exists() and target != macro.path:
            target = self.dir / f"{_slug(macro.name)}-{n}.json"
            n += 1
        tmp = target.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(macro.to_json(), fh, indent=1)
        os.replace(tmp, target)
        if macro.path and macro.path != target:
            macro.path.unlink(missing_ok=True)
        macro.path = target

    def delete(self, macro: Macro) -> None:
        if macro.path:
            macro.path.unlink(missing_ok=True)
            macro.path = None


def unique_name(existing: list[str], base: str) -> str:
    taken = {n.lower() for n in existing}
    if base.lower() not in taken:
        return base
    n = 2
    while f"{base} {n}".lower() in taken:
        n += 1
    return f"{base} {n}"


def build_steps(events: list[tuple], start: float, record_path: bool = True, cut_at: float | None = None) -> list[dict]:
    """Turn raw (t, kind, ...) recorder events into macro steps.

    `cut_at` drops everything from that moment on (used when recording is
    stopped with the mouse, so the clicks on the app itself aren't kept).
    """
    events = [ev for ev in events if ev[0] >= start and (cut_at is None or ev[0] < cut_at)]
    while events and events[-1][1] == "move":
        events.pop()

    # Drop releases whose press happened before recording started, and
    # release anything still held at the end.
    held_keys, held_buttons, clean = set(), set(), []
    for ev in events:
        kind = ev[1]
        if kind == "key":
            if ev[3]:
                held_keys.add(ev[2])
            elif ev[2] in held_keys:
                held_keys.discard(ev[2])
            else:
                continue
        elif kind == "button":
            if ev[3]:
                held_buttons.add(ev[2])
            elif ev[2] in held_buttons:
                held_buttons.discard(ev[2])
            else:
                continue
        clean.append(ev)
    end_t = clean[-1][0] if clean else start
    clean += [(end_t, "button", b, False) for b in held_buttons]
    clean += [(end_t, "key", k, False) for k in held_keys]

    # Thin out cursor samples. Without a path, keep only where the cursor
    # was when something else happened.
    out, pending, last_move_t, last_pos = [], None, -1.0, None
    for ev in clean:
        if ev[1] == "move":
            pending = ev
            if record_path and ev[0] - last_move_t >= MOVE_SAMPLE_S and (ev[2], ev[3]) != last_pos:
                out.append(ev)
                last_move_t, last_pos, pending = ev[0], (ev[2], ev[3]), None
            continue
        if pending is not None and (pending[2], pending[3]) != last_pos:
            out.append(pending)
            last_pos = (pending[2], pending[3])
        pending = None
        out.append(ev)
    if record_path and pending is not None and (pending[2], pending[3]) != last_pos:
        out.append(pending)

    steps, prev_t = [], None
    for ev in out:
        delay = 0 if prev_t is None else max(0, round((ev[0] - prev_t) * 1000))
        prev_t = ev[0]
        kind = ev[1]
        if kind == "move":
            steps.append({"type": "move", "delay": delay, "x": ev[2], "y": ev[3]})
        elif kind == "button":
            steps.append({"type": "button", "delay": delay, "button": ev[2], "down": ev[3]})
        elif kind == "scroll":
            steps.append({"type": "scroll", "delay": delay, "dy": ev[2], "dx": ev[3]})
        elif kind == "key":
            steps.append({"type": "key", "delay": delay, "code": ev[2], "down": ev[3]})
    return steps


# --- display ---------------------------------------------------------------
BUTTON_LABEL = {"left": "Left", "right": "Right", "middle": "Middle", "back": "Back", "forward": "Forward"}


def fmt_ms(ms: int) -> str:
    if ms < 1000:
        return f"{ms} ms"
    s = ms / 1000
    if s < 60:
        return f"{s:.2f} s".replace(".00 s", " s")
    m, s = divmod(int(round(s)), 60)
    return f"{m}m {s:02d}s"


def group_rows(steps: list[dict]) -> list[tuple[int, int, str, str]]:
    """Collapse raw steps into readable rows: (first, last, action, detail)."""
    rows, i, n = [], 0, len(steps)
    while i < n:
        s, j = steps[i], i
        kind = s["type"]
        if kind == "move":
            while j + 1 < n and steps[j + 1]["type"] == "move":
                j += 1
            last = steps[j]
            if j > i:
                took = sum(int(steps[k].get("delay", 0)) for k in range(i + 1, j + 1))
                rows.append((i, j, "Mouse path", f"{j - i + 1} points → {last['x']}, {last['y']}  ·  {fmt_ms(took)}"))
            else:
                rows.append((i, j, "Move to", f"{s['x']}, {s['y']}"))
        elif kind == "button":
            name = BUTTON_LABEL.get(s["button"], s["button"])
            nxt = steps[i + 1] if i + 1 < n else None
            if s["down"] and nxt and nxt["type"] == "button" and nxt["button"] == s["button"] and not nxt["down"]:
                j = i + 1
                rows.append((i, j, f"{name} click", f"held {fmt_ms(int(nxt.get('delay', 0)))}"))
            else:
                rows.append((i, j, f"{name} {'press' if s['down'] else 'release'}", "hold / drag" if s["down"] else ""))
        elif kind == "key":
            nxt = steps[i + 1] if i + 1 < n else None
            if s["down"] and nxt and nxt["type"] == "key" and nxt["code"] == s["code"] and not nxt["down"]:
                j = i + 1
                rows.append((i, j, f"Press {key_name(s['code'])}", f"held {fmt_ms(int(nxt.get('delay', 0)))}"))
            else:
                rows.append((i, j, f"{key_name(s['code'])} {'down' if s['down'] else 'up'}", ""))
        elif kind == "scroll":
            total_y, total_x = int(s.get("dy", 0)), int(s.get("dx", 0))
            while (
                j + 1 < n and steps[j + 1]["type"] == "scroll" and int(steps[j + 1].get("delay", 0)) < 250
                and (int(steps[j + 1].get("dy", 0)) > 0) == (total_y > 0)
            ):
                j += 1
                total_y += int(steps[j].get("dy", 0))
                total_x += int(steps[j].get("dx", 0))
            if total_y:
                rows.append((i, j, f"Scroll {'up' if total_y > 0 else 'down'}", f"{abs(total_y) / 120:g} notches"))
            else:
                rows.append((i, j, f"Scroll {'right' if total_x > 0 else 'left'}", f"{abs(total_x) / 120:g} notches"))
        elif kind == "click":
            name = BUTTON_LABEL.get(s.get("button", "left"), "Left")
            where = f"at {s['x']}, {s['y']}" if s.get("x") is not None else "at cursor"
            rows.append((i, j, f"{name} {'double-click' if int(s.get('count', 1)) == 2 else 'click'}", where))
        elif kind == "tap":
            rows.append((i, j, f"Press {key_name(s['code'])}", ""))
        else:
            rows.append((i, j, "Wait", ""))
        i = j + 1
    return rows
