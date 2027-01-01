#!/bin/bash
# Signs a CI-built APK with the local release key: android/sign.sh app-release-unsigned.apk dist/kavro_0.1.0.apk
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SDK=${ANDROID_HOME:-/usr/lib/android-sdk}
BT=$(ls -d "$SDK"/build-tools/[0-9]* | sort -V | tail -1)
export KAVRO_PASS=$(sed -n 's/^password=//p' "$HERE/signing/keystore.properties")
"$BT/zipalign" -f -p 4 "$1" "$2"
"$BT/apksigner" sign --ks "$HERE/signing/kavro.jks" --ks-key-alias kavro --ks-pass env:KAVRO_PASS "$2"
rm -f "$2.idsig"
"$BT/apksigner" verify --print-certs "$2" | head -2
