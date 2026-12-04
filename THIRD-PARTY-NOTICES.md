# Third-party notices

The Windows build, Autoclicker.exe, bundles the software below, unmodified. Each remains under its own license, and its source code is available from the project pages listed.

On Linux nothing is bundled: Autoclicker uses the Python, Qt, PyQt6 and python-evdev installed on the system.

| Software | License | Source |
|---|---|---|
| Python, with the parts of its standard library the app uses | [Python Software Foundation License 2.0](https://docs.python.org/3/license.html) | <https://www.python.org/> |
| Qt 6 (Core, Gui, Widgets, Network, Svg) | [GNU LGPL v3](https://www.gnu.org/licenses/lgpl-3.0.html) | <https://download.qt.io/official_releases/qt/> |
| PyQt6 | [GNU GPL v3](https://www.gnu.org/licenses/gpl-3.0.html) | <https://www.riverbankcomputing.com/software/pyqt/> |
| PyInstaller bootloader | [GNU GPL v2 or later, with the bootloader exception](https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt) | <https://github.com/pyinstaller/pyinstaller> |

Qt is used as shared libraries that the exe unpacks at start. To run Autoclicker with a different or modified Qt, build it from source against that Qt, as described in [Building from source](README.md#building-from-source). The exact versions in a release are the ones installed by the GitHub Actions run that built it, shown in its log.

Python, Qt and PyQt6 are trademarks of their respective owners. Autoclicker is not affiliated with or endorsed by them.
