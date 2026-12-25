#!/usr/bin/env bash
# Run something on the shared phone while holding a machine-wide lock, so agents in
# different worktrees take turns instead of overwriting each other's install.
#
#   ./scripts/on-phone.sh                    build+install+launch, then screenshot -> .screens/latest.png
#   ./scripts/on-phone.sh -n login           same, screenshot -> .screens/login.png
#   ./scripts/on-phone.sh -- adb shell input tap 500 900   run any command under the lock
#   ./scripts/on-phone.sh -t 600 -- ...      wait at most 600s for the lock (default 900)
#
# The lock lives outside the repo so every worktree sees the same one.
# A lock whose owner process died is taken over automatically.

. "$(dirname "$0")/env.sh"

LOCK_DIR="${PHONE_LOCK_DIR:-$HOME/.cache/mobileskydive/phone.lock}"
WAIT=900
SHOT=latest
while getopts "n:t:" o; do
  case $o in n) SHOT=$OPTARG ;; t) WAIT=$OPTARG ;; *) exit 2 ;; esac
done
shift $((OPTIND - 1))
[ "${1-}" = "--" ] && shift

mkdir -p "$(dirname "$LOCK_DIR")"
WHO="$(basename "$PROJECT_DIR") (pid $$)"
start=$SECONDS
announced=0
while ! mkdir "$LOCK_DIR" 2>/dev/null; do
  owner_pid="$(cut -d' ' -f1 "$LOCK_DIR/owner" 2>/dev/null)"
  if [ -n "$owner_pid" ] && ! kill -0 "$owner_pid" 2>/dev/null; then
    echo "[on-phone] removing stale lock from dead pid $owner_pid"
    rm -rf "$LOCK_DIR"; continue
  fi
  if [ $((SECONDS - start)) -ge "$WAIT" ]; then
    echo "[on-phone] gave up after ${WAIT}s; phone held by: $(cat "$LOCK_DIR/owner" 2>/dev/null)" >&2
    exit 75
  fi
  if [ $announced -eq 0 ]; then
    echo "[on-phone] phone busy (held by: $(cut -d' ' -f2- "$LOCK_DIR/owner" 2>/dev/null)); waiting..."
    announced=1
  fi
  sleep 2
done
echo "$$ $WHO" > "$LOCK_DIR/owner"
trap 'rm -rf "$LOCK_DIR"' EXIT INT TERM HUP
[ $announced -eq 1 ] && echo "[on-phone] got the phone after $((SECONDS - start))s"

"$PROJECT_DIR/scripts/unlock.sh" >/dev/null 2>&1   # wake + enter PIN if locked (no-op otherwise)
if [ $# -gt 0 ]; then
  "$@"
else
  "$PROJECT_DIR/scripts/run.sh" || exit $?
  sleep 2   # let the first frame render
  "$PROJECT_DIR/scripts/shot.sh" "$SHOT"
fi
