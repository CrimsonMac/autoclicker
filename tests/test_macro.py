import tempfile
import unittest
from pathlib import Path

from autoclicker.core.macro import Macro, MacroStore, build_steps, fmt_ms, group_rows, unique_name


class BuildSteps(unittest.TestCase):
    def test_click_with_path(self):
        events = [
            (0.00, "move", 10, 10),
            (0.05, "move", 20, 20),
            (0.10, "button", "left", True),
            (0.15, "button", "left", False),
        ]
        steps = build_steps(events, 0.0)
        self.assertEqual([s["type"] for s in steps], ["move", "move", "button", "button"])
        self.assertEqual(steps[2]["delay"], 50)

    def test_without_path_keeps_last_position(self):
        events = [(0.00 + i / 100, "move", i, i) for i in range(10)]
        events += [(0.2, "button", "left", True), (0.25, "button", "left", False)]
        steps = build_steps(events, 0.0, record_path=False)
        self.assertEqual(steps[0], {"type": "move", "delay": 0, "x": 9, "y": 9})
        self.assertEqual(len(steps), 3)

    def test_drops_orphan_release_and_releases_held(self):
        events = [
            (0.0, "key", 30, False),  # pressed before recording started
            (0.1, "key", 31, True),
            (0.2, "button", "right", True),
        ]
        steps = build_steps(events, 0.0)
        kinds = [(s["type"], s.get("code") or s.get("button"), s["down"]) for s in steps]
        self.assertEqual(kinds, [("key", 31, True), ("button", "right", True), ("button", "right", False), ("key", 31, False)])

    def test_cut_at(self):
        events = [(0.1, "key", 30, True), (0.2, "key", 30, False), (0.5, "button", "left", True)]
        steps = build_steps(events, 0.0, cut_at=0.4)
        self.assertEqual(len(steps), 2)

    def test_trailing_moves_dropped(self):
        events = [(0.1, "scroll", -120, 0), (0.2, "move", 5, 5)]
        self.assertEqual([s["type"] for s in build_steps(events, 0.0)], ["scroll"])


class Display(unittest.TestCase):
    def test_fmt_ms(self):
        self.assertEqual(fmt_ms(250), "250 ms")
        self.assertEqual(fmt_ms(2000), "2 s")
        self.assertEqual(fmt_ms(1500), "1.50 s")
        self.assertEqual(fmt_ms(125000), "2m 05s")

    def test_group_rows(self):
        steps = [
            {"type": "move", "delay": 0, "x": 1, "y": 1},
            {"type": "move", "delay": 10, "x": 2, "y": 2},
            {"type": "button", "delay": 5, "button": "left", "down": True},
            {"type": "button", "delay": 40, "button": "left", "down": False},
            {"type": "scroll", "delay": 100, "dy": -120, "dx": 0},
            {"type": "scroll", "delay": 50, "dy": -120, "dx": 0},
        ]
        rows = group_rows(steps)
        self.assertEqual([r[2] for r in rows], ["Mouse path", "Left click", "Scroll down"])
        self.assertEqual(rows[2][3], "2 notches")


class Store(unittest.TestCase):
    def test_save_rename_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = MacroStore(Path(tmp))
            m = Macro("Buy stuff", steps=[{"type": "wait", "delay": 100}])
            store.save(m)
            self.assertEqual(m.path.name, "buy-stuff.json")
            m.name = "Shop run"
            store.save(m)
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["shop-run.json"])
            loaded = store.load_all()
            self.assertEqual(loaded[0].name, "Shop run")
            self.assertEqual(loaded[0].duration_ms(), 100)
            store.delete(loaded[0])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_unique_name(self):
        self.assertEqual(unique_name(["Macro"], "Macro"), "Macro 2")
        self.assertEqual(unique_name(["macro", "Macro 2"], "Macro"), "Macro 3")
        self.assertEqual(unique_name([], "Macro"), "Macro")


if __name__ == "__main__":
    unittest.main()
