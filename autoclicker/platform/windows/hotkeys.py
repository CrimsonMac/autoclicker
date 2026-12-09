"""Windows: global hotkeys with RegisterHotKey.

Hotkeys belong to the thread that registers them, so a small thread owns them
and runs a message loop. Calls from the UI are queued to that thread.
"""

import ctypes
import queue
import threading

from PyQt6.QtCore import QObject, Qt, pyqtSignal

from ...core.actions import ACTIONS, key_code, key_text
from . import win32 as w

_MODIFIERS = (
    (Qt.KeyboardModifier.ShiftModifier, w.MOD_SHIFT),
    (Qt.KeyboardModifier.ControlModifier, w.MOD_CONTROL),
    (Qt.KeyboardModifier.AltModifier, w.MOD_ALT),
    (Qt.KeyboardModifier.MetaModifier, w.MOD_WIN),
)
_MODIFIER_MASK = 0xFE000000

K = Qt.Key
_SPECIAL_VK = {
    K.Key_Escape: 0x1B, K.Key_Tab: 0x09, K.Key_Backspace: 0x08, K.Key_Return: 0x0D, K.Key_Enter: 0x0D,
    K.Key_Insert: 0x2D, K.Key_Delete: 0x2E, K.Key_Pause: 0x13, K.Key_Print: 0x2C, K.Key_Home: 0x24,
    K.Key_End: 0x23, K.Key_Left: 0x25, K.Key_Up: 0x26, K.Key_Right: 0x27, K.Key_Down: 0x28,
    K.Key_PageUp: 0x21, K.Key_PageDown: 0x22, K.Key_Space: 0x20, K.Key_ScrollLock: 0x91,
    K.Key_NumLock: 0x90, K.Key_CapsLock: 0x14, K.Key_Menu: 0x5D,
}
_SPECIAL_VK = {k.value: v for k, v in _SPECIAL_VK.items()}


def qt_to_vk(combined: int):
    """(virtual key, modifiers) for RegisterHotKey, or None if the key has no plain VK."""
    key = combined & ~_MODIFIER_MASK
    mods = 0
    for qt_mod, win_mod in _MODIFIERS:
        if combined & qt_mod.value:
            mods |= win_mod
    if K.Key_F1.value <= key <= K.Key_F24.value:
        return 0x70 + (key - K.Key_F1.value), mods
    if ord("A") <= key <= ord("Z") or ord("0") <= key <= ord("9"):
        return key, mods
    if key in _SPECIAL_VK:
        return _SPECIAL_VK[key], mods
    return None


class Hotkeys(QObject):
    activated = pyqtSignal(str)
    changed = pyqtSignal()

    def __init__(self, saved: dict | None = None, save=None, parent=None):
        super().__init__(parent)
        saved = saved or {}
        self.keys: dict[str, int] = {name: int(saved.get(name, default.value)) for name, (_, default) in ACTIONS.items()}
        self._saved = dict(saved)
        self._ids = {name: i + 1 for i, name in enumerate(ACTIONS)}
        self._names = {i: name for name, i in self._ids.items()}
        self._next_id = len(self._ids) + 1
        self.extra: dict[str, str] = {}  # profile hotkeys: action name -> title
        self._save = save
        self._queue: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._tid = 0
        self._ready = threading.Event()
        self.available = False
        self.error: str | None = None

    # --- hotkey thread -------------------------------------------------
    def _run(self) -> None:
        self._tid = w.kernel32.GetCurrentThreadId()
        w.ensure_message_queue()
        self._ready.set()
        msg = w.W.MSG()
        while w.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == w.WM_HOTKEY:
                name = self._names.get(int(msg.wParam))
                if name:
                    self.activated.emit(name)
            elif msg.message == w.WM_APP:
                while not self._queue.empty():
                    fn, box, done = self._queue.get_nowait()
                    try:
                        box.append(fn())
                    except Exception as ex:
                        box.append(ex)
                    done.set()
        for i in self._ids.values():
            w.user32.UnregisterHotKey(None, i)

    def _call(self, fn):
        if not self._tid:
            return None
        box, done = [], threading.Event()
        self._queue.put((fn, box, done))
        w.user32.PostThreadMessageW(self._tid, w.WM_APP, 0, 0)
        done.wait(2.0)
        return box[0] if box and not isinstance(box[0], Exception) else None

    def _bind(self, name: str) -> bool:
        """Runs on the hotkey thread."""
        hotkey_id = self._ids[name]
        w.user32.UnregisterHotKey(None, hotkey_id)
        key = self.keys.get(name, 0)
        if not key:
            return True
        vk = qt_to_vk(key)
        if vk is None:
            return False
        return bool(w.user32.RegisterHotKey(None, hotkey_id, vk[1] | w.MOD_NOREPEAT, vk[0]))

    def _bind_all(self) -> dict:
        return {name: self._bind(name) for name in self._ids}

    def _unbind_all(self) -> None:
        for i in self._ids.values():
            w.user32.UnregisterHotKey(None, i)

    # --- public --------------------------------------------------------
    def register(self) -> bool:
        if self._thread is None:
            self._ready.clear()
            self._thread = threading.Thread(target=self._run, name="hotkeys", daemon=True)
            self._thread.start()
            self._ready.wait(2.0)
        results = self._call(self._bind_all) or {}
        failed = [name for name, ok in results.items() if not ok]
        for name in failed:
            self.keys[name] = 0
        self.available = bool(results)
        self.error = None if self.available else "The hotkey thread didn't start"
        if failed:
            self.error = "Some hotkeys are taken by another program"
        self.changed.emit()
        return self.available

    def set_actions(self, extra: dict[str, str]) -> None:
        """Set the profile hotkeys that exist (name -> title). Removed ones are forgotten."""
        if extra == self.extra:
            return
        removed = [n for n in self.extra if n not in extra]
        added = [n for n in extra if n not in self.extra]
        self.extra = dict(extra)
        for name in removed:
            self.keys[name] = 0
            self._call(lambda n=name: self._bind(n))  # unregisters it
            self._names.pop(self._ids.pop(name), None)
            self.keys.pop(name, None)
            self._saved.pop(name, None)
        for name in added:
            self._ids[name] = self._next_id
            self._names[self._next_id] = name
            self._next_id += 1
            self.keys[name] = int(self._saved.get(name, 0))
            if self.keys[name] and self._tid and not self._call(lambda n=name: self._bind(n)):
                self.keys[name] = 0
        if removed and self._save:
            self._save(dict(self.keys))
        self.changed.emit()

    def unregister(self) -> None:
        if self._tid:
            w.user32.PostThreadMessageW(self._tid, w.WM_QUIT, 0, 0)
            if self._thread:
                self._thread.join(1.0)
        self._thread, self._tid = None, 0

    def set_key(self, name: str, key: int) -> int:
        old = self.keys.get(name, 0)
        self.keys[name] = key
        if not self._call(lambda: self._bind(name)):
            self.keys[name] = old
            self._call(lambda: self._bind(name))
        self._saved[name] = self.keys[name]
        if self._save:
            self._save(dict(self.keys))
        self.changed.emit()
        return self.keys[name]

    def block(self, on: bool) -> None:
        """Release the hotkeys while the user types a new one."""
        self._call(self._unbind_all if on else self._bind_all)

    def text(self, name: str) -> str:
        return key_text(self.keys.get(name, 0))

    def ignore_codes(self) -> set[int]:
        return {c for c in (key_code(k) for k in self.keys.values()) if c is not None}
