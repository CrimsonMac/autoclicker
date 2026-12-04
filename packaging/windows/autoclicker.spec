# PyInstaller spec for the Windows build. Run from the repository root:
#     pyinstaller packaging/windows/autoclicker.spec
from pathlib import Path

root = Path(SPECPATH).parent.parent  # noqa: F821 (provided by PyInstaller)

a = Analysis(  # noqa: F821
    [str(root / "packaging" / "windows" / "launch.py")],
    pathex=[str(root)],
    datas=[(str(root / "autoclicker" / "resources"), "autoclicker/resources")],
    hiddenimports=["PyQt6.QtSvg"],
    excludes=["evdev", "PyQt6.QtDBus", "tkinter", "unittest", "pydoc"],
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="Autoclicker",
    icon=str(root / "packaging" / "windows" / "autoclicker.ico"),
    console=False,
    upx=False,
)
