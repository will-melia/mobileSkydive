# source this: . scripts/env.sh
export ANDROID_HOME="$HOME/Library/Android/sdk"
export JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home"
export PATH="$HOME/.local/scrcpy:$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"
export PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
export APP_ID=com.mobileskydive.app
export ADB="$ANDROID_HOME/platform-tools/adb"  # make scrcpy use the SDK adb, avoids server version clashes
# Wireless debugging shows the phone twice (mDNS name + ip:port); pin to the ip:port entry.
if [ -z "$ANDROID_SERIAL" ]; then
  _s="$("$ADB" devices 2>/dev/null | awk '/^[0-9.]+:[0-9]+[ \t]+device$/{print $1; exit}')"
  [ -n "$_s" ] && export ANDROID_SERIAL="$_s"
fi
