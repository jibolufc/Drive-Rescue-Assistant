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
ENGINE_PATH="$ROOT_DIR/build/macos-engine/dist/DriveRescueEngine"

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
ditto "$ENGINE_PATH" "$PACKAGED_APP/Contents/Resources/DriveRescueEngine"
ditto "$ROOT_DIR/docs/FRIEND_TEST_GUIDE.md" "$STAGING_DIR/FRIEND_TEST_GUIDE.md"
ditto "$ROOT_DIR/docs/V0.9_RELEASE_CANDIDATE_CHECKLIST.md" "$STAGING_DIR/V0.9_RELEASE_CANDIDATE_CHECKLIST.md"

# Sign only after every bundled helper resource is in place. This prevents
# Gatekeeper from treating the downloaded app as a damaged, modified bundle.
/usr/bin/codesign \
  --force \
  --deep \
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
