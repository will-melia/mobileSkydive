#!/usr/bin/env bash
# Mirror + control the connected phone on your Mac (low lag). Ctrl+C or close the window to stop.
. "$(dirname "$0")/env.sh"
if ! adb devices | grep -qE "\sdevice$"; then
  echo "No phone found. Plug in USB (USB debugging on) or run: adb pair <ip:port>; adb connect <ip:port>"; exit 1
fi
exec scrcpy --max-size 1280 --max-fps 30 --video-bit-rate 6M --stay-awake --turn-screen-off=false "$@"
