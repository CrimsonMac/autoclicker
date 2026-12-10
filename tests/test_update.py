import hashlib
import io
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from autoclicker.core import update


def _asset(path: Path, name: str, digest: str | None = None) -> dict:
    data = path.read_bytes()
    return {
        "name": name,
        "size": len(data),
        "digest": digest if digest is not None else "sha256:" + hashlib.sha256(data).hexdigest(),
        "browser_download_url": path.as_uri(),
    }


def _tarball(path: Path, files: dict[str, str], top: str = "autoclicker-9.9.9") -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(f"{top}/{name}" if top else name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


class Versions(unittest.TestCase):
    def test_compare(self):
        self.assertTrue(update.is_newer("v0.2.1", "0.2.0"))
        self.assertTrue(update.is_newer("v0.10.0", "0.9.9"))
        self.assertTrue(update.is_newer("v1.0", "0.9"))
        self.assertFalse(update.is_newer("v0.2.0", "0.2.0"))
        self.assertFalse(update.is_newer("v0.2", "0.2.0"))
        self.assertFalse(update.is_newer("v0.1.9", "0.2.0"))
        self.assertFalse(update.is_newer("nightly", "0.2.0"))

    def test_pick_asset(self):
        release = {"assets": [{"name": "Autoclicker.exe"}, {"name": "autoclicker-0.2.1-linux.tar.gz"}]}
        self.assertEqual(update.pick_asset(release, "exe")["name"], "Autoclicker.exe")
        self.assertEqual(update.pick_asset(release, "archive")["name"], "autoclicker-0.2.1-linux.tar.gz")
        self.assertIsNone(update.pick_asset(release, None))
        self.assertIsNone(update.pick_asset({"assets": []}, "exe"))


class InstallKind(unittest.TestCase):
    def test_kinds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with mock.patch.object(update, "app_root", return_value=root), mock.patch.object(update.sys, "platform", "linux"):
                self.assertIsNone(update.install_kind()[0])  # not a release folder
                (root / "bin").mkdir()
                (root / "bin" / "autoclicker").write_text("")
                (root / "install.sh").write_text("")
                self.assertEqual(update.install_kind()[0], "archive")
                (root / ".git").mkdir()
                kind, reason = update.install_kind()
                self.assertIsNone(kind)
                self.assertIn("git", reason)


class Download(unittest.TestCase):
    def test_checks_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp, "file.bin")
            src.write_bytes(b"x" * 300_000)
            seen = []
            out = update.download(_asset(src, "f"), Path(tmp), lambda d, t: seen.append((d, t)))
            self.assertEqual(out.read_bytes(), src.read_bytes())
            self.assertEqual(seen[-1], (300_000, 300_000))
            with self.assertRaises(update.UpdateError):
                update.download(_asset(src, "f", "sha256:" + "0" * 64), Path(tmp))
            with self.assertRaises(update.UpdateError):
                update.download(_asset(src, "f", ""), Path(tmp))
            self.assertEqual(sorted(p.name for p in Path(tmp).glob(".update-*")), [out.name])  # no leftovers


class Install(unittest.TestCase):
    def test_exe_swap(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe, new = Path(tmp, "Autoclicker.exe"), Path(tmp, ".update-new")
            exe.write_text("old")
            new.write_text("new")
            update.install_exe(new, exe)
            self.assertEqual(exe.read_text(), "new")
            self.assertEqual(Path(tmp, "Autoclicker.exe.old").read_text(), "old")

    def test_archive_swap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp, "app")
            (root / "autoclicker").mkdir(parents=True)
            (root / "autoclicker" / "__init__.py").write_text("old")
            (root / "autoclicker" / "gone.py").write_text("old")
            (root / "README.md").write_text("old")
            (root / "notes.txt").write_text("mine")  # not part of the release: kept
            archive = _tarball(Path(tmp, "new.tar.gz"), {"autoclicker/__init__.py": "new", "README.md": "new"})
            update.install_archive(archive, root)
            self.assertEqual((root / "autoclicker" / "__init__.py").read_text(), "new")
            self.assertFalse((root / "autoclicker" / "gone.py").exists())
            self.assertEqual((root / "README.md").read_text(), "new")
            self.assertEqual((root / "notes.txt").read_text(), "mine")
            self.assertFalse(archive.exists())
            with mock.patch.object(update, "app_root", return_value=root):
                update.cleanup()
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["README.md", "autoclicker", "notes.txt"])

    def test_bad_archives_change_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp, "app")
            (root / "autoclicker").mkdir(parents=True)
            (root / "autoclicker" / "__init__.py").write_text("old")
            bad = [
                {"../evil.py": "x"},  # path escape (top-level is "..")
                {"README.md": "no package"},  # not Autoclicker
            ]
            for files in bad:
                archive = _tarball(Path(tmp, "bad.tar.gz"), files)
                with self.assertRaises(update.UpdateError):
                    update.install_archive(archive, root)
                self.assertEqual((root / "autoclicker" / "__init__.py").read_text(), "old")
            two_tops = _tarball(Path(tmp, "two.tar.gz"), {"a/x": "1", "b/y": "2"}, top="")
            with self.assertRaises(update.UpdateError):
                update.install_archive(two_tops, root)
            self.assertFalse(Path(tmp, "evil.py").exists())


class Restart(unittest.TestCase):
    def test_frozen_restart_unpacks_itself_again(self):
        with mock.patch.object(update.sys, "frozen", True, create=True), \
                mock.patch.object(update.sys, "argv", ["Autoclicker.exe", "--hidden"]), \
                mock.patch.object(update.subprocess, "Popen") as popen:
            update.restart()
        cmd = popen.call_args.args[0]
        env = popen.call_args.kwargs["env"]
        self.assertEqual(cmd[1:], ["--updated"])
        self.assertEqual(env.get("PYINSTALLER_RESET_ENVIRONMENT"), "1")


class WhatsNew(unittest.TestCase):
    def test_section(self):
        from autoclicker.ui.updater import whats_new

        body = (
            "## What's new\n- **Thing.** Does stuff.\n  - **Sub.** detail\n- Plain item. More words here.\n- **Fixed:** the `thing` broke. Details.\n\n"
            "Paragraph.\n\n## Updating\n- **Not this.** x"
        )
        self.assertEqual(whats_new(body), "•  Thing\n•  Plain item\n•  Fixed: the thing broke")
        self.assertEqual(whats_new("Plain notes"), "Plain notes")
        many = "## What's new\n" + "".join(f"- **Item {i}.** x\n" for i in range(11))
        self.assertTrue(whats_new(many).endswith("•  Item 7\n…and 3 more"))


if __name__ == "__main__":
    unittest.main()
