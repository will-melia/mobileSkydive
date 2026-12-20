<img src="assets/icon.svg" width="64" height="64" alt="">

# mobileSkydive

Kotlin / Jetpack Compose Android assistant. Created in [T3 Code](https://t3.codes).

## Dev loop (real phone)
1. Phone: Settings > About phone > tap *Build number* 7x > Developer options > enable **USB debugging** (and **Wireless debugging** if you want no cable).
2. Plug in via USB and accept the "Allow USB debugging" prompt.
3. `./scripts/phone.sh`  mirror the phone on the Mac (scrcpy)
4. `./scripts/run.sh`    build + install + launch on the phone
5. `./scripts/shot.sh`   screenshot to `.screens/latest.png` (this is how Claude sees the app)

Emulator (`./scripts/emu.sh`) is available but heavy on this Mac and has no Google Maps.
Keep only ONE device connected, or set `ANDROID_SERIAL=<serial>`.
