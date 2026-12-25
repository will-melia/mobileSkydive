#!/usr/bin/env bash
# Wake the phone and enter the PIN if it is locked. No-op if already unlocked.
# PIN is read from ~/.config/mobileskydive/phone-pin (outside the repo, chmod 600).
# Note: `input text` puts the PIN briefly in the phone's process list; fine for a dev phone.
. "$(dirname "$0")/env.sh"
PIN_FILE="${PHONE_PIN_FILE:-$HOME/.config/mobileskydive/phone-pin}"

is_locked() {
  adb shell dumpsys trust 2>/dev/null | grep -q "deviceLocked=1" && return 0
  adb shell dumpsys window 2>/dev/null | grep -qE "mShowingLockscreen=true|isKeyguardShowing=true|mDreamingLockscreen=true" && return 0
  adb shell dumpsys power 2>/dev/null | grep -q "mWakefulness=Asleep\|mWakefulness=Dozing" && return 0
  return 1
}

on_lock_screen() { adb shell dumpsys window 2>/dev/null | grep -qE "mShowingLockscreen=true|isKeyguardShowing=true|mDreamingLockscreen=true"; }

is_locked || { echo "phone already unlocked"; exit 0; }
adb shell input keyevent KEYCODE_WAKEUP
sleep 1
# Only asleep, not locked: stop here, or the PIN would be typed into whatever app is open.
on_lock_screen || { echo "phone awake"; exit 0; }
[ -r "$PIN_FILE" ] || { echo "no PIN file at $PIN_FILE" >&2; exit 1; }
adb shell input swipe 540 1900 540 600 300   # dismiss keyguard to the PIN pad
sleep 1
on_lock_screen || { echo "phone unlocked"; exit 0; }   # the swipe was enough (face or trusted unlock)
adb shell input text "$(cat "$PIN_FILE")"
adb shell input keyevent KEYCODE_ENTER
sleep 1
if on_lock_screen; then echo "unlock FAILED" >&2; exit 1; fi
echo "phone unlocked"
