#!/usr/bin/env bash
set -euo pipefail
VERSION="${1:?usage: build_deb.sh X.Y.Z}"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "noto'g'ri versiya: $VERSION" >&2; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$ROOT/build/win-shortcuts_${VERSION}_all"
rm -rf "$ROOT/build"
mkdir -p "$STAGE/DEBIAN" "$STAGE/usr/lib/win-shortcuts" "$STAGE/usr/bin" \
         "$STAGE/usr/share/applications" "$STAGE/etc/xdg/autostart"

cp -r "$ROOT/src/win_shortcuts" "$STAGE/usr/lib/win-shortcuts/"
find "$STAGE" -name __pycache__ -type d -prune -exec rm -rf {} +
echo "__version__ = \"$VERSION\"" > "$STAGE/usr/lib/win-shortcuts/win_shortcuts/_version.py"

cat > "$STAGE/usr/bin/win-shortcuts" <<'LAUNCH'
#!/bin/sh
PYTHONPATH=/usr/lib/win-shortcuts exec python3 -m win_shortcuts "$@"
LAUNCH
chmod 755 "$STAGE/usr/bin/win-shortcuts"
install -m 644 "$ROOT/packaging/win-shortcuts.desktop" "$STAGE/usr/share/applications/"
install -m 644 "$ROOT/packaging/win-shortcuts-autostart.desktop" "$STAGE/etc/xdg/autostart/win-shortcuts.desktop"
install -m 644 "$ROOT/packaging/win-shortcuts-xcape.desktop" "$STAGE/etc/xdg/autostart/"

cat > "$STAGE/DEBIAN/control" <<CTRL
Package: win-shortcuts
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3, python3-gi, gir1.2-gtk-3.0, libglib2.0-bin, dpkg, apt, pkexec | policykit-1
Recommends: xcape, xdotool, x11-utils, wmctrl, libnotify-bin, copyq, gnome-system-monitor
Maintainer: TheUzbekDev <357479366+TheUzbekDev@users.noreply.github.com>
Homepage: https://github.com/TheUzbekDev/win-shortcuts
Description: Windows keyboard shortcuts for Linux Mint (Xfce and Cinnamon)
 Applies Windows-style shortcuts (Win+E, Win+D, Win+L, Win+Shift+S, ...),
 keeps a backup of the original settings and checks GitHub Releases for updates.
CTRL

dpkg-deb --build --root-owner-group "$STAGE" "$ROOT/build/win-shortcuts_${VERSION}_all.deb"
echo "built: build/win-shortcuts_${VERSION}_all.deb"
