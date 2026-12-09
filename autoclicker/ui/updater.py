"""Update prompt and download progress. Network work runs on a background thread."""

import re
import tarfile
import threading

from PyQt6.QtCore import QObject, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QMessageBox, QProgressDialog

from .. import APP_NAME, __version__
from ..core import update


def whats_new(body: str, limit: int = 8) -> str:
    """A short list of what changed: one line per top-level item of the "What's new" section.

    "- **Clicker profiles.** Save clicker setups..." becomes "•  Clicker profiles".
    Items without a bold lead are shortened to their first sentence.
    """
    body = (body or "").replace("\r\n", "\n")
    start = body.find("## What's new")
    section = body[start:].split("\n", 1)[1] if start >= 0 and "\n" in body[start:] else ("" if start >= 0 else body)
    section = section.split("\n## ", 1)[0]
    items = []
    for line in section.splitlines():
        if not line.startswith(("- ", "* ")):
            continue  # sub-items and paragraphs are left for the full notes
        text = line[2:].strip()
        bold = re.match(r"\*\*(.+?)\*\*\s*(.*)", text)
        if bold and not bold.group(1).endswith(":"):
            text = bold.group(1)
        else:  # plain item, or a label like "**Fixed:** what was fixed"
            text = re.split(r"(?<=[.!?])\s", text.replace("**", ""), maxsplit=1)[0]
        text = text.replace("`", "")
        text = text.strip().rstrip(".:")
        if len(text) > 60:
            text = text[:60].rsplit(" ", 1)[0] + "…"
        if text:
            items.append(text)
    if not items:
        plain = " ".join(section.replace("**", "").split())
        return plain if len(plain) <= 200 else plain[:200].rsplit(" ", 1)[0] + "…"
    extra = len(items) - limit
    lines = [f"•  {t}" for t in items[:limit]]
    if extra > 0:
        lines.append(f"…and {extra} more")
    return "\n".join(lines)


class Updater(QObject):
    checked = pyqtSignal(object, object, bool)  # release | None, error | None, manual
    _progress = pyqtSignal(int, int)
    _downloaded = pyqtSignal(object, object)  # path | None, error | None

    def __init__(self, parent_widget, is_busy, skip_version, set_skip, quit_app, parent=None):
        super().__init__(parent)
        self._parent_fn = parent_widget
        self._is_busy = is_busy
        self._skip_version = skip_version
        self._set_skip = set_skip
        self._quit = quit_app
        self._pending = None
        self._checking = False
        self._cancel = False
        self._dialog: QProgressDialog | None = None
        self._kind = None
        self.checked.connect(self._on_checked)
        self._progress.connect(self._on_progress)
        self._downloaded.connect(self._on_downloaded)

    def _parent(self):
        return self._parent_fn()

    # --- checking ------------------------------------------------------
    def check(self, manual: bool = False) -> None:
        if self._checking:
            return
        self._checking = True

        def work():
            try:
                self.checked.emit(update.fetch_latest(), None, manual)
            except update.UpdateError as ex:
                self.checked.emit(None, str(ex), manual)

        threading.Thread(target=work, name="update-check", daemon=True).start()

    def _on_checked(self, release, error, manual: bool) -> None:
        self._checking = False
        if error:
            if manual:
                QMessageBox.warning(self._parent(), "Check for updates", error)
            return
        tag = release["tag_name"]
        if not update.is_newer(tag):
            if manual:
                QMessageBox.information(self._parent(), "Check for updates", f"You have the newest version, {__version__}.")
            return
        if not manual and self._skip_version() == tag:
            return
        self._pending = (release, manual)
        self.show_pending()

    def show_pending(self) -> None:
        """Show a found update, unless a run or recording is going on (then it waits)."""
        if not self._pending or self._is_busy():
            return
        release, manual = self._pending
        self._pending = None
        self._prompt(release, manual)

    # --- prompting -----------------------------------------------------
    def _prompt(self, release: dict, manual: bool) -> None:
        tag = release["tag_name"]
        version = tag.lstrip("v")
        kind, reason = update.install_kind()
        asset = update.pick_asset(release, kind)
        box = QMessageBox(self._parent())
        box.setWindowTitle("Update available")
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(f"{APP_NAME} {version} is available. You have {__version__}.")
        notes = whats_new(release.get("body") or "")
        info = f"What's new:\n{notes}" if notes else ""
        if not asset:
            info = (info + "\n\n" if info else "") + (reason or "This release has no file for this system.")
        box.setInformativeText(info)
        update_btn = box.addButton("Update now" if asset else "Open download page", QMessageBox.ButtonRole.AcceptRole)
        notes_btn = box.addButton("Release notes", QMessageBox.ButtonRole.HelpRole)
        notes_btn.setToolTip("Open the full release notes on GitHub. This window stays open.")
        skip_btn = None if manual else box.addButton("Skip this version", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(update_btn)
        url = QUrl(release.get("html_url") or update.RELEASES_PAGE)
        while True:
            box.exec()
            clicked = box.clickedButton()
            if clicked is not notes_btn:
                break
            QDesktopServices.openUrl(url)  # then ask again
        if clicked is skip_btn and skip_btn is not None:
            self._set_skip(tag)
        elif clicked is update_btn:
            if asset:
                self._start_download(asset, kind)
            else:
                QDesktopServices.openUrl(url)

    # --- downloading ---------------------------------------------------
    def _start_download(self, asset: dict, kind: str) -> None:
        self._kind = kind
        self._cancel = False
        dlg = QProgressDialog("Downloading the update…", "Cancel", 0, 100, self._parent())
        dlg.setWindowTitle("Updating Autoclicker")
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.canceled.connect(lambda: setattr(self, "_cancel", True))
        dlg.show()
        self._dialog = dlg

        def work():
            try:
                path = update.download(asset, update.app_root(), self._progress.emit, lambda: self._cancel)
                self._downloaded.emit(path, None)
            except update.UpdateError as ex:
                self._downloaded.emit(None, str(ex))
            except Exception as ex:  # never leave the dialog hanging
                self._downloaded.emit(None, f"Download failed: {ex}")

        threading.Thread(target=work, name="update-download", daemon=True).start()

    def _on_progress(self, done: int, total: int) -> None:
        if self._dialog and total:
            self._dialog.setValue(min(100, done * 100 // total))
            self._dialog.setLabelText(f"Downloading the update…  {done / 1e6:.1f} of {total / 1e6:.1f} MB")

    def _on_downloaded(self, path, error) -> None:
        if self._dialog:
            self._dialog.close()
            self._dialog = None
        if error:
            if error != "Cancelled.":
                self._failed(error)
            return
        try:
            if self._kind == "exe":
                update.install_exe(path)
            else:
                update.install_archive(path)
            update.restart()
        except (OSError, update.UpdateError, tarfile.TarError) as ex:
            path.unlink(missing_ok=True)
            self._failed(f"The update couldn't be installed: {ex}")
            return
        self._quit()

    def _failed(self, message: str) -> None:
        box = QMessageBox(self._parent())
        box.setWindowTitle("Update failed")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(message)
        box.setInformativeText("Autoclicker is unchanged. You can download the new version yourself.")
        page = box.addButton("Open download page", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if box.clickedButton() is page:
            QDesktopServices.openUrl(QUrl(update.RELEASES_PAGE))
