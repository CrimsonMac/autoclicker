"""Application controller: wires the window, tray, engine and platform backend."""

import signal
import sys
import time

from PyQt6.QtCore import QObject, Qt, QTimer
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import APP_ID, APP_NAME, config
from .core.engine import Engine
from .core import profile
from .core.actions import parse_profile_action, profile_action
from .core.macro import MacroError, MacroStore, build_steps
from .paths import RES_DIR
from .platform import backend
from .core import update
from .ui.picker import Picker
from .ui.profile_hotkeys import ProfileHotkeysDialog
from .ui.theme import STYLE
from .ui.updater import Updater
from .ui.window import MainWindow

REASONS = {
    "time": "run time reached",
    "count": "click limit reached",
    "done": "finished",
    "empty": "the macro has no steps",
    "stopped": "stopped",
}


def _clock(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


class Controller(QObject):
    def __init__(self, app: QApplication):
        super().__init__()
        self.app = app
        self.cfg = config.load()
        self.inj = backend.Injector()
        self.inj.open()
        self.engine = Engine(self.inj, self)
        self.hotkeys = backend.Hotkeys(self.cfg["hotkeys"], self._save_hotkeys, self)
        self.recorder = backend.Recorder()
        self.store = MacroStore()
        self.inhibitor = backend.Inhibitor()
        self.picker = Picker(self)
        self.updater = Updater(
            lambda: self.win if self.win.isVisible() else None, self.busy, lambda: self.cfg.get("skip_version"), self._skip_version, self.quit, self
        )

        self.run_started = 0.0
        self.run_info: dict = {}
        self.run_end: float | None = None
        self.counting_down = 0
        self.rec_macro = None
        self.rec_arming = 0
        self.rec_activated_at: float | None = None
        self.hid_for_run = False
        self.run_opts: dict = profile.run_settings(None)
        self._pick_callback = None
        self._hotkey_dialog: ProfileHotkeysDialog | None = None
        self.run_macro_id: str | None = None

        self.win = MainWindow(self.store)
        self.win.setWindowIcon(app.windowIcon())
        w = self.win
        w.clicker.set_profiles(self.cfg["clicker_profiles"], self.cfg["clicker_profile"])
        w.settings.set_behaviour(self.cfg["behaviour"])
        self._share_globals()
        w.macros.rec_path.setChecked(self.cfg["behaviour"]["record_path"])
        w.macros.rec_keys.setChecked(self.cfg["behaviour"]["record_keys"])
        w.macros.load(self.cfg.get("last_macro"))

        self._save_cfg_timer = QTimer(self, singleShot=True, interval=400, timeout=self._save_cfg)
        self._save_macro_timer = QTimer(self, singleShot=True, interval=400, timeout=self._save_macro)
        self._tick = QTimer(self, interval=500, timeout=self.update_status)
        self._arm_timer = QTimer(self, interval=1000, timeout=self._arm_tick)

        w.clicker.changed.connect(self._cfg_changed)
        w.clicker.pick_requested.connect(lambda: self.pick(w.clicker.set_point))
        w.clicker.key.capturing.connect(self.hotkeys.block)
        w.macros.on_key_capture = self.hotkeys.block
        w.macros.changed.connect(self._save_macro_timer.start)
        w.macros.selected.connect(self._macro_selected)
        w.macros.record_clicked.connect(lambda: self.toggle_record(from_ui=True))
        w.macros.pick_requested.connect(self.pick)
        w.macros.rec_path.toggled.connect(self._cfg_changed)
        w.macros.rec_keys.toggled.connect(self._cfg_changed)
        w.settings.behaviour_changed.connect(self._cfg_changed)
        w.settings.hotkey_changed.connect(self._set_hotkey)
        w.settings.grant_requested.connect(self.grant_access)
        w.settings.check_updates_requested.connect(lambda: self.updater.check(manual=True))
        w.settings.profile_hotkeys_requested.connect(self.edit_profile_hotkeys)
        w.clicker.list_changed.connect(self._sync_profile_hotkeys)
        w.macros.list_changed.connect(self._sync_profile_hotkeys)
        for edit in w.settings.hotkeys.values():
            edit._on_focus = self.hotkeys.block
        w.primary_clicked.connect(self._primary)
        w.page_changed.connect(self._page_changed)
        w.closing.connect(self.quit)

        self.engine.countdown.connect(self._on_countdown)
        self.engine.started.connect(self._on_started)
        self.engine.progress.connect(self._on_progress)
        self.engine.finished.connect(self._on_finished)
        self.hotkeys.activated.connect(self._on_hotkey)
        self.hotkeys.changed.connect(self._hotkeys_changed)
        self.picker.picked.connect(self._picked)
        self.picker.cancelled.connect(self._pick_done)
        app.applicationStateChanged.connect(self._app_state)

        self._make_tray()
        self._sync_profile_hotkeys()
        self.hotkeys.register()
        w.set_page(self.cfg.get("page", "clicker"))
        self.refresh_access()
        self.update_status()

    # --- window / tray -------------------------------------------------
    def _make_tray(self):
        self.tray = QSystemTrayIcon(self.app.windowIcon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        self.tray_show = menu.addAction("Show window", self.toggle_window)
        menu.addSeparator()
        self.tray_clicker = menu.addAction("Start clicker", self.toggle_clicker)
        self.tray_macro = menu.addAction("Play macro", self.toggle_macro)
        menu.addSeparator()
        menu.addAction(QAction("Quit", menu, triggered=self.quit))
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.toggle_window() if reason == QSystemTrayIcon.ActivationReason.Trigger else None
        )
        self._tray_menu = menu
        self.tray.show()

    def show_window(self, activate: bool = False):
        # Only ask for focus when the user asked for the window. An activation
        # request makes KWin show launch feedback (the icon at the cursor), and
        # would steal focus from a game after a run.
        self.win.show()
        if activate:
            self.win.raise_()
            self.win.activateWindow()

    def toggle_window(self):
        if self.win.isVisible():
            self.win.hide()
        else:
            self.show_window(activate=True)

    def _app_state(self, state):
        if state == Qt.ApplicationState.ApplicationActive and self.recorder.active and self.rec_activated_at is None:
            if time.monotonic() - self.recorder.started_at > 0.5:
                self.rec_activated_at = time.monotonic()

    # --- settings ------------------------------------------------------
    def _share_globals(self):
        for card in (self.win.clicker.run, self.win.macros.run):
            card.set_globals(self.cfg["behaviour"])

    def _cfg_changed(self, *_):
        clicker = self.win.clicker
        self.cfg["clicker_profiles"] = [dict(p) for p in clicker.profiles]
        self.cfg["clicker_profile"] = clicker.current()["id"]
        self.cfg["behaviour"].update(self.win.settings.behaviour())
        self._share_globals()
        self.cfg["behaviour"]["record_path"] = self.win.macros.rec_path.isChecked()
        self.cfg["behaviour"]["record_keys"] = self.win.macros.rec_keys.isChecked()
        self._save_cfg_timer.start()

    def _save_cfg(self):
        try:
            config.save(self.cfg)
        except OSError:
            pass

    def _save_macro(self):
        m = self.win.macros.current()
        if m:
            self.store.save(m)

    def _macro_selected(self, name: str):
        self.cfg["last_macro"] = name
        self._save_cfg_timer.start()

    def _page_changed(self, page: str):
        self.cfg["page"] = page
        self._save_cfg_timer.start()
        self.update_status()

    def _set_hotkey(self, name: str, key: int):
        if key == self.hotkeys.keys.get(name, 0):
            return
        if key and any(k == key for n, k in self.hotkeys.keys.items() if n != name):
            parent = self._hotkey_dialog or self.win
            QMessageBox.warning(parent, "Hotkey taken", "Another Autoclicker hotkey already uses that key. Pick a different one.")
            self._hotkeys_changed()  # put the boxes back to the keys in use
            return
        actual = self.hotkeys.set_key(name, key)
        if key and actual != key:
            parent = self._hotkey_dialog or self.win
            QMessageBox.warning(parent, "Hotkey taken", "That key is already used by another shortcut. Pick a different one.")

    # --- profile hotkeys -----------------------------------------------
    def _sync_profile_hotkeys(self):
        """Tell the hotkey backend which profiles exist, so each can have a key."""
        extra = {profile_action("clicker", p["id"]): f"Start clicker profile “{p['name']}”" for p in self.win.clicker.profiles}
        extra.update({profile_action("macro", m.id): f"Play macro “{m.name}”" for m in self.win.macros.macros})
        self.hotkeys.set_actions(extra)

    def edit_profile_hotkeys(self):
        if self._hotkey_dialog is not None:
            self._hotkey_dialog.raise_()
            self._hotkey_dialog.activateWindow()
            return
        dlg = ProfileHotkeysDialog(
            [(p["id"], p["name"]) for p in self.win.clicker.profiles],
            [(m.id, m.name) for m in self.win.macros.macros],
            self.hotkeys.keys, self.hotkeys.block, self.win,
        )
        dlg.hotkey_changed.connect(self._set_hotkey)
        self._hotkey_dialog = dlg
        try:
            dlg.exec()
        finally:
            self._hotkey_dialog = None
            self.hotkeys.block(False)

    def run_profile(self, kind: str, profile_id: str):
        """A profile hotkey: start that profile, or stop whatever is running."""
        if self.engine.running:
            self.engine.stop()
            return
        if self.recorder.active or self.rec_arming or self.picker.active:
            return
        if kind == "clicker":
            if self.win.clicker.select(profile_id) is not None:
                self.toggle_clicker()
        elif self.win.macros.select(profile_id) is not None:
            self.toggle_macro()

    def _skip_version(self, tag: str):
        self.cfg["skip_version"] = tag
        self._save_cfg_timer.start()

    def _save_hotkeys(self, keys: dict):
        self.cfg["hotkeys"] = dict(keys)
        self._save_cfg_timer.start()

    def _hotkeys_changed(self):
        self.win.settings.set_hotkeys(self.hotkeys.keys)
        if self._hotkey_dialog is not None:
            self._hotkey_dialog.set_keys(self.hotkeys.keys)
        self.refresh_access()
        self.update_status()

    def refresh_access(self):
        self.win.settings.set_access(backend.access(self.inj, self.recorder, self.hotkeys))
        if not self.inj.ready:
            self.win.show_banner(
                "Autoclicker can't create its virtual mouse and keyboard yet.", "Allow access…", self.grant_access
            )
        else:
            self.win.hide_banner()

    def grant_access(self):
        backend.grant(self, self._granted)

    def _granted(self, ok: bool):
        if ok:
            QTimer.singleShot(800, self._after_grant)
        else:
            self.refresh_access()

    def _after_grant(self):
        if not self.inj.ready:
            self.inj.open()
        self.refresh_access()
        self.update_status()

    # --- picking -------------------------------------------------------
    def pick(self, callback):
        if self.picker.active or self.engine.running or self.recorder.active:
            return
        self._pick_callback = callback
        self.win.hide()
        QTimer.singleShot(150, self.picker.start)

    def _picked(self, x, y):
        cb, self._pick_callback = self._pick_callback, None
        self._pick_done()
        if cb:
            cb(x, y)

    def _pick_done(self):
        self.show_window()

    # --- running -------------------------------------------------------
    def busy(self) -> bool:
        return self.engine.running or self.recorder.active or bool(self.rec_arming)

    def _primary(self):
        if self.engine.running:
            self.engine.stop()
        elif self.recorder.active or self.rec_arming:
            self.toggle_record(from_ui=True)
        elif self.win.page() == "macros":
            self.toggle_macro(from_ui=True)
        else:
            self.toggle_clicker(from_ui=True)

    def _on_hotkey(self, action: str):
        if self.picker.active:
            return
        if action == "toggle-clicker":
            self.toggle_clicker()
        elif action == "toggle-macro":
            self.toggle_macro()
        elif action == "toggle-record":
            self.toggle_record()
        elif parse_profile_action(action):
            self.run_profile(*parse_profile_action(action))

    def _record_delay(self, from_ui: bool) -> int:
        """Recording uses the global button delay, and starts at once from the hotkey."""
        return int(self.cfg["behaviour"]["start_delay"]) if from_ui else 0

    def _hide_for_run(self, from_ui: bool, run: dict | None = None):
        hide = profile.hides_window(self.cfg["behaviour"], run) if run is not None else self.cfg["behaviour"]["minimize_on_start"]
        self.hid_for_run = from_ui and hide and self.win.isVisible()
        if self.hid_for_run:
            self.win.hide()

    def toggle_clicker(self, from_ui: bool = False):
        if self.engine.running:
            self.engine.stop()
            return
        if self.recorder.active or self.rec_arming:
            return
        problem = self.win.clicker.validate()
        if problem:
            self.show_window()
            self.win.set_page("clicker")
            self.win.set_status(problem)
            return
        c = self.win.clicker.current()
        opts = profile.run_settings(c.get("run"))
        iv, rt = c["interval"], c["run_time"]
        run = dict(c)
        run["interval"] = iv["h"] * 3600 + iv["m"] * 60 + iv["s"] + iv["ms"] / 1000
        run["run_time"] = rt["h"] * 3600 + rt["m"] * 60 + rt["s"]
        run["hold"] = profile.hold_seconds(self.cfg["behaviour"], opts)
        self.inj.prepare()
        self.run_info = {"mode": "clicker", "count": 0, "limit": run["max_clicks"], "name": c["name"]}
        self.run_end = run["run_time"] or None
        if self.engine.start_clicker(run, profile.start_delay(self.cfg["behaviour"], opts, from_ui)):
            self.run_opts = opts
            self._hide_for_run(from_ui, opts)
        self.update_status()

    def toggle_macro(self, from_ui: bool = False):
        if self.engine.running:
            self.engine.stop()
            return
        if self.recorder.active or self.rec_arming:
            return
        m = self.win.macros.current()
        if not m or not m.steps:
            self.show_window()
            self.win.set_page("macros")
            self.win.set_status("This macro has no steps yet. Record one or add steps.")
            return
        try:
            steps = self.win.macros.playable_steps(m)
        except MacroError as ex:
            self.show_window()
            self.win.set_page("macros")
            self.win.set_status(f"Can't play “{m.name}”: {ex}")
            return
        self.inj.prepare()
        opts = profile.run_settings(m.playback.get("run"))
        pb = dict(m.playback, hold=profile.hold_seconds(self.cfg["behaviour"], opts))
        rt = pb.get("run_time") or {}
        self.run_info = {"mode": "macro", "loop": 0, "repeat": int(pb.get("repeat", 1)), "name": m.name}
        self.run_end = (rt.get("h", 0) * 3600 + rt.get("m", 0) * 60 + rt.get("s", 0)) or None
        if self.engine.start_macro(steps, pb, profile.start_delay(self.cfg["behaviour"], opts, from_ui)):
            self.run_opts = opts
            self.run_macro_id = m.id
            self._hide_for_run(from_ui, opts)
        self.update_status()

    def _on_countdown(self, left: int):
        self.counting_down = left
        self.update_status()

    def _on_started(self, mode: str):
        self.counting_down = 0
        self.run_started = time.monotonic()
        if self.cfg["behaviour"]["keep_awake"]:
            self.inhibitor.acquire("Autoclicker is running")
        self._tick.start()
        self.update_status()

    def _on_progress(self, info: dict):
        self.run_info.update(info)
        if self.run_macro_id is not None and "src" in info:
            self.win.macros.highlight(self.run_macro_id, info["src"])

    def _on_finished(self, mode: str, reason: str):
        self.counting_down = 0
        self.run_macro_id = None
        self.win.macros.highlight(None, None)
        self._tick.stop()
        self.inhibitor.release()
        elapsed = time.monotonic() - self.run_started if self.run_started else 0
        what = (f"{self.run_info.get('count', 0):,} clicks" if mode == "clicker"
                else f"{self.run_info.get('loop', 0)} run(s) of “{self.run_info.get('name', '')}”")
        why = REASONS.get(reason, reason)
        ran = bool(self.run_started)
        msg = f"Done: {what} in {_clock(elapsed)}, {why}." if ran else "Cancelled."
        self.run_started = 0.0
        self.update_status(msg)
        opts = self.run_opts
        if self.hid_for_run and (opts["show_after"] or not ran):
            self.hid_for_run = False
            self.show_window()
        else:
            self.hid_for_run = False
            if not self.win.isVisible() and reason != "stopped" and opts["notify"]:
                self.tray.showMessage(APP_NAME, msg, self.app.windowIcon(), 5000)
        QTimer.singleShot(1500, self.updater.show_pending)

    # --- recording -----------------------------------------------------
    def toggle_record(self, from_ui: bool = False):
        if self.recorder.active:
            self._stop_record(from_ui)
            return
        if self.rec_arming:
            self._arm_timer.stop()
            self.rec_arming = 0
            if self.hid_for_run:
                self.hid_for_run = False
                self.show_window()
            self.update_status("Recording cancelled.")
            return
        if self.engine.running:
            return
        if not self.recorder.available():
            self.show_window()
            self.win.set_page("settings")
            self.win.show_banner(
                "Recording needs one-time access to read your keyboard and mouse.", "Allow access…", self.grant_access
            )
            return
        macros = self.win.macros
        if self.win.page() != "macros":
            self.win.set_page("macros")
        m = macros.current()
        if m and m.steps:
            if from_ui:
                box = QMessageBox(self.win)
                box.setWindowTitle("Record macro")
                box.setText(f"“{m.name}” already has steps.")
                replace = box.addButton("Replace them", QMessageBox.ButtonRole.DestructiveRole)
                new = box.addButton("Record a new macro", QMessageBox.ButtonRole.AcceptRole)
                box.addButton(QMessageBox.StandardButton.Cancel)
                box.exec()
                if box.clickedButton() is new:
                    m = macros.new_macro()
                elif box.clickedButton() is not replace:
                    return
            else:
                m = macros.new_macro()
        self.rec_macro = m
        self.rec_arming = self._record_delay(from_ui)
        self._hide_for_run(from_ui)
        if self.rec_arming:
            self._arm_timer.start()
            self.update_status()
        else:
            self._begin_record()

    def _arm_tick(self):
        self.rec_arming -= 1
        if self.rec_arming <= 0:
            self._arm_timer.stop()
            self.rec_arming = 0
            self._begin_record()
        else:
            self.update_status()

    def _begin_record(self):
        self.recorder.ignore_keys = self.hotkeys.ignore_codes()
        try:
            self.recorder.start(keys=self.win.macros.rec_keys.isChecked(), mouse=True)
        except PermissionError as ex:
            self.show_window()
            self.update_status(f"Can't record: {ex}")
            return
        self.rec_activated_at = None
        if self.recorder.warning:
            self.tray.showMessage(APP_NAME, self.recorder.warning, self.app.windowIcon(), 5000)
        self.win.macros.set_recording(True, self.hotkeys.text("toggle-record"))
        self.update_status()

    def _stop_record(self, from_ui: bool):
        now = time.monotonic()
        events = self.recorder.stop()
        start = self.recorder.started_at
        cut = None
        if from_ui:
            # Drop the clicks used to come back to this window and press Stop.
            base = self.rec_activated_at or now
            downs = [ev[0] for ev in events if ev[1] == "button" and ev[3] and ev[0] <= base and base - ev[0] <= 2.0]
            cut = downs[-1] if downs else base
        steps = build_steps(events, start, self.win.macros.rec_path.isChecked(), cut)
        m = self.rec_macro
        self.rec_macro = None
        macros = self.win.macros
        if m is not None:
            m.steps = steps
            self.store.save(m)
            if macros.current() is m:
                macros.refresh()
        macros.set_recording(False, self.hotkeys.text("toggle-record"))
        if self.hid_for_run:
            self.hid_for_run = False
            self.show_window()
        QTimer.singleShot(1500, self.updater.show_pending)
        rows = len(macros._rows) if macros.current() is m else len(steps)
        self.update_status(f"Recorded {rows} actions ({len(steps)} steps)." if steps else "Nothing was recorded.")

    # --- status --------------------------------------------------------
    def update_status(self, message: str | None = None):
        w = self.win
        hk = self.hotkeys
        page = w.page()
        tray_tip = APP_NAME
        if self.rec_arming:
            w.set_status(f"Recording starts in {self.rec_arming}…", True)
            w.set_primary("Cancel", True)
            w.macros.set_recording(True, hk.text("toggle-record"))
        elif self.recorder.active:
            key = hk.text("toggle-record")
            w.set_status(f"Recording… press {key} to stop." if key else "Recording…", True)
            w.set_primary("Stop recording", True)
            tray_tip = f"{APP_NAME}: recording"
        elif self.engine.running:
            info = self.run_info
            if self.counting_down:
                text = f"Starting in {self.counting_down}…"
            else:
                elapsed = time.monotonic() - self.run_started
                if info.get("mode") == "clicker":
                    text = f"Clicking “{info.get('name', '')}”  ·  {info.get('count', 0):,}"
                    if info.get("limit"):
                        text += f" / {info['limit']:,}"
                    text += f" clicks  ·  {_clock(elapsed)}"
                else:
                    rep = info.get("repeat", 1)
                    text = f"Playing “{info.get('name', '')}”  ·  run {max(info.get('loop', 0), 1)}"
                    text += f" of {rep}" if rep else ""
                    text += f"  ·  {_clock(elapsed)}"
                if self.run_end:
                    text += f"  ·  {_clock(max(self.run_end - elapsed, 0))} left"
            tray_tip = f"{APP_NAME}: {text}"
            key = hk.text("toggle-clicker" if info.get("mode") == "clicker" else "toggle-macro")
            w.set_status(text, True)
            w.set_primary(f"Stop   {key}".rstrip(), True)
        else:
            if page == "macros":
                key, rkey = hk.text("toggle-macro"), hk.text("toggle-record")
                idle = "Ready." + (f"  {key} plays,  {rkey} records." if key and rkey else "")
                w.set_primary(f"Play macro   {key}".rstrip(), False, self.inj.ready)
            else:
                key = hk.text("toggle-clicker")
                idle = "Ready." + (f"  {key} starts and stops from anywhere." if key else "")
                w.set_primary(f"Start   {key}".rstrip(), False, self.inj.ready)
            w.set_status(message or idle)
        self.tray.setToolTip(tray_tip)
        self.tray_clicker.setText("Stop clicker" if self.engine.mode == "clicker" else "Start clicker")
        self.tray_macro.setText("Stop macro" if self.engine.mode == "macro" else "Play macro")
        self.tray_show.setText("Hide window" if w.isVisible() else "Show window")

    # --- shutdown ------------------------------------------------------
    def quit(self):
        if getattr(self, "_quitting", False):
            return
        self._quitting = True
        self.engine.stop(wait=True)
        if self.recorder.active:
            self.recorder.stop()
        self.recorder.shutdown()
        self.hotkeys.unregister()
        self.inhibitor.release()
        self.inj.release_all()
        self.inj.close()
        self._save_cfg()
        self._save_macro()
        self.tray.hide()
        self.app.quit()


def _single_instance(app: QApplication):
    """Return a listening server, or None if another instance was told to show itself."""
    probe = QLocalSocket()
    probe.connectToServer(APP_ID)
    # Right after an update the old copy is still quitting: wait for it.
    deadline = time.monotonic() + (15 if "--updated" in sys.argv else 0)
    connected = probe.waitForConnected(300)
    while connected and time.monotonic() < deadline:
        probe.disconnectFromServer()
        time.sleep(0.3)
        probe = QLocalSocket()
        probe.connectToServer(APP_ID)
        connected = probe.waitForConnected(300)
    if connected:
        probe.write(b"activate\n")
        probe.flush()
        probe.waitForBytesWritten(300)
        probe.disconnectFromServer()
        return None
    QLocalServer.removeServer(APP_ID)  # stale socket from a crash
    server = QLocalServer(app)
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    server.listen(APP_ID)
    return server


def _self_test(ctrl: "Controller") -> int:
    """Construct-and-exercise check used by CI (no input is sent)."""
    from .core import keys

    problems = []
    for code in (1, 28, 30, 57, 59, 87, 88, 96, 97, 100, 102, 103, 105, 106, 108, 110, 111, 125, 183):
        mapped = keys.to_windows_scan(code)
        if mapped is None or keys.from_windows_scan(mapped[0], mapped[1], 0) != code:
            problems.append(f"scan code round trip failed for {code}")
    if not ctrl.hotkeys.register():
        problems.append(f"hotkeys: {ctrl.hotkeys.error}")
    ctrl.hotkeys.unregister()
    if ctrl.recorder.available():
        try:
            ctrl.recorder.start(keys=True, mouse=True)
            time.sleep(0.2)
            ctrl.recorder.stop()
        except PermissionError as ex:
            problems.append(f"recorder: {ex}")
    from PyQt6.QtGui import QImageReader

    try:
        import ssl

        ssl.create_default_context()
    except Exception as ex:  # noqa: BLE001
        problems.append(f"no TLS for update checks: {ex}")
    if b"svg" not in [bytes(f) for f in QImageReader.supportedImageFormats()]:
        problems.append("Qt can't load SVG images (icons would be missing)")
    if not ctrl.inj.ready:
        problems.append(f"injector: {ctrl.inj.error}")
    ctrl.inj.prepare()
    ctrl.win.show()
    for page in ("macros", "settings", "clicker"):
        ctrl.win.set_page(page)
        QApplication.processEvents()
    for line in problems:
        print("FAIL", line)
    print("self-test", "failed" if problems else "passed", f"({backend.NAME})")
    ctrl.quit()
    return 1 if problems else 0


def main() -> int:
    QApplication.setDesktopFileName(APP_ID)
    app = QApplication(sys.argv)
    app.setApplicationName("autoclicker")
    app.setApplicationDisplayName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)

    self_test = "--self-test" in sys.argv
    server = None
    if not self_test:
        server = _single_instance(app)
        if server is None:
            return 0
    backend.init()
    update.cleanup()

    icon = QIcon.fromTheme(APP_ID)
    if icon.isNull():
        icon = QIcon(str(RES_DIR / "icons" / f"{APP_ID}.svg"))
        icon.addFile(str(RES_DIR / "icons" / "app-256.png"))
    app.setWindowIcon(icon)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)

    ctrl = Controller(app)
    if self_test:
        return _self_test(ctrl)

    def on_connection():
        sock = server.nextPendingConnection()
        sock.readyRead.connect(lambda: ctrl.show_window(activate=True) if b"activate" in bytes(sock.readAll()) else None)
        sock.disconnected.connect(sock.deleteLater)

    server.newConnection.connect(on_connection)
    signal.signal(signal.SIGINT, lambda *_: ctrl.quit())
    signal.signal(signal.SIGTERM, lambda *_: ctrl.quit())
    QTimer(app, interval=300, timeout=lambda: None).start()  # let Python see signals
    if "--hidden" not in sys.argv:
        ctrl.show_window()
    if ctrl.cfg["behaviour"].get("check_updates", True):
        QTimer.singleShot(4000, ctrl.updater.check)
    return app.exec()
