import unittest

from autoclicker import config


class Merge(unittest.TestCase):
    def test_unknown_keys_dropped_and_defaults_filled(self):
        cfg = config._merge(config.DEFAULTS, {"behaviour": {"hold_ms": 30, "bogus": 1}, "nope": 2})
        self.assertEqual(cfg["behaviour"]["hold_ms"], 30)
        self.assertNotIn("bogus", cfg["behaviour"])
        self.assertNotIn("nope", cfg)
        self.assertEqual(cfg["behaviour"]["start_delay"], 3)

    def test_free_form_hotkeys_kept(self):
        cfg = config._merge(config.DEFAULTS, {"hotkeys": {"toggle-clicker": 123}})
        self.assertEqual(cfg["hotkeys"], {"toggle-clicker": 123})
        self.assertEqual(config.DEFAULTS["hotkeys"], {})


class ClickerProfiles(unittest.TestCase):
    def test_old_settings_become_default_profile(self):
        cfg = config._clean({"clicker": {"jitter": 0.5, "position": "fixed", "x": 700, "bogus": 1}})
        (only,) = cfg["clicker_profiles"]
        self.assertEqual(only["name"], "Default")
        self.assertEqual((only["jitter"], only["position"], only["x"]), (0.5, "fixed", 700))
        self.assertNotIn("bogus", only)
        self.assertEqual(only["run"]["delay_mode"], "add")
        self.assertEqual(cfg["clicker_profile"], only["id"])
        self.assertNotIn("clicker", cfg)

    def test_fresh_config_has_one_profile(self):
        cfg = config._clean({})
        self.assertEqual(len(cfg["clicker_profiles"]), 1)
        self.assertEqual(cfg["clicker_profiles"][0]["interval"]["ms"], 100)

    def test_profiles_kept_and_bad_selection_fixed(self):
        raw = {"clicker_profiles": [{"id": "a", "name": "Fast"}, {"id": "b", "name": "Slow"}, "junk"], "clicker_profile": "zz"}
        cfg = config._clean(raw)
        self.assertEqual([p["name"] for p in cfg["clicker_profiles"]], ["Fast", "Slow"])
        self.assertEqual(cfg["clicker_profile"], "a")
        cfg = config._clean(dict(raw, clicker_profile="b"))
        self.assertEqual(cfg["clicker_profile"], "b")


if __name__ == "__main__":
    unittest.main()
