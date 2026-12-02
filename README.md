# Autoclicker

A lightweight auto clicker and macro recorder for KDE Plasma on Wayland.

- **Clicker**: interval in hours / minutes / seconds / ms, random offset, left / right / middle button, single or double click, or a key press instead of a click. Clicks wherever the cursor is, or at a fixed point picked on screen (with optional random spread). Stops after a run time or a number of clicks, or runs until you stop it.
- **Macros**: record the mouse (movement path, clicks, drags, scrolling) and keyboard together, then replay them. Edit the step list: change waits, reorder, delete, or add clicks, moves, scrolls, key presses and waits by hand. Repeat a set number of times or forever, cap the run time, change speed, randomise waits, pause between runs.
- **Hotkeys** that work everywhere, including in games: F6 clicker, F7 record, F8 play (changeable in Settings or System Settings → Shortcuts).
- **Unattended**: keeps the PC awake and the screen unlocked while running, and lives in the tray. Nothing runs or polls while idle.

## How it works

| What | How |
|---|---|
| Clicking, typing, scrolling | Virtual mouse and keyboard on `/dev/uinput`. The mouse uses absolute coordinates, so positions are exact across all monitors and scale factors. |
| Recording | Reads keyboards and mice from `/dev/input/event*`; the cursor position comes from a small KWin script that is only loaded while recording. |
| Hotkeys | KDE's global shortcut service (kglobalaccel). |
| Location picker | A full-screen overlay on every monitor; click the spot you want. |

## Requirements

- KDE Plasma 6 (Wayland or X11)
- Python 3.11+, PyQt6, python-evdev

Arch / CachyOS: `sudo pacman -S python-pyqt6 python-evdev`

## Install

```sh
git clone https://github.com/CrimsonMac/autoclicker.git
cd autoclicker
./install.sh
```

This adds `autoclicker` to `~/.local/bin` and an entry to the app menu. `./install.sh --uninstall` removes them.

### Access (one time)

Creating the virtual mouse and keyboard needs write access to `/dev/uinput`; recording macros needs read access to `/dev/input/event*`. Many systems already allow the first (Steam and KDE Connect set it up). If something is missing, open **Settings → Access → Allow…**: it asks for your password once and installs `/etc/udev/rules.d/70-autoclicker.rules`, which grants these to the logged-in user (the same way game controllers are handled).

Note that read access to input devices means any program you run can read your keyboard. Remove the rule with `sudo rm /etc/udev/rules.d/70-autoclicker.rules` if you no longer need recording.

## Files

- Settings: `~/.config/autoclicker/config.json`
- Macros: `~/.local/share/autoclicker/macros/*.json` (plain JSON, one file per macro)

## Tips

- Start with the hotkey when clicking at the cursor position; the on-screen button has a short countdown so you can move the cursor first.
- If a game misses clicks, raise **Click hold time** in Settings.
- For recordings, stop with the hotkey. Stopping with the window's button works too; the clicks used to get back to the window are dropped.
