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

## Phone agent (OpenRouter)
`agent.sh` gives a task to a GPT model, which looks at the screen and taps/types/scrolls over adb until it is done.
It takes the phone lock itself and prints the real cost of the run.

```
./scripts/agent.sh "open Settings and tell me the Android version"
./scripts/agent.sh --max-steps 10 --max-cost 0.02 "..."   # defaults: 25 steps, $0.05
./scripts/agent.sh --model openai/gpt-6.1-terra "..."     # or set SKYDIVE_MODEL
./scripts/agent.sh --check                                # test key + model, no phone needed
```
Default model: `openai/gpt-6-luna` ($0.10 per 1M tokens in, $0.50 out, checked 2026-12-25).
Key: `OPENROUTER_API_KEY`, or `~/.config/mobileskydive/openrouter-key` (chmod 600, not in git).
Each step sends a screenshot and the on-screen text to OpenRouter, so avoid tasks that open private screens.
Exit codes: 0 done, 1 failed or gave up, 2 setup problem, 3 step or cost limit reached.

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
