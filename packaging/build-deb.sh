#!/bin/sh
# Builds dist/wavedock_<version>_all.deb  (needs only dpkg-deb, present on every Mint system)
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n "s/^__version__ = '\(.*\)'/\1/p" "$ROOT/wavedock.py")"
[ -n "$VERSION" ] || { echo "could not read __version__"; exit 1; }
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
PKG="$BUILD/wavedock_${VERSION}_all"

install -Dm755 "$ROOT/wavedock.py"            "$PKG/usr/share/wavedock/wavedock.py"
install -Dm644 "$ROOT/supervisor.py"          "$PKG/usr/share/wavedock/supervisor.py"
install -Dm644 "$ROOT/wavedock_i18n.py"       "$PKG/usr/share/wavedock/wavedock_i18n.py"
install -Dm644 "$ROOT/colorpick.py"           "$PKG/usr/share/wavedock/colorpick.py"
install -Dm644 "$ROOT/liquid.py"              "$PKG/usr/share/wavedock/liquid.py"
install -Dm644 "$ROOT/wallpaper.py"           "$PKG/usr/share/wavedock/wallpaper.py"
install -Dm644 "$ROOT/strings.txt"            "$PKG/usr/share/wavedock/strings.txt"
install -Dm644 "$ROOT/data/wavedock.desktop"  "$PKG/usr/share/applications/wavedock.desktop"
install -Dm644 "$ROOT/data/wavedock.svg"      "$PKG/usr/share/icons/hicolor/scalable/apps/wavedock.svg"
install -Dm644 "$ROOT/LICENSE"                "$PKG/usr/share/doc/wavedock/copyright"
install -Dm644 "$ROOT/README.md"              "$PKG/usr/share/doc/wavedock/README.md"
mkdir -p "$PKG/usr/bin"
cat > "$PKG/usr/bin/wavedock" <<'EOF'
#!/bin/sh
exec python3 /usr/share/wavedock/wavedock.py "$@"
EOF
chmod 755 "$PKG/usr/bin/wavedock"

mkdir -p "$PKG/DEBIAN"
SIZE="$(du -sk "$PKG/usr" | cut -f1)"
cat > "$PKG/DEBIAN/control" <<EOF
Package: wavedock
Version: $VERSION
Section: x11
Priority: optional
Architecture: all
Depends: python3, python3-gi, python3-gi-cairo, python3-cairo, gir1.2-gtk-3.0, gir1.2-wnck-3.0
Recommends: gir1.2-keybinder-3.0
Installed-Size: $SIZE
Maintainer: Jim
Homepage: https://github.com/papersciencemind-maker/wavedock
Description: Fluid, workspace-aware dock for Linux Mint Cinnamon
 WaveDock is a macOS-style dock for Cinnamon on X11: parabolic wave
 magnification, clear / frosted / solid looks, strict
 per-workspace isolation (clicking an app on an empty workspace opens a
 new window there), an always-hide overlay revealed only at the bottom
 screen edge, and a live settings window.
EOF
if [ -n "$WAVEDOCK_REPO" ]; then
    sed -i "s|github.com/papersciencemind-maker/wavedock|github.com/$WAVEDOCK_REPO|" "$PKG/DEBIAN/control"
fi
cat > "$PKG/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
exit 0
EOF
chmod 755 "$PKG/DEBIAN/postinst"

mkdir -p "$ROOT/dist"
dpkg-deb --root-owner-group --build "$PKG" "$ROOT/dist/wavedock_${VERSION}_all.deb" >/dev/null
echo "$ROOT/dist/wavedock_${VERSION}_all.deb"
