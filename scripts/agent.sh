#!/usr/bin/env bash
# Give a phone task to a cheap GPT model on OpenRouter. Holds the shared phone lock while it runs.
#   ./scripts/agent.sh "open Settings and tell me the Android version"
#   ./scripts/agent.sh --max-steps 10 --max-cost 0.02 "..."     (see --help)
DIR="$(cd "$(dirname "$0")" && pwd)"
. "$DIR/env.sh"
case " $* " in *" --check "*|*" --help "*|*" -h "*) exec python3 "$DIR/agent.py" "$@" ;; esac
[ "$(adb get-state 2>/dev/null)" = device ] || {
  echo "No phone found (or several). Connect one, or set ANDROID_SERIAL=<serial>." >&2; exit 1; }
exec "$DIR/on-phone.sh" -- python3 "$DIR/agent.py" "$@"
