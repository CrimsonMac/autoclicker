#!/bin/sh
# Install Autoclicker for the current user (menu entry, icon, `autoclicker` command).
#   ./install.sh            install
#   ./install.sh --uninstall
set -eu

APP_ID=io.github.crimsonmac.Autoclicker
repo="$(cd "$(dirname "$0")" && pwd)"
bin_dir="$HOME/.local/bin"
apps_dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
icon_dir="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"

if [ "${1:-}" = "--uninstall" ]; then
    rm -f "$bin_dir/autoclicker" "$apps_dir/$APP_ID.desktop" "$icon_dir/$APP_ID.svg"
    command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1 || true
    echo "Removed. Settings and macros stay in ~/.config/autoclicker and ~/.local/share/autoclicker."
    if [ -e /etc/udev/rules.d/70-autoclicker.rules ]; then
        echo "To also remove input access: sudo rm /etc/udev/rules.d/70-autoclicker.rules"
    fi
    exit 0
fi

missing=""
python3 -c "import PyQt6.QtWidgets, PyQt6.QtDBus" 2>/dev/null || missing="$missing python-pyqt6"
python3 -c "import evdev" 2>/dev/null || missing="$missing python-evdev"
if [ -n "$missing" ]; then
    echo "Missing packages:$missing"
    echo "Arch: sudo pacman -S$missing"
    exit 1
fi

mkdir -p "$bin_dir" "$apps_dir" "$icon_dir"
chmod +x "$repo/bin/autoclicker"
ln -sf "$repo/bin/autoclicker" "$bin_dir/autoclicker"
install -m644 "$repo/autoclicker/resources/icons/$APP_ID.svg" "$icon_dir/$APP_ID.svg"
sed "s|@EXEC@|$bin_dir/autoclicker|" "$repo/packaging/linux/$APP_ID.desktop" > "$apps_dir/$APP_ID.desktop"
command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1 || true

echo "Installed. Start it from the app menu or run: autoclicker"
