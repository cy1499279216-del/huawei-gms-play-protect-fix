#!/usr/bin/env bash
set -euo pipefail

SERIAL=""
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROFILE_PATH="${SCRIPT_DIR}/../profiles/pixel6-android12-ids.xml"

while [[ $# -gt 0 ]]; do
  case "$1" in
    -s|--serial)
      SERIAL="$2"
      shift 2
      ;;
    -p|--profile)
      PROFILE_PATH="$2"
      shift 2
      ;;
    *)
      echo "Usage: $0 [-s <adb-serial>] [-p <ids.xml>]" >&2
      exit 1
      ;;
  esac
done

if [[ ! -f "$PROFILE_PATH" ]]; then
  echo "ERROR: Profile not found: $PROFILE_PATH" >&2
  exit 1
fi

ADB=(adb)
if [[ -n "$SERIAL" ]]; then
  ADB+=(-s "$SERIAL")
fi

PKG="io.github.imkamaran.hidemydevice"
XML_B64="$(base64 < "$PROFILE_PATH" | tr -d '\r\n')"

echo "[*] Pushing profile to ${PKG}..."
"${ADB[@]}" shell su <<EOF
set -e
DIR="/data/user/0/${PKG}"
if [ ! -d "\$DIR" ]; then
  echo "ERROR: ${PKG} is not installed. Please install HideMyDevice APK first." >&2
  exit 1
fi
UID=\$(stat -c %u "\$DIR")
GID=\$(stat -c %g "\$DIR")
CTX=\$(ls -Zd "\$DIR" | awk '{print \$1}')
mkdir -p "\$DIR/shared_prefs"
echo "${XML_B64}" | base64 -d > "\$DIR/shared_prefs/ids.xml"
chown -R "\$UID:\$GID" "\$DIR/shared_prefs"
chmod 771 "\$DIR/shared_prefs"
chmod 660 "\$DIR/shared_prefs/ids.xml"
chcon -R "\$CTX" "\$DIR/shared_prefs"
ls -laZ "\$DIR/shared_prefs/ids.xml"
EOF

echo ""
echo "[OK] Profile written to /data/user/0/${PKG}/shared_prefs/ids.xml"
echo "Next steps:"
echo "  1. Open LSPosed -> Modules -> Hide My Device -> Enable it."
echo "  2. Show system apps in scope and select ONLY:"
echo "       - Google Play Services (com.google.android.gms)"
echo "       - Google Play Store (com.android.vending)"
echo "  3. Open Hide My Device once for 2 seconds (auto-migrates ids.xml to LSPosed remote prefs)."
echo "  4. Run: python3 scripts/verify_cache.py --refresh"
