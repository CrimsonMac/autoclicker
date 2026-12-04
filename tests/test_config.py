import unittest

from autoclicker import config


class Merge(unittest.TestCase):
    def test_unknown_keys_dropped_and_defaults_filled(self):
        cfg = config._merge(config.DEFAULTS, {"clicker": {"jitter": 0.5, "bogus": 1}, "nope": 2})
        self.assertEqual(cfg["clicker"]["jitter"], 0.5)
        self.assertNotIn("bogus", cfg["clicker"])
        self.assertNotIn("nope", cfg)
        self.assertEqual(cfg["behaviour"]["start_delay"], 3)

    def test_free_form_hotkeys_kept(self):
        cfg = config._merge(config.DEFAULTS, {"hotkeys": {"toggle-clicker": 123}})
        self.assertEqual(cfg["hotkeys"], {"toggle-clicker": 123})
        self.assertEqual(config.DEFAULTS["hotkeys"], {})


if __name__ == "__main__":
    unittest.main()
