#!/usr/bin/env bash
# Bangun sadasanonim.app, tanda tangani ad-hoc dengan App Sandbox (tanpa jaringan), lalu buat .dmg.
# Pakai di Mac: bash packaging/macos/build_dmg.sh
# Tidak memerlukan Apple Developer ID. Keaslian rilis dijamin lewat checksum SHA-256 + tanda tangan Sigstore (CI).
set -euo pipefail

cd "$(dirname "$0")/../.."
ARCH="$(uname -m)"                      # arm64 (Apple Silicon) atau x86_64 (Intel)
VERSION="$(python -c 'import sadasanonim; print(sadasanonim.__version__)')"
HERE="packaging/macos"

# 1. Ikon .icns dari logo SADASA
if [ ! -f "$HERE/sadasanonim.icns" ]; then
  ICONSET="$(mktemp -d)/sadasanonim.iconset"
  mkdir -p "$ICONSET"
  for s in 16 32 64 128 256 512; do
    sips -z $s $s sadasanonim/gui/assets/sadasa-mark-red.png --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
    sips -z $((s*2)) $((s*2)) sadasanonim/gui/assets/sadasa-mark-red.png --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$ICONSET" -o "$HERE/sadasanonim.icns"
fi

# 2. Bangun .app
SADASANONIM_ARCH="$ARCH" pyinstaller --noconfirm --clean --distpath dist --workpath build "$HERE/sadasanonim.spec"
APP="dist/sadasanonim.app"

# 3. Tanda tangan ad-hoc: isi bundel dulu, lalu aplikasi utama dengan entitlements sandbox
codesign --force --deep --sign - "$APP"
codesign --force --sign - --entitlements "$HERE/entitlements.plist" "$APP/Contents/MacOS/sadasanonim"
codesign --force --sign - --entitlements "$HERE/entitlements.plist" "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"
echo "Entitlements:"
codesign -d --entitlements :- "$APP" 2>/dev/null | grep -E "app-sandbox|network" || true
if codesign -d --entitlements :- "$APP" 2>/dev/null | grep -q "network\.client"; then
  echo "GAGAL: entitlement jaringan ditemukan" >&2
  exit 1
fi

# 4. .dmg
DMG="dist/sadasanonim-${VERSION}-macos-${ARCH}.dmg"
STAGE="$(mktemp -d)"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
hdiutil create -volname "sadasanonim ${VERSION}" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
shasum -a 256 "$DMG" | tee "$DMG.sha256"
echo "Selesai: $DMG"
