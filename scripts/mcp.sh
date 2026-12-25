#!/usr/bin/env bash
# Start the phone MCP server. Claude Code runs this itself; see "Claude Code MCP server" in the README.
DIR="$(cd "$(dirname "$0")" && pwd)"
chosen="$ANDROID_SERIAL"
. "$DIR/env.sh"
# env.sh pins today's Wi-Fi address, which goes stale; the server picks the phone on every call instead.
if [ -n "$chosen" ]; then export ANDROID_SERIAL="$chosen"; else unset ANDROID_SERIAL; fi
# Apps started from the Dock have a short PATH, so look for uv in the usual places too.
export PATH="$PATH:/usr/local/bin:/opt/homebrew/bin:$HOME/.local/bin:/Library/Frameworks/Python.framework/Versions/Current/bin"
exec uv run --quiet --script "$DIR/phone_mcp.py"
