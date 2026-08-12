#!/usr/bin/env bash
set -euo pipefail

APP_NAME="DriveRescueAssistant"
SIGNING_IDENTITY="${SIGNING_IDENTITY:-Developer ID Application: ayodele Coker (C8QY39ZJ4G)}"
NOTARY_PROFILE="${NOTARY_PROFILE:-}"
NOTARY_KEYCHAIN="${NOTARY_KEYCHAIN:-}"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DERIVED_DATA="$ROOT_DIR/build/XcodeRelease"
BUILT_APP="$DERIVED_DATA/Build/Products/Release/$APP_NAME.app"
DIST_DIR="$ROOT_DIR/dist/macos"
STAGED_APP="$DIST_DIR/$APP_NAME.app"
ZIP_PATH="$DIST_DIR/$APP_NAME-macOS.zip"
ENGINE_BUNDLE="$ROOT_DIR/build/macos-engine/dist/DriveRescueEngine"

rm -rf "$DERIVED_DATA" "$DIST_DIR"
mkdir -p "$DIST_DIR"

"$ROOT_DIR/script/build_macos_engine.sh"

xcodebuild \
  -quiet \
  -project "$ROOT_DIR/DriveRescueAssistant.xcodeproj" \
  -scheme "$APP_NAME" \
  -configuration Release \
  -destination "generic/platform=macOS" \
  -derivedDataPath "$DERIVED_DATA" \
  ARCHS="arm64 x86_64" \
  ONLY_ACTIVE_ARCH=NO \
  CODE_SIGNING_ALLOWED=NO \
  build

ditto "$BUILT_APP" "$STAGED_APP"
mkdir -p "$STAGED_APP/Contents/Resources"
ditto "$ENGINE_BUNDLE" "$STAGED_APP/Contents/Resources/DriveRescueEngine"

# Finder and downloaded-source metadata can invalidate a signature after the
# bundle is archived. Remove it before applying the final Developer ID seal.
/usr/bin/xattr -cr "$STAGED_APP"

# PyInstaller's on-disk bundle includes the Python framework and any dynamic
# libraries it maps at launch. Sign every nested Mach-O before sealing the app.
while IFS= read -r -d '' embedded_file; do
  if /usr/bin/file -b "$embedded_file" | /usr/bin/grep -q 'Mach-O'; then
    /usr/bin/codesign \
      --force \
      --sign "$SIGNING_IDENTITY" \
      --options runtime \
      --timestamp \
      "$embedded_file"
  fi
done < <(/usr/bin/find "$STAGED_APP/Contents/Resources/DriveRescueEngine" -type f -print0)

/usr/bin/codesign \
  --force \
  --sign "$SIGNING_IDENTITY" \
  --options runtime \
  --timestamp \
  "$STAGED_APP"

/usr/bin/codesign --verify --deep --strict --verbose=2 "$STAGED_APP"

/usr/bin/ditto \
  -c \
  -k \
  --sequesterRsrc \
  --keepParent \
  "$STAGED_APP" \
  "$ZIP_PATH"

if [[ -n "$NOTARY_PROFILE" ]]; then
  notary_args=(
    --keychain-profile "$NOTARY_PROFILE"
    --wait
  )
  if [[ -n "$NOTARY_KEYCHAIN" ]]; then
    notary_args+=(--keychain "$NOTARY_KEYCHAIN")
  fi
  xcrun notarytool submit "$ZIP_PATH" "${notary_args[@]}"
  xcrun stapler staple "$STAGED_APP"
  # macOS can attach Finder provenance while stapling. It is not part of the
  # signed bundle, so clear it before the final strict signature assessment.
  /usr/bin/xattr -cr "$STAGED_APP"
  xcrun stapler validate "$STAGED_APP"
  /usr/bin/codesign --verify --deep --strict --verbose=2 "$STAGED_APP"
  /usr/sbin/spctl --assess --type execute --verbose=2 "$STAGED_APP"

  rm -f "$ZIP_PATH"
  /usr/bin/ditto \
    -c \
    -k \
    --sequesterRsrc \
    --keepParent \
    "$STAGED_APP" \
    "$ZIP_PATH"
else
  printf '\nSigned package created without notarization.\n'
  printf 'Set NOTARY_PROFILE after storing Apple credentials to notarize it.\n'
  printf 'Do not distribute this package as a trusted public Mac release.\n'
fi

printf '\nPackage: %s\n' "$ZIP_PATH"
