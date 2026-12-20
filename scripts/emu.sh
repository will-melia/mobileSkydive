#!/usr/bin/env bash
# Start the emulator (a window opens on your Mac) and wait until it is fully booted.
. "$(dirname "$0")/env.sh"
if ! adb devices | grep -q "emulator-.*device$"; then
  nohup emulator -avd skydive -no-boot-anim -no-audio -netdelay none -netspeed full -no-snapshot-save \
    > "$PROJECT_DIR/.emulator.log" 2>&1 &
  echo "starting emulator..."
fi
adb wait-for-device
until [ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = "1" ]; do sleep 2; done
# kill animations so everything feels snappier and screenshots are stable
adb shell settings put global window_animation_scale 0
adb shell settings put global transition_animation_scale 0
adb shell settings put global animator_duration_scale 0
echo "emulator ready"
