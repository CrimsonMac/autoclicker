import tempfile
import unittest
from pathlib import Path

import json

from autoclicker.core.macro import (
    Macro,
    MacroError,
    MacroStore,
    build_steps,
    expand,
    fmt_ms,
    group_rows,
    unique_name,
    uses,
)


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


def _call(target, delay=0, repeat=1, speed=1.0):
    return {"type": "macro", "delay": delay, "id": target.id, "repeat": repeat, "speed": speed}


class Chains(unittest.TestCase):
    def setUp(self):
        self.shop = Macro("Shop", [{"type": "click", "delay": 100, "button": "left"}, {"type": "wait", "delay": 300}])
        self.rebirth = Macro("Rebirth", [{"type": "tap", "delay": 260, "code": 30}])
        self.all = {m.id: m for m in (self.shop, self.rebirth)}

    def lookup(self, macro_id):
        return self.all.get(macro_id)

    def test_speeds_and_wait_before(self):
        chain = [_call(self.shop, delay=1000), _call(self.rebirth, speed=1.3)]
        steps = expand(chain, self.lookup)
        self.assertEqual([s["type"] for s in steps], ["click", "wait", "tap"])
        self.assertEqual(steps[0]["delay"], 1100)  # wait before + the shop's first delay
        self.assertEqual(steps[1]["delay"], 300)
        self.assertAlmostEqual(steps[2]["delay"], 200)  # 260 ms at 1.3x

    def test_repeat_and_nesting(self):
        inner = Macro("Inner", [_call(self.shop, repeat=2, speed=2.0)])
        self.all[inner.id] = inner
        steps = expand([_call(inner, speed=0.5, delay=50)], self.lookup)
        # Speeds multiply (2.0 * 0.5 = 1.0), the outer wait comes first only once.
        self.assertEqual([s["delay"] for s in steps], [150, 300, 100, 300])

    def test_source_steps_unchanged(self):
        expand([_call(self.shop, repeat=3, speed=2.0)], self.lookup)
        self.assertEqual(self.shop.steps[0]["delay"], 100)

    def test_empty_macro_keeps_its_wait(self):
        empty = Macro("Empty")
        self.all[empty.id] = empty
        self.assertEqual(expand([_call(empty, delay=500)], self.lookup), [{"type": "wait", "delay": 500}])

    def test_loop_and_missing(self):
        self.shop.steps.append(_call(self.rebirth))
        self.rebirth.steps.append(_call(self.shop))
        with self.assertRaises(MacroError):
            expand([_call(self.shop)], self.lookup)
        self.assertTrue(uses(self.rebirth, self.rebirth.id, self.lookup))
        with self.assertRaises(MacroError):
            expand([{"type": "macro", "id": "gone"}], self.lookup)

    def test_group_rows_names(self):
        rows = group_rows([_call(self.shop, repeat=2, speed=1.3)], {self.shop.id: "Shop"})
        self.assertEqual(rows[0][2:], ("Run “Shop”", "2×  ·  speed 1.3×"))
        self.assertEqual(group_rows([{"type": "macro", "id": "x"}])[0][2], "Run a deleted macro")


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

    def test_old_files_get_a_stable_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "old.json").write_text(json.dumps({"name": "Old", "steps": []}))
            first = MacroStore(Path(tmp)).load_all()[0].id
            self.assertEqual(MacroStore(Path(tmp)).load_all()[0].id, first)

    def test_unique_name(self):
        self.assertEqual(unique_name(["Macro"], "Macro"), "Macro 2")
        self.assertEqual(unique_name(["macro", "Macro 2"], "Macro"), "Macro 3")
        self.assertEqual(unique_name([], "Macro"), "Macro")


class PlaybackPosition(unittest.TestCase):
    def test_src_points_at_top_level_steps(self):
        from autoclicker.core.macro import Macro, playable

        sub = Macro("Sub", [{"type": "tap", "delay": 10, "code": 30}, {"type": "wait", "delay": 5}])
        steps = [
            {"type": "click", "delay": 0, "button": "left", "count": 1},
            {"type": "macro", "delay": 100, "id": sub.id, "repeat": 2, "speed": 1.0},
            {"type": "wait", "delay": 50},
        ]
        out = playable(steps, {sub.id: sub}.get)
        self.assertEqual([s["src"] for s in out], [0, 1, 1, 1, 1, 2])
        self.assertEqual(out[1]["delay"], 110)
        self.assertNotIn("src", sub.steps[0])  # the macro itself isn't changed


if __name__ == "__main__":
    unittest.main()
