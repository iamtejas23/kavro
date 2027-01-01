#!/bin/bash
# Builds dist/kavro_<version>_all.deb. Needs only dpkg-deb and python3-pil.
set -euo pipefail
cd "$(dirname "$0")/../.."
VERSION=${KAVRO_VERSION:-$(sed -n 's/__version__ = "\(.*\)"/\1/p' linux/kavro/__init__.py)}
ROOT=$(mktemp -d)
trap 'rm -rf "$ROOT"' EXIT
chmod 755 "$ROOT"
install -d "$ROOT"/{DEBIAN,usr/bin,usr/lib/kavro/kavro/assets,usr/share/applications,usr/share/doc/kavro}
install -m644 linux/kavro/*.py linux/kavro/style.css "$ROOT/usr/lib/kavro/kavro/"
echo "__version__ = \"$VERSION\"" > "$ROOT/usr/lib/kavro/kavro/__init__.py"
install -m644 linux/kavro/assets/* "$ROOT/usr/lib/kavro/kavro/assets/"
install -m644 brand/Figtree-OFL.txt "$ROOT/usr/share/doc/kavro/"
cat > "$ROOT/usr/bin/kavro" <<'EOF'
#!/usr/bin/python3 -I
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, "/usr/lib/kavro")
from kavro.app import main
sys.exit(main())
EOF
chmod 755 "$ROOT/usr/bin/kavro"
for s in 48 64 128 256 512; do
  d="$ROOT/usr/share/icons/hicolor/${s}x${s}/apps"; install -d "$d"
  python3 -c "from PIL import Image; import sys; Image.open('linux/kavro/assets/kavro.png').resize(($s,$s), Image.LANCZOS).save(sys.argv[1])" "$d/app.kavro.Kavro.png"
done
cat > "$ROOT/usr/share/applications/app.kavro.Kavro.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Kavro
Comment=Your phone's clipboard, messages, files and photos on your desktop
Exec=kavro
Icon=app.kavro.Kavro
Categories=Utility;Network;
Keywords=phone;android;clipboard;sms;notifications;
StartupNotify=false
Actions=pair;

[Desktop Action pair]
Name=Pair a phone
Exec=kavro pair
EOF
cat > "$ROOT/usr/share/applications/app.kavro.Send.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Send to phone
Exec=kavro send %F
Icon=app.kavro.Kavro
NoDisplay=true
StartupNotify=false
MimeType=image/jpeg;image/png;image/webp;image/gif;application/pdf;text/plain;application/zip;video/mp4;audio/mpeg;application/vnd.android.package-archive;
EOF
cat > "$ROOT/usr/share/doc/kavro/copyright" <<'EOF'
QR code generator: Copyright (c) Project Nayuki, MIT License.
Figtree typeface: Copyright 2022 The Figtree Project Authors, SIL Open Font License 1.1 (Figtree-OFL.txt).
EOF
cat > "$ROOT/DEBIAN/control" <<EOF
Package: kavro
Version: $VERSION
Architecture: all
Maintainer: Kavro <kavro@localhost>
Section: utils
Priority: optional
Installed-Size: $(du -sk "$ROOT/usr" | cut -f1)
Depends: python3 (>= 3.10), python3-gi (>= 3.48), python3-gi-cairo, python3-cryptography, gir1.2-gtk-4.0 (>= 4.14), gir1.2-adw-1 (>= 1.2), libx11-6, libxtst6, libxext6, adwaita-icon-theme, librsvg2-common, libfontconfig1, iproute2
Recommends: avahi-daemon, sound-theme-freedesktop, pulseaudio-utils, xdg-user-dirs
Description: Your phone on your Linux desktop
 Shares the clipboard, text messages, notifications, files, photos and media
 controls between an Android phone and this computer over the local network.
 Everything is encrypted and nothing leaves your network.
EOF
mkdir -p dist
dpkg-deb --build --root-owner-group "$ROOT" "dist/kavro_${VERSION}_all.deb"
