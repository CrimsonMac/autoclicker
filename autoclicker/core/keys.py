"""Key codes shared by every platform.

Macros and settings store keys as Linux input event codes (KEY_* in
linux/input-event-codes.h). For the main keyboard block these equal the PC
"set 1" scan codes that Windows uses, so translating is a small table.
"""

# code -> name, for the keys a keyboard can actually send.
NAMES: dict[int, str] = {
    1: "Esc", 2: "1", 3: "2", 4: "3", 5: "4", 6: "5", 7: "6", 8: "7", 9: "8", 10: "9", 11: "0",
    12: "-", 13: "=", 14: "Backspace", 15: "Tab",
    16: "Q", 17: "W", 18: "E", 19: "R", 20: "T", 21: "Y", 22: "U", 23: "I", 24: "O", 25: "P",
    26: "[", 27: "]", 28: "Enter", 29: "Left Ctrl",
    30: "A", 31: "S", 32: "D", 33: "F", 34: "G", 35: "H", 36: "J", 37: "K", 38: "L",
    39: ";", 40: "'", 41: "`", 42: "Left Shift", 43: "\\",
    44: "Z", 45: "X", 46: "C", 47: "V", 48: "B", 49: "N", 50: "M",
    51: ",", 52: ".", 53: "/", 54: "Right Shift", 55: "Num *", 56: "Left Alt", 57: "Space", 58: "Caps Lock",
    59: "F1", 60: "F2", 61: "F3", 62: "F4", 63: "F5", 64: "F6", 65: "F7", 66: "F8", 67: "F9", 68: "F10",
    69: "Num Lock", 70: "Scroll Lock",
    71: "Num 7", 72: "Num 8", 73: "Num 9", 74: "Num -", 75: "Num 4", 76: "Num 5", 77: "Num 6", 78: "Num +",
    79: "Num 1", 80: "Num 2", 81: "Num 3", 82: "Num 0", 83: "Num .",
    86: "\\ (ISO)", 87: "F11", 88: "F12",
    96: "Num Enter", 97: "Right Ctrl", 98: "Num /", 99: "Print Screen", 100: "Right Alt",
    102: "Home", 103: "Up", 104: "Page Up", 105: "Left", 106: "Right", 107: "End", 108: "Down",
    109: "Page Down", 110: "Insert", 111: "Delete",
    113: "Mute", 114: "Volume Down", 115: "Volume Up", 119: "Pause",
    125: "Left Super", 126: "Right Super", 127: "Menu",
    163: "Next Track", 164: "Play/Pause", 165: "Previous Track", 166: "Stop Media",
    **{183 + i: f"F{13 + i}" for i in range(12)},
}

# Mouse buttons, by name, as stored in macros.
BUTTONS = ("left", "right", "middle", "back", "forward")


def key_name(code) -> str:
    if code is None:
        return "Not set"
    return NAMES.get(int(code), f"Key {code}")


# --- Qt key -> code --------------------------------------------------------
# Qt's portable key names (QKeySequence.toString) for keys whose name differs
# from the table above.
_QT_ALIASES = {
    "ESC": 1, "RETURN": 28, "ENTER": 96, "BACKSPACE": 14, "TAB": 15, "SPACE": 57,
    "INS": 110, "DEL": 111, "HOME": 102, "END": 107, "PGUP": 104, "PGDOWN": 109,
    "LEFT": 105, "RIGHT": 106, "UP": 103, "DOWN": 108, "PAUSE": 119, "PRINT": 99,
    "SCROLLLOCK": 70, "NUMLOCK": 69, "CAPSLOCK": 58, "MENU": 127,
}
_BY_NAME = {name.upper(): code for code, name in NAMES.items()}


def code_from_qt_name(portable_text: str):
    """Code of a hotkey's main key, from QKeySequence.toString(PortableText)."""
    main = portable_text.split("+")[-1].strip().upper() if portable_text else ""
    if not main:
        return None
    return _QT_ALIASES.get(main.replace(" ", "")) or _BY_NAME.get(main)


# --- Windows scan codes ----------------------------------------------------
# Codes 1..88 are the same as the plain set-1 scan code. These need the E0
# ("extended") prefix or a different scan code.
_WIN_EXTENDED = {
    96: 0x1C, 97: 0x1D, 98: 0x35, 99: 0x37, 100: 0x38, 102: 0x47, 103: 0x48, 104: 0x49,
    105: 0x4B, 106: 0x4D, 107: 0x4F, 108: 0x50, 109: 0x51, 110: 0x52, 111: 0x53,
    113: 0x20, 114: 0x2E, 115: 0x30, 125: 0x5B, 126: 0x5C, 127: 0x5D,
    163: 0x19, 164: 0x22, 165: 0x10, 166: 0x24,
}
_WIN_PLAIN = {**{183 + i: 0x64 + i for i in range(11)}, 194: 0x76}  # F13..F24
_WIN_EXT_REVERSE = {scan: code for code, scan in _WIN_EXTENDED.items()}
_WIN_PLAIN_REVERSE = {scan: code for code, scan in _WIN_PLAIN.items()}

# Keys sent and recognised by virtual key: Pause has no plain scan code
# (E1 1D 45), and Num Lock shares 0x45 with it.
WIN_VK = {119: 0x13, 69: 0x90}
_WIN_VK_REVERSE = {vk: code for code, vk in WIN_VK.items()}


def to_windows_scan(code: int):
    """(scan code, extended) for SendInput, or None when the key goes by virtual key (WIN_VK)."""
    code = int(code)
    if code in WIN_VK:
        return None
    if code in _WIN_EXTENDED:
        return _WIN_EXTENDED[code], True
    if code in _WIN_PLAIN:
        return _WIN_PLAIN[code], False
    if 1 <= code <= 88:
        return code, False
    return None


def from_windows_scan(scan: int, extended: bool, vk: int = 0):
    """Code for a Windows key event. Pass the virtual key when known (hooks)."""
    if vk in _WIN_VK_REVERSE:
        return _WIN_VK_REVERSE[vk]
    if scan == 0x45:  # without a virtual key: Qt reports Num Lock as E0 45, Pause as 45
        return 69 if extended else 119
    if extended:
        return _WIN_EXT_REVERSE.get(scan)
    if scan in _WIN_PLAIN_REVERSE:
        return _WIN_PLAIN_REVERSE[scan]
    if 1 <= scan <= 88:
        return scan
    return None
