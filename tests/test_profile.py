import unittest

from autoclicker.core import profile
from autoclicker.core.macro import Macro


class Delays(unittest.TestCase):
    def test_add_and_replace(self):
        self.assertEqual(profile.combine_delay(3, 2, "add"), 5)
        self.assertEqual(profile.combine_delay(3, 0, "add"), 3)
        self.assertEqual(profile.combine_delay(3, 0, "replace"), 0)
        self.assertEqual(profile.combine_delay(3, 7, "replace"), 7)
        self.assertEqual(profile.combine_delay(0, 0, "add"), 0)

    def test_negative_and_junk_count_as_zero(self):
        self.assertEqual(profile.combine_delay(3, -2, "add"), 3)
        self.assertEqual(profile.combine_delay(3, -2, "replace"), 0)
        self.assertEqual(profile.combine_delay(-5, 2, "add"), 2)
        self.assertEqual(profile.combine_delay("x", None, "add"), 0)
        self.assertEqual(profile.combine_delay(3, float("nan"), "add"), 3)
        self.assertEqual(profile.combine_delay(10**9, 10**9, "replace"), profile.MAX_DELAY_S)

    def test_unknown_mode_adds(self):
        self.assertEqual(profile.combine_delay(3, 2, "bogus"), 5)

    def test_start_delay_by_source(self):
        b = {"start_delay": 3, "hotkey_delay": 10}
        add = {"delay_mode": "add", "start_delay": 2, "hotkey_delay": 1}
        self.assertEqual(profile.start_delay(b, add, from_button=True), 5)
        self.assertEqual(profile.start_delay(b, add, from_button=False), 11)
        rep = dict(add, delay_mode="replace")
        self.assertEqual(profile.start_delay(b, rep, from_button=True), 2)
        self.assertEqual(profile.start_delay(b, rep, from_button=False), 1)
        self.assertEqual(profile.start_delay(b, None, from_button=True), 3)  # defaults: add 0


class RunSettings(unittest.TestCase):
    def test_cleaned(self):
        run = profile.run_settings({"delay_mode": "x", "start_delay": -4, "hotkey_delay": "7", "hold_ms": 99999, "window": "?"})
        self.assertEqual(run["delay_mode"], "add")
        self.assertEqual(run["start_delay"], 0)
        self.assertEqual(run["hotkey_delay"], 7)
        self.assertEqual(run["hold_ms"], profile.MAX_HOLD_MS)
        self.assertEqual(run["window"], "global")
        self.assertEqual(profile.run_settings("junk"), profile.DEFAULT_RUN)

    def test_hold(self):
        self.assertEqual(profile.hold_seconds({"hold_ms": 40}, {"hold_ms": 0}), 0.04)
        self.assertEqual(profile.hold_seconds({"hold_ms": 40}, {"hold_ms": 120}), 0.12)
        self.assertEqual(profile.hold_seconds({}, None), 0.015)

    def test_window(self):
        self.assertTrue(profile.hides_window({"minimize_on_start": True}, {"window": "global"}))
        self.assertFalse(profile.hides_window({"minimize_on_start": False}, {"window": "global"}))
        self.assertTrue(profile.hides_window({"minimize_on_start": False}, {"window": "hide"}))
        self.assertFalse(profile.hides_window({"minimize_on_start": True}, {"window": "keep"}))

    def test_macro_files_get_run_settings(self):
        m = Macro.from_json({"name": "Old", "playback": {"speed": 1.3}})
        self.assertEqual(m.playback["run"], profile.DEFAULT_RUN)
        m = Macro.from_json({"name": "New", "playback": {"run": {"delay_mode": "replace", "start_delay": -1}}})
        self.assertEqual((m.playback["run"]["delay_mode"], m.playback["run"]["start_delay"]), ("replace", 0))


if __name__ == "__main__":
    unittest.main()


class ProfileHotkeys(unittest.TestCase):
    def test_action_names(self):
        from autoclicker.core.actions import parse_profile_action, profile_action

        self.assertEqual(profile_action("clicker", "abc"), "run-clicker:abc")
        self.assertEqual(parse_profile_action("run-clicker:abc"), ("clicker", "abc"))
        self.assertEqual(parse_profile_action("run-macro:x1"), ("macro", "x1"))
        self.assertIsNone(parse_profile_action("toggle-clicker"))
        self.assertIsNone(parse_profile_action("run-macro:"))
