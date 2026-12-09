"""Runs the clicker or a macro on a background thread."""

import random
import threading
import time

from PyQt6.QtCore import QObject, pyqtSignal


class Engine(QObject):
    started = pyqtSignal(str)            # mode: "clicker" | "macro"
    countdown = pyqtSignal(int)          # seconds left before starting
    progress = pyqtSignal(dict)
    finished = pyqtSignal(str, str)      # mode, reason

    def __init__(self, injector, parent=None):
        super().__init__(parent)
        self.inj = injector
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.mode: str | None = None
        self._hold = 0.015

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def stop(self, wait: bool = False) -> None:
        self._stop.set()
        if wait and self._thread is not None:
            self._thread.join(2.0)

    def start_clicker(self, cfg: dict, delay: int = 0) -> bool:
        return self._start("clicker", self._run_clicker, cfg, delay)

    def start_macro(self, steps: list, playback: dict, delay: int = 0) -> bool:
        return self._start("macro", self._run_macro, (list(steps), dict(playback)), delay)

    def _start(self, mode, fn, arg, delay) -> bool:
        if self.running or not self.inj.ready:
            return False
        self.mode = mode
        self._stop.clear()
        self._thread = threading.Thread(target=self._wrap, args=(mode, fn, arg, delay), name=mode, daemon=True)
        self._thread.start()
        return True

    def _wrap(self, mode, fn, arg, delay):
        reason = "stopped"
        try:
            for left in range(int(delay), 0, -1):
                self.countdown.emit(left)
                if self._stop.wait(1.0):
                    return
            self.started.emit(mode)
            reason = fn(arg)
        except Exception as ex:  # never leave keys held or the UI stuck
            reason = f"error: {ex}"
        finally:
            self.inj.release_all()
            self.mode = None
            self.finished.emit(mode, reason)

    def _sleep_until(self, target: float) -> bool:
        """Sleep until a monotonic deadline; False if stopped.

        Long waits wake up on stop; the last few milliseconds use time.sleep,
        which is precise on Windows too (Event.wait isn't).
        """
        while True:
            left = target - time.monotonic()
            if left <= 0:
                return not self._stop.is_set()
            if left > 0.03:
                if self._stop.wait(min(left - 0.02, 0.25)):
                    return False
            else:
                time.sleep(left)

    # --- clicker -------------------------------------------------------
    def _run_clicker(self, c: dict) -> str:
        start = time.monotonic()
        end = start + c["run_time"] if c["run_time"] > 0 else None
        count, next_at, last_emit = 0, start, 0.0
        while True:
            if c["max_clicks"] and count >= c["max_clicks"]:
                return "count"
            target = next_at if end is None else min(next_at, end)
            if not self._sleep_until(target):
                return "stopped"
            if end is not None and time.monotonic() >= end:
                return "time"

            if c["position"] == "fixed":
                spread = c["spread"]
                x = c["x"] + (random.randint(-spread, spread) if spread else 0)
                y = c["y"] + (random.randint(-spread, spread) if spread else 0)
                self.inj.move(x, y)
                time.sleep(0.008)
            if c["action"] == "key" and c["key"] is not None:
                self.inj.tap(c["key"], c["hold"])
            else:
                self.inj.click(c["button"], 2 if c["click_type"] == "double" else 1, c["hold"])
            count += 1

            interval = c["interval"]
            if c["jitter"]:
                interval += random.uniform(-c["jitter"], c["jitter"])
            now = time.monotonic()
            next_at = max(next_at + max(interval, 0.001), now)
            if now - last_emit >= 0.1 or interval >= 0.1:
                last_emit = now
                self.progress.emit({"count": count, "next_at": next_at})

    # --- macro ---------------------------------------------------------
    def _run_macro(self, arg) -> str:
        steps, pb = arg
        if not steps:
            return "empty"
        speed = max(float(pb.get("speed", 1.0)), 0.01)
        self._hold = max(float(pb.get("hold", 0.015)), 0.001)
        jitter = max(int(pb.get("jitter_ms", 0)), 0) / 1000
        pause = max(int(pb.get("loop_pause_ms", 0)), 0) / 1000
        repeat = max(int(pb.get("repeat", 1)), 0)
        rt = pb.get("run_time") or {}
        run_time = rt.get("h", 0) * 3600 + rt.get("m", 0) * 60 + rt.get("s", 0)
        start = time.monotonic()
        end = start + run_time if run_time > 0 else None

        loop = 0
        sched = start
        last_src = None
        while True:
            for index, step in enumerate(steps):
                delay = float(step.get("delay", 0)) / 1000
                if jitter and step["type"] != "move" and delay > 0:
                    delay = max(0.0, delay + random.uniform(-jitter, jitter))
                sched += delay / speed
                now = time.monotonic()
                if sched < now - 0.1:  # fell behind, don't rush to catch up
                    sched = now
                if end is not None and sched >= end:
                    self._sleep_until(end)
                    return "time" if not self._stop.is_set() else "stopped"
                if not self._sleep_until(sched):
                    return "stopped"
                self._exec(step)
                src = step.get("src")
                if step["type"] != "move" or src != last_src:  # mouse paths: once per row
                    last_src = src
                    self.progress.emit({"loop": loop + 1, "step": index + 1, "src": src})
            loop += 1
            self.progress.emit({"loop": loop, "step": len(steps)})
            if repeat and loop >= repeat:
                return "done"
            sched = max(sched, time.monotonic()) + pause
            if end is not None and sched >= end:
                self._sleep_until(end)
                return "time" if not self._stop.is_set() else "stopped"

    def _exec(self, s: dict) -> None:
        kind = s["type"]
        if kind == "move":
            self.inj.move(s["x"], s["y"])
        elif kind == "button":
            self.inj.button(s["button"], s["down"])
        elif kind == "click":
            if s.get("x") is not None:
                self.inj.move(s["x"], s["y"])
                time.sleep(0.008)
            self.inj.click(s.get("button", "left"), int(s.get("count", 1)), self._hold)
        elif kind == "scroll":
            self.inj.scroll(int(s.get("dy", 0)), int(s.get("dx", 0)))
        elif kind == "key":
            self.inj.key(s["code"], s["down"])
        elif kind == "tap":
            self.inj.tap(s["code"], self._hold)
