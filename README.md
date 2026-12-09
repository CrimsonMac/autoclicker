# Autoclicker

An auto clicker and mouse and keyboard macro recorder for Windows and for KDE Plasma on Linux. It clicks or presses a key on a timer, at the cursor or at a point you pick, and records and replays whole sequences of mouse movement, clicks, drags, scrolling and typing.

It is made to run unattended: global hotkeys start and stop everything, it keeps the PC awake while it works, and it sits in the tray doing nothing while idle.

- [Features](#features)
- [Requirements](#requirements)
- [Getting it](#getting-it)
- [Using it](#using-it)
- [Building from source](#building-from-source)
- [How it works](#how-it-works)
- [Compatibility and testing](#compatibility-and-testing)
- [Troubleshooting](#troubleshooting)
- [License](#license)

## Features

- **Clicker.** The interval is set in hours, minutes, seconds and milliseconds, with an optional random offset. Pick the left, right or middle button, a single or double click, or a key press instead of a click.
- **Where to click.** At the cursor, or at a fixed point picked on screen with a crosshair on every monitor, with an optional random spread around it.
- **When to stop.** After a run time or a number of clicks, or never. An empty box means no limit.
- **Macros.** Records the mouse (the movement path, clicks, drags and scrolling) and the keyboard together, then replays them exactly. Recording the path and the keyboard can each be turned off.
- **Macros that run macros.** A macro can run other macros as steps, each with its own repeat count, speed and wait before it, for example a shop macro, then a rebirth macro at 1.3× speed, repeated until stopped. Renaming a macro keeps the macros that run it working.
- **Macro editor.** Change waits, reorder or delete steps, and add clicks, moves, scrolls, key presses and waits by hand. Playback can repeat a set number of times or forever, stop after a run time, run faster or slower, randomise waits and pause between runs.
- **Profiles.** Save clicker setups as named profiles and switch between them. Every clicker profile and every macro has its own run settings: start delays that add to the global ones or replace them, click hold time, whether the window hides during a run, and what happens when it ends.
- **Global hotkeys.** F6 starts and stops the clicker, F7 records, F8 plays the macro. They work in other programs and in games, and can be changed in Settings.
- **Profile hotkeys.** Any clicker profile or macro can have its own key, for example Ctrl+F6 for a "Potions" clicker profile and F4 for a "Rebirth" one.
- **Unattended.** Keeps the PC awake while running, waits a few seconds before starting from the window (adjustable, also for hotkeys), hides the window during a run and lives in the tray.
- **Updates itself.** At start it checks GitHub for a new release and asks before updating. The download is checked against the release's SHA-256 before anything is replaced. Can be turned off in Settings.
- **Light.** Nothing runs or polls while idle. Macros are plain JSON files, one per macro.

## Requirements

**Windows:** 64-bit Windows 10 (1809 or later) or Windows 11. Nothing else; the exe includes Python and Qt.

**Linux:** KDE Plasma 6, with:
- Python 3.10 or later, PyQt6 and python-evdev (Arch: `sudo pacman -S python-pyqt6 python-evdev`, Debian/Ubuntu: `sudo apt install python3-pyqt6 python3-evdev`);
- access to `/dev/uinput` and `/dev/input/event*`, which the app sets up once (see [Access on Linux](#access-on-linux)).

## Getting it

### Windows

Download **Autoclicker.exe** from the [Releases](https://github.com/CrimsonMac/autoclicker/releases) page, or [build it yourself](#building-from-source), and run it. It is a single portable file; settings and macros are kept in `%APPDATA%\Autoclicker`.

Autoclicker.exe is not code-signed, so Windows SmartScreen may warn about it the first time: choose **More info**, then **Run anyway**. Each release lists the SHA-256 of the exe, so you can check your download with `Get-FileHash Autoclicker.exe`.

### Linux

Download **autoclicker-<version>-linux.tar.gz** from the [Releases](https://github.com/CrimsonMac/autoclicker/releases) page, unpack it and run `./install.sh` in it. Or clone the repository:

```sh
git clone https://github.com/CrimsonMac/autoclicker.git
cd autoclicker
./install.sh
```

This adds the `autoclicker` command to `~/.local/bin` and an entry to the app menu. `./install.sh --uninstall` removes them. You can also run it from the checkout without installing: `bin/autoclicker`.

#### Access on Linux

Clicking and typing go through a virtual mouse and keyboard, which needs write access to `/dev/uinput`. Recording macros reads your keyboards and mice, which needs read access to `/dev/input/event*`. Many systems already allow the first, because Steam and KDE Connect set it up.

If something is missing, Autoclicker says so. **Settings → Access → Allow…** asks for your password once and installs `/etc/udev/rules.d/70-autoclicker.rules`, which gives these to the user logged in at the screen, the way game controllers are handled.

Read access to input devices means any program you run can read your keyboard. If you no longer need recording, remove the rule with `sudo rm /etc/udev/rules.d/70-autoclicker.rules`.

## Using it

**Clicker.** Set the interval and what to click, then press **Start** or F6. Starting from the window waits a few seconds first (**Settings → Start delay (button)**), so you can move the cursor where it needs to be. F6 starts immediately unless you set **Start delay (hotkey)** too. To click at a fixed point, choose **Pick on screen** and click the spot.

**Clicker profiles.** Everything on the Clicker page belongs to the profile chosen at the top. **+ New** starts a fresh one; **⋯** renames, duplicates or deletes it. F6 runs the profile that is selected.

**Profile hotkeys.** **Settings → Profile hotkeys → Set up…** lists every clicker profile and macro. Click the box next to one and press a key or key combination (Ctrl+F6, F4, …). That key then starts that profile from anywhere, using the profile's hotkey start delay, and pressing it again stops it. Two hotkeys can't share a key. Deleting a profile removes its hotkey.

**Run settings.** Each clicker profile and each macro has a **Run settings** card. The start delays in **Settings → Global delays** apply to everything; a profile either adds its own on top (**Add to global**) or uses only its own (**Replace global**). With a global delay of 3 s, a profile adding 2 s waits 5 s, and a profile replacing it with 0 s starts right away. The card shows the total wait. Delays can't be negative. The card also sets the click hold time (empty uses the one in Settings; recorded presses keep the time they were held), whether the window hides during a run, whether it comes back afterwards, and whether a notification shows when a run ends while the window is hidden.

**Recording a macro.** Press F7 (or **Record** on the Macros page), do what you want recorded, and press F7 again to stop. Stopping with the window's button works too; the clicks you used to get back to the window are left out. Each recording is saved straight away.

**Playing a macro.** Choose the macro and press **Play** or F8. Set the repeat count, run time, speed and pause between runs under **Playback**. A macro can be edited step by step on the same page. While it plays, the step being played is highlighted.

**Combining macros.** Make a new macro and use **Add step → Run another macro…** for each part, in order. Each step has its own number of times, speed and wait before it; double-click the step to change them. The speed of the macro you play applies on top, so a part at 1.3× in a macro playing at 2× runs at 2.6×. Steps of your own (clicks, waits, keys) can go between the parts. A macro can't run itself, directly or through another macro.

**Running overnight.** Start with the hotkey and leave the PC. Autoclicker keeps it awake for as long as it runs. Turning the monitors off doesn't stop it. Press the hotkey again to stop, or let the run time end it.

**Updates.** A few seconds after start, Autoclicker asks GitHub for the latest release (one request to `api.github.com`; nothing about you or your PC is sent). If there is a newer version it lists what's new in a few lines and asks whether to update: **Update now**, **Skip this version** or **Later**. **Release notes** opens the full notes on GitHub and leaves the question open. If a run or a recording is going on, it waits until it ends. Updating downloads the new version, checks its SHA-256 against the one GitHub publishes for the release, replaces the old files and restarts. Settings and macros are kept. **Settings → Updates** turns the check off and has **Check now**.

The Windows exe and a Linux folder unpacked from a release archive update themselves. A git clone or a copy installed some other way only shows where to get the new version.

Files:

```
Windows                                  Linux
%APPDATA%\Autoclicker\config.json        ~/.config/autoclicker/config.json
%APPDATA%\Autoclicker\macros\*.json      ~/.local/share/autoclicker/macros/*.json
```

## Building from source

You need Python 3.10 or later and PyQt6. On Linux, also python-evdev.

```sh
git clone https://github.com/CrimsonMac/autoclicker.git
cd autoclicker
python -m autoclicker                      # run from the checkout
python -m unittest discover -s tests -t .  # tests
python -m autoclicker --self-test          # starts everything without showing the window, exits 0 when it all works
```

The Windows exe is built with PyInstaller, on Windows:

```powershell
pip install PyQt6 pyinstaller
pyinstaller --noconfirm packaging\windows\autoclicker.spec    # output: dist\Autoclicker.exe
```

GitHub Actions runs the tests on Linux and Windows for every push, builds the exe, runs its self-test, and attaches it with a Linux archive to a draft release when a `v*` tag is pushed. The version comes from `autoclicker/__init__.py`.

Repository layout:

```
autoclicker/
  app.py            the controller: window, tray, runs, recording
  core/             engine (timing and playback), macros, key codes, settings
  platform/
    linux/          uinput, evdev, kglobalaccel, KWin cursor script, udev rule
    windows/        SendInput, low-level hooks, RegisterHotKey
  ui/               the window, pages, location picker, theme
  resources/icons/
tests/              unit tests
packaging/
  linux/            desktop entry
  windows/          PyInstaller spec, launcher, icon
bin/autoclicker     runs the app from the checkout
install.sh          per-user install on Linux
```

## How it works

| | Windows | Linux |
|---|---|---|
| Clicking, typing, scrolling | `SendInput`, with absolute coordinates over the whole desktop | A virtual mouse and keyboard on `/dev/uinput`, with absolute coordinates over the whole desktop |
| Recording | Low-level mouse and keyboard hooks | Reads keyboards and mice from `/dev/input/event*`. The cursor position comes from a small KWin script that is only loaded while recording |
| Hotkeys | `RegisterHotKey` | KDE's global shortcut service, so they also show up in System Settings → Shortcuts |
| Keeping awake | `SetThreadExecutionState` | The freedesktop ScreenSaver and PowerManagement inhibit interfaces |

Positions are exact on every monitor and at any scale factor. They are physical pixels on Windows and logical pixels on Linux, so a macro recorded on one system may need its positions adjusted on the other. Keys are stored the same way on both.

## Compatibility and testing

Autoclicker has been run on:
- **KDE Plasma 6.8 on Wayland** (CachyOS, Python 3.14, PyQt6 6.12), with two monitors of different refresh rates at 125% scaling: the clicker at the cursor and at picked points, the location picker on both monitors, recording and replaying macros with movement, clicks, scrolling and keys, the hotkeys, the start delay, and an overnight unattended run with the monitors switched off.

The Windows version is built and checked by GitHub Actions on Windows Server: the unit tests, and a self-test of the source and of the finished exe. The self-test creates the injector, registers and releases the hotkeys, installs and removes the recording hooks, and opens every page. It does not send any input. **The Windows version has not been used by a person yet.** Clicking, recording and replay on a real Windows desktop are untested; reports are welcome.

Not tested:
- Plasma on X11, and other Linux desktops. Clicking and recording should work anywhere, but hotkeys and the cursor position during recording depend on KDE;
- Windows on high-DPI setups with mixed scale factors.

## Troubleshooting

- **Clicks don't register in a game.** Raise **Settings → Click hold time**. Some games read input only while their window has focus.
- **Nothing happens in a program running as administrator (Windows).** Windows blocks input from normal programs into elevated ones. Run Autoclicker as administrator as well.
- **A game with anti-cheat ignores it.** Some anti-cheat systems block or flag generated input. Check the game's rules before using any auto clicker.
- **A hotkey doesn't work.** Another program may already use the key. Settings marks hotkeys that couldn't be registered; pick a different key.
- **Linux: "Can't create virtual input devices".** Use **Settings → Access → Allow…**, see [Access on Linux](#access-on-linux).
- **Linux: replayed clicks land wherever the cursor is.** The KWin script couldn't report the cursor position while recording, so only the clicks were recorded. Autoclicker warns when this happens. Check that KWin scripting is available, then record again.
- **An update failed.** Autoclicker is left as it was; the message says why, and **Open download page** gets the new version by hand. On Windows, the folder holding Autoclicker.exe has to be writable (not `Program Files`).
- **SmartScreen blocks Autoclicker.exe.** It isn't code-signed; choose **More info**, then **Run anyway**, after checking its SHA-256 against the release page.

## License

Copyright (C) 2026 CrimsonMac. Autoclicker is free software, licensed under the [GNU General Public License v3.0](LICENSE).

In short: you may use, study, change and share Autoclicker, including commercially. Any version you distribute, changed or not, must also be under GPL-3.0, with its source code available. Autoclicker comes with no warranty.

The Windows exe includes Python, Qt and PyQt6, each under its own license. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
