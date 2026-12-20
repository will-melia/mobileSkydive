#!/usr/bin/env bash
# Build debug APK, install on the running emulator/phone, launch it.
set -e
. "$(dirname "$0")/env.sh"
cd "$PROJECT_DIR"
./gradlew -q :app:installDebug
adb shell am force-stop $APP_ID
adb shell am start -n $APP_ID/.MainActivity >/dev/null
echo "launched $APP_ID"
