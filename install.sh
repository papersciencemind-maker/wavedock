#!/bin/sh
# Installs WaveDock for the current user (no sudo needed).
#   ./install.sh                 install + start at login + start now
#   ./install.sh --replace-plank also stop Plank and remove it from login startup
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
SHARE="$HOME/.local/share/wavedock"
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"
AUTO="$HOME/.config/autostart"

# --- dependencies (all preinstalled on Linux Mint Cinnamon)
if ! python3 -c "import gi, cairo; gi.require_version('Gtk','3.0'); gi.require_version('Wnck','3.0'); from gi.repository import Gtk, Wnck" 2>/dev/null; then
    echo "Missing dependencies. Install them with:"
    echo "  sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-wnck-3.0"
    exit 1
fi
if [ "$XDG_SESSION_TYPE" = "wayland" ]; then
    echo "Warning: WaveDock needs an X11 session (Cinnamon on Xorg)."
fi

mkdir -p "$SHARE" "$BIN" "$APPS" "$ICONS" "$AUTO"
install -m 755 "$HERE/wavedock.py" "$SHARE/wavedock.py"
install -m 644 "$HERE/supervisor.py" "$SHARE/supervisor.py"
install -m 644 "$HERE/wavedock_i18n.py" "$HERE/colorpick.py" "$HERE/liquid.py" "$HERE/wallpaper.py" "$HERE/strings.txt" "$SHARE/"
install -m 644 "$HERE/data/wavedock.svg" "$ICONS/wavedock.svg"
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" 2>/dev/null || true

cat > "$BIN/wavedock" <<EOF
#!/bin/sh
exec python3 "$SHARE/wavedock.py" "\$@"
EOF
chmod 755 "$BIN/wavedock"

sed "s|^Exec=wavedock|Exec=$BIN/wavedock|" "$HERE/data/wavedock.desktop" > "$APPS/wavedock.desktop"

cat > "$AUTO/wavedock.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=WaveDock
Comment=Workspace-aware dock
Exec=$BIN/wavedock
Icon=wavedock
X-GNOME-Autostart-enabled=true
X-GNOME-Autostart-Delay=3
EOF

if [ "$1" = "--replace-plank" ]; then
    pkill -x plank 2>/dev/null || true
    for f in "$AUTO"/plank*.desktop; do
        [ -e "$f" ] && mv "$f" "$f.disabled-by-wavedock"
    done
    echo "Plank stopped (start it again any time with: plank &)"
fi

# stop a running copy (and its crash-restart watcher) before starting the new one
"$BIN/wavedock" --quit 2>/dev/null || true
for _ in 1 2 3 4 5 6 7 8 9 10; do
    pgrep -f "$SHARE/wavedock.py" >/dev/null || break
    sleep 0.3
done
pkill -f "$SHARE/wavedock.py" 2>/dev/null || true
sleep 0.3
setsid -f "$BIN/wavedock" >/dev/null 2>&1 </dev/null
echo "WaveDock installed and running. Touch the bottom screen edge to reveal it."
echo "Settings: right-click the dock -> Dock Settings..., or 'WaveDock Settings' in the menu."
