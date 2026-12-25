<img src="assets/icon.svg" width="64" height="64" alt="">

# mobileSkydive

A tool for controlling an Android phone from Claude Code on the desktop, through the `scripts/` below (adb + scrcpy).
Includes a minimal Kotlin / Jetpack Compose app. Created in [T3 Code](https://t3.codes).

## Dev loop (real phone)
1. Phone: Settings > About phone > tap *Build number* 7x > Developer options > enable **USB debugging** (and **Wireless debugging** if you want no cable).
2. Plug in via USB and accept the "Allow USB debugging" prompt.
3. `./scripts/phone.sh`  mirror the phone on the Mac (scrcpy)
4. `./scripts/run.sh`    build + install + launch on the phone
5. `./scripts/shot.sh`   screenshot to `.screens/latest.png` (this is how Claude sees the app)

## Claude Code MCP server
Lets Claude Code use the phone directly: just ask, e.g. "open Settings on my phone and tell me the Android version".
Needs [uv](https://docs.astral.sh/uv/). Register it once, for every project:

```
claude mcp add -s user phone -- "$PWD/scripts/mcp.sh"
```
Tools: `look`, `tap`, `tap_sensitive`, `type_text`, `scroll`, `press`, `open_app`, `wait_for`, `release`.
Code: `scripts/phone_mcp.py` (the tools) and `scripts/phone.py` (adb and the safety rules).
Tests, no phone needed: `uv run tests/test_phone.py`. After changing the code, reconnect with `/mcp` or start a new session.

- **Approval:** `tap` refuses buttons that look like send, pay, delete and so on. `tap_sensitive` does those and asks you
  every time, even in bypass mode. Buttons are recognised by their label or id, so an unlabelled one can slip through.
- **Blocked apps:** banking, payment, password and code apps are never shown or opened.
  Add more in `~/.config/mobileskydive/blocked-apps`, part of a package name per line.
- **Passwords:** it does not type into password fields, and Claude never sees the PIN.
- **Privacy:** what is on the phone screen goes to Anthropic as part of the chat.
- **Limits:** typing is plain ASCII. Screens that keep updating take about 11s and can only be used by screenshot.

The server takes the phone lock below by itself and lets go after 60s idle, or on `release`.

## Devices
Emulator (`./scripts/emu.sh`) is available but heavy on this Mac and has no Google Maps.
Keep only ONE device connected, or set `ANDROID_SERIAL=<serial>`.

## Multiple agents / worktrees sharing the phone
There is one phone and one app ID, so installs from different worktrees would overwrite each other.
**Never call `run.sh` / `adb` against the phone directly from an agent. Go through the lock:**

```
./scripts/on-phone.sh                 # build + install + launch + screenshot (.screens/latest.png)
./scripts/on-phone.sh -n login        # screenshot named .screens/login.png
./scripts/on-phone.sh -- adb shell input tap 500 900   # any command, under the lock
```
The lock is machine-wide (`~/.cache/mobileskydive/phone.lock`), queues callers, and self-heals if the holder dies.
Exit code 75 = timed out waiting (raise with `-t <seconds>`). Keep each locked session short: build/install, look, done.

`on-phone.sh` auto-unlocks the phone first (`scripts/unlock.sh`, PIN read from `~/.config/mobileskydive/phone-pin`, not in git).
To set it up on another Mac: `printf '<pin>' > ~/.config/mobileskydive/phone-pin && chmod 600 ~/.config/mobileskydive/phone-pin`.
