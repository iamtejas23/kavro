# Kavro

Your Android phone on your Linux desktop, over your own Wi-Fi: clipboard, messages, notifications, files, photos,
media controls and a trackpad.

- `linux/` GTK 4 panel for Ubuntu 24.04. `linux/packaging/build-deb.sh` builds the package.
- `android/` Kotlin app, Android 10 and newer. Built by GitHub Actions; sign with `android/sign.sh`.
- `brand/sprites.py` draws the cat and every icon.
- `docs/PROTOCOL.md` describes pairing and the wire format.

Tests: `python3 -m unittest discover -s linux/tests`. `tests/e2e.py` drives the phone app on an emulator and runs in CI.
