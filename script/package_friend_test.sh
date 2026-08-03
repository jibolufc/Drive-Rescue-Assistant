#!/usr/bin/env bash
set -euo pipefail

APP_NAME="DriveRescueAssistant"
PACKAGE_NAME="DriveRescueAssistant-mac-friend-test"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DERIVED_DATA="$ROOT_DIR/build/Xcode"
BUILT_APP="$DERIVED_DATA/Build/Products/Release/$APP_NAME.app"
DIST_DIR="$ROOT_DIR/dist/friend-test"
STAGING_DIR="$DIST_DIR/$PACKAGE_NAME"
PACKAGED_APP="$STAGING_DIR/$APP_NAME.app"
ZIP_PATH="$DIST_DIR/$PACKAGE_NAME.zip"
ENGINE_BUNDLE="$ROOT_DIR/build/macos-engine/dist/DriveRescueEngine"

rm -rf "$DERIVED_DATA" "$STAGING_DIR" "$ZIP_PATH"
mkdir -p "$STAGING_DIR"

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

ditto "$BUILT_APP" "$PACKAGED_APP"
mkdir -p "$PACKAGED_APP/Contents/Resources"
ditto "$ENGINE_BUNDLE" "$PACKAGED_APP/Contents/Resources/DriveRescueEngine"
ditto "$ROOT_DIR/docs/FRIEND_TEST_GUIDE.md" "$STAGING_DIR/FRIEND_TEST_GUIDE.md"
ditto "$ROOT_DIR/docs/V0.9_RELEASE_CANDIDATE_CHECKLIST.md" "$STAGING_DIR/V0.9_RELEASE_CANDIDATE_CHECKLIST.md"

# Sign every nested engine binary before sealing the test app. The on-disk
# runtime avoids macOS rejecting a one-file helper's temporary Python library.
while IFS= read -r -d '' embedded_file; do
  if /usr/bin/file -b "$embedded_file" | /usr/bin/grep -q 'Mach-O'; then
    /usr/bin/codesign \
      --force \
      --sign - \
      --timestamp=none \
      "$embedded_file"
  fi
done < <(/usr/bin/find "$PACKAGED_APP/Contents/Resources/DriveRescueEngine" -type f -print0)

/usr/bin/codesign \
  --force \
  --sign - \
  --timestamp=none \
  "$PACKAGED_APP"
/usr/bin/codesign --verify --deep --strict --verbose=2 "$PACKAGED_APP"

cat > "$STAGING_DIR/README.txt" <<'EOF'
Drive Rescue Assistant - Friend Test Build

Open FRIEND_TEST_GUIDE.md first, then use V0.9_RELEASE_CANDIDATE_CHECKLIST.md.

If macOS blocks the app because it is not yet notarized:
right-click DriveRescueAssistant.app, choose Open, then confirm.

This early build is for testing only.
EOF

/usr/bin/ditto \
  -c \
  -k \
  --sequesterRsrc \
  --keepParent \
  "$STAGING_DIR" \
  "$ZIP_PATH"

echo "$ZIP_PATH"
