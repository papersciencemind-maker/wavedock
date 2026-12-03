#!/bin/sh
# Removes a ./install.sh installation of WaveDock.
# Keeps your settings in ~/.config/wavedock unless --purge is given.
# (If you installed the .deb, use: sudo apt remove wavedock)
"$HOME/.local/bin/wavedock" --quit 2>/dev/null || true
rm -f "$HOME/.local/bin/wavedock" "$HOME/.local/share/applications/wavedock.desktop" \
      "$HOME/.config/autostart/wavedock.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/wavedock.svg"
rm -rf "$HOME/.local/share/wavedock"
for f in "$HOME"/.config/autostart/plank*.desktop.disabled-by-wavedock; do
    [ -e "$f" ] && mv "$f" "${f%.disabled-by-wavedock}"
done
[ "$1" = "--purge" ] && rm -rf "$HOME/.config/wavedock"
echo "WaveDock removed."
