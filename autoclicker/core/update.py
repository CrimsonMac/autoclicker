"""Update check and self-update from GitHub releases.

Only two kinds of installs replace themselves:

  exe      the Windows build (Autoclicker.exe, frozen by PyInstaller)
  archive  a folder unpacked from autoclicker-<version>-linux.tar.gz

Anything else (a git clone, a package, a read-only folder) only gets told
where to download the new version. Every download is checked against the
SHA-256 digest GitHub publishes for the release asset before it is used.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from .. import __version__
from ..paths import PKG_DIR

REPO = "CrimsonMac/autoclicker"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
USER_AGENT = f"Autoclicker/{__version__}"
TIMEOUT = 20


class UpdateError(Exception):
    pass


# --- versions ----------------------------------------------------------------
def parse_version(text: str) -> tuple[int, ...]:
    """"v0.2.1" -> (0, 2, 1). Anything after the numbers is ignored."""
    m = re.match(r"v?(\d+(?:\.\d+)*)", (text or "").strip())
    return tuple(int(p) for p in m.group(1).split(".")) if m else ()


def is_newer(candidate: str, current: str = __version__) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    n = max(len(a), len(b))
    return bool(a) and a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


# --- what kind of install is this ---------------------------------------------
def app_root() -> Path:
    """The install folder: the exe's folder on Windows, else the folder holding the package."""
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else PKG_DIR.parent


def install_kind() -> tuple[str | None, str]:
    """("exe" | "archive" | None, reason it can't update itself)."""
    root = app_root()
    if sys.platform == "win32":
        if not getattr(sys, "frozen", False):
            return None, "Running from source: update with git pull or download the new version."
        if not os.access(root, os.W_OK):
            return None, f"Autoclicker can't write to {root}."
        return "exe", ""
    if (root / ".git").exists():
        return None, "This is a git checkout: update it with git pull."
    if not ((root / "install.sh").is_file() and (root / "bin" / "autoclicker").is_file()):
        return None, "This copy wasn't installed from a release archive."
    if not os.access(root, os.W_OK):
        return None, f"Autoclicker can't write to {root}."
    return "archive", ""


def pick_asset(release: dict, kind: str | None) -> dict | None:
    for asset in release.get("assets") or []:
        name = asset.get("name", "")
        if (kind == "exe" and name == "Autoclicker.exe") or (kind == "archive" and name.endswith("-linux.tar.gz")):
            return asset
    return None


# --- network (blocking; run off the UI thread) -------------------------------------
def _open(url: str, accept: str):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    return urllib.request.urlopen(req, timeout=TIMEOUT)  # noqa: S310 (fixed https URLs)


def fetch_latest() -> dict:
    try:
        with _open(API_LATEST, "application/vnd.github+json") as resp:
            data = json.load(resp)
    except (OSError, ValueError) as ex:
        raise UpdateError(f"Couldn't reach GitHub: {ex}") from ex
    if not isinstance(data, dict) or not data.get("tag_name"):
        raise UpdateError("GitHub sent an unexpected answer.")
    return data


def download(asset: dict, dest_dir: Path, progress=None, cancelled=None) -> Path:
    """Download an asset into dest_dir and check its SHA-256. Returns the file."""
    digest = str(asset.get("digest") or "")
    if not digest.startswith("sha256:"):
        raise UpdateError("The release has no checksum for this file, so it wasn't downloaded.")
    expected = digest.split(":", 1)[1].lower()
    total = int(asset.get("size") or 0)
    fd, tmp = tempfile.mkstemp(prefix=".update-", suffix=".part", dir=dest_dir)
    path = Path(tmp)
    sha = hashlib.sha256()
    try:
        with os.fdopen(fd, "wb") as out, _open(asset["browser_download_url"], "application/octet-stream") as resp:
            done = 0
            while True:
                if cancelled and cancelled():
                    raise UpdateError("Cancelled.")
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                sha.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        if sha.hexdigest() != expected:
            raise UpdateError("The download doesn't match the release's checksum, so it wasn't used.")
        return path
    except BaseException as ex:
        path.unlink(missing_ok=True)
        if isinstance(ex, OSError):
            raise UpdateError(f"Download failed: {ex}") from ex
        raise


# --- installing ------------------------------------------------------------------
OLD_EXE_SUFFIX = ".old"
OLD_DIR = ".update-old"


def install_exe(new_file: Path, exe: Path | None = None) -> None:
    """Swap in a new exe. A running exe can't be overwritten on Windows, but it can be renamed."""
    exe = exe or Path(sys.executable).resolve()
    old = exe.with_name(exe.name + OLD_EXE_SUFFIX)
    old.unlink(missing_ok=True)
    os.replace(exe, old)
    try:
        os.replace(new_file, exe)
    except OSError:
        os.replace(old, exe)
        raise


def _extract(archive: Path, into: Path) -> Path:
    """Extract the archive safely; returns its single top-level folder."""
    with tarfile.open(archive) as tar:
        members = tar.getmembers()
        tops = {Path(m.name).parts[0] for m in members if m.name not in ("", ".")}
        for m in members:
            p = Path(m.name)
            if p.is_absolute() or ".." in p.parts or m.issym() or m.islnk() or m.isdev():
                raise UpdateError("The archive contains an unexpected entry.")
        if len(tops) != 1:
            raise UpdateError("The archive isn't laid out as expected.")
        if hasattr(tarfile, "data_filter"):
            tar.extractall(into, filter="data")
        else:  # Python < 3.12; members were checked above
            tar.extractall(into)  # noqa: S202
    top = into / tops.pop()
    if not (top / "autoclicker" / "__init__.py").is_file():
        raise UpdateError("The archive doesn't contain Autoclicker.")
    return top


def install_archive(archive: Path, root: Path | None = None) -> None:
    """Replace the files of an unpacked release with the new archive's, with rollback."""
    root = root or app_root()
    work = Path(tempfile.mkdtemp(prefix=".update-", dir=root))
    old_dir = root / OLD_DIR
    shutil.rmtree(old_dir, ignore_errors=True)
    old_dir.mkdir()
    moved: list[str] = []
    try:
        top = _extract(archive, work)
        names = sorted(p.name for p in top.iterdir())
        try:
            for name in names:
                if (root / name).exists() or (root / name).is_symlink():
                    os.replace(root / name, old_dir / name)
                moved.append(name)
                os.replace(top / name, root / name)
        except OSError:
            for name in reversed(moved):
                if (root / name).exists():
                    shutil.rmtree(root / name) if (root / name).is_dir() else (root / name).unlink()
                if (old_dir / name).exists():
                    os.replace(old_dir / name, root / name)
            raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
        archive.unlink(missing_ok=True)


def cleanup() -> None:
    """Remove what the previous update left behind (called at every start)."""
    try:
        root = app_root()
        if getattr(sys, "frozen", False):
            Path(sys.executable).with_name(Path(sys.executable).name + OLD_EXE_SUFFIX).unlink(missing_ok=True)
        else:
            shutil.rmtree(root / OLD_DIR, ignore_errors=True)
        for leftover in root.glob(".update-*"):
            shutil.rmtree(leftover, ignore_errors=True) if leftover.is_dir() else leftover.unlink(missing_ok=True)
    except OSError:
        pass  # the old exe may still be closing; next start tries again


def restart() -> None:
    """Start the updated copy; it waits for this one to quit."""
    args = [a for a in sys.argv[1:] if a not in ("--updated", "--hidden")] + ["--updated"]
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, *args]
        # Without this, a onefile build started from itself (same exe path) counts as
        # a helper of this process: it would reuse this process's unpacked files (the
        # old version) and keep them in use, so they can't be removed when this one
        # exits ("Failed to remove temporary directory").
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    else:
        root = app_root()
        cmd = [sys.executable, "-m", "autoclicker", *args]
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [str(root), os.environ.get("PYTHONPATH")])))
    kwargs: dict = {"close_fds": True, "env": env, "cwd": str(app_root())}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
        kwargs["stdin"] = kwargs["stdout"] = kwargs["stderr"] = subprocess.DEVNULL
    subprocess.Popen(cmd, **kwargs)  # noqa: S603
