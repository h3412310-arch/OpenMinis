#!/usr/bin/env bash
set -euo pipefail
mkdir -p build-logs out
# A failed command must fail the step even though output is piped to tee.
run_log() { local name="$1"; shift; "$@" 2>&1 | tee "build-logs/$name.log"; }
run_log toolchain bash -c 'xcodebuild -version; xcrun --sdk iphoneos --show-sdk-version; go version; meson --version; ninja --version; df -h .'
# FFmpeg silently omits its Metal deinterlacing filter without this component.
if ! xcrun --sdk iphoneos metal --version > build-logs/metal-probe.log 2>&1; then
  run_log metal-download xcodebuild -downloadComponent MetalToolchain
fi
run_log metal-verify xcrun --sdk iphoneos metal --version
# Official dependency order: FFmpeg must see the completed LAME archive.
run_log 01-lame bash deps/build_lame.sh
run_log 02-ffmpeg bash deps/build_ffmpeg.sh
run_log 03-ish bash deps/build_ish.sh
run_log 04-alpine-rootfs bash deps/prepare_alpine_rootfs.sh
run_log 05-rclone bash deps/build_rclone_ios.sh
for file in deps/lame-build/lib/libmp3lame.a deps/resources/alpine-rootfs.zip; do
  test -s "$file" || { echo "ERROR: missing required native artifact $file"; exit 1; }
done
test -d deps/frameworks/Rclone.xcframework
# Do not override OTHER_LDFLAGS: upstream force-loads native archives.
# Do not pass one PRODUCT_BUNDLE_IDENTIFIER globally: extensions need distinct IDs.
run_log 06-xcodebuild xcodebuild \
  -project src/ios/Minis.xcodeproj -scheme Minis -configuration Release \
  -destination 'generic/platform=iOS' -derivedDataPath "$PWD/build-derived" \
  -resultBundlePath "$PWD/build-logs/Minis.xcresult" \
  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY= \
  DEVELOPMENT_TEAM= COMPILER_INDEX_STORE_ENABLE=NO build
python3 .github/scripts/package_ipa.py
