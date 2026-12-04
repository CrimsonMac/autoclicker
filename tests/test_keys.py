import unittest

from autoclicker.core import keys


class WindowsScanCodes(unittest.TestCase):
    def test_round_trip(self):
        for code in keys.NAMES:
            mapped = keys.to_windows_scan(code)
            if mapped is None:
                self.assertIn(code, keys.WIN_VK, f"{keys.key_name(code)} has no Windows mapping")
                self.assertEqual(keys.from_windows_scan(0, False, keys.WIN_VK[code]), code)
                continue
            scan, extended = mapped
            self.assertEqual(keys.from_windows_scan(scan, extended), code, keys.key_name(code))

    def test_known_values(self):
        self.assertEqual(keys.to_windows_scan(30), (0x1E, False))  # A
        self.assertEqual(keys.to_windows_scan(103), (0x48, True))  # Up
        self.assertEqual(keys.to_windows_scan(97), (0x1D, True))  # Right Ctrl
        self.assertEqual(keys.to_windows_scan(183), (0x64, False))  # F13

    def test_num_lock_and_pause_without_vk(self):
        self.assertEqual(keys.from_windows_scan(0x45, True), 69)
        self.assertEqual(keys.from_windows_scan(0x45, False), 119)

    def test_unknown(self):
        self.assertIsNone(keys.to_windows_scan(240))
        self.assertIsNone(keys.from_windows_scan(0x7F, True))
        self.assertEqual(keys.key_name(None), "Not set")
        self.assertEqual(keys.key_name(999), "Key 999")


class QtNames(unittest.TestCase):
    def test_hotkey_main_key(self):
        self.assertEqual(keys.code_from_qt_name("F6"), 64)
        self.assertEqual(keys.code_from_qt_name("Ctrl+Shift+A"), 30)
        self.assertEqual(keys.code_from_qt_name("PgDown"), 109)
        self.assertIsNone(keys.code_from_qt_name(""))


if __name__ == "__main__":
    unittest.main()
