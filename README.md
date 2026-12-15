# SlideX

**Turn your Android phone into a presentation remote with a real laser pointer.**

SlideX runs a tiny server on your laptop/desktop. The phone scans a QR code once,
then sends key presses and gyroscope motion over your local network. There is no
account, no cloud, no telemetry, and nothing to configure on the venue Wi-Fi.

<p align="center"><img src="assets/slidex.png" width="140" alt="SlideX icon"></p>

## Features

| | |
|---|---|
| **Remote control** | Next / Previous, Start slideshow (`F5`), Black screen (`B`), End slideshow (`Esc`) |
| **Volume keys** | Volume-up = next slide, volume-down = previous, works while the phone is in your hand or pocket |
| **Laser pointer** | Tap the big pad once to show the dot, tilt the phone to move it, tap again to hide. Works upright, flat, or tilted thanks to gravity-aware axis mapping |
| **Phone screen** | Stays awake, pure-black UI so it does not glare in a dark room |
| **Foreground service** | Notification with Prev / Next / Disconnect actions, so you can leave the app and keep presenting |
| **Auto-reconnect** | Desktop restart, Wi-Fi blip, or IP change: the phone reconnects on its own with backoff |
| **One-time pairing** | 6-character token in a QR code; the desktop persists the token, the phone persists the host |
| **Local only** | TCP `8765` commands + UDP `8766` motion on your LAN or the phone's hotspot |

## Quick start

### 1. Desktop

Linux (recommended: install the package):

```bash
./build/build_deb.sh
sudo apt install ./dist/slidex_1.0.0_amd64.deb
slidex
```

Or run from source:

```bash
cd desktop
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m slidex
```

Windows: run `SlideX-1.0.0-setup.exe` from [Releases](https://github.com/byte-sajid/SlideX/releases).
The installer creates a **Desktop shortcut** and a **Start Menu** entry, adds the
TCP 8765 / UDP 8766 firewall rules, and installs per-user (no admin prompt).
A portable `dist\SlideX.exe` is available from the CI artifacts too.

### 2. Phone

Install `SlideX-1.0.0.apk` (from Releases or `dist/`), open it, tap **Scan QR**
and point the camera at the code in the desktop window. Manual entry
(`IP:TCP:UDP:TOKEN`) is available under the scan button.

### 3. Present

Press **Next** on the phone. That's it.

## How it works

```
┌──────────────┐   TCP 8765, NDJSON    ┌────────────────────┐
│ Android app  │ ────────────────────▶ │ Desktop server     │──▶ pynput / ydotool
│              │   auth + commands     │  (PyQt6)           │     └─▶ key presses
│              │   heartbeat 2 s       │                    │
│              │   UDP 8766, 20 B      │  laser overlay     │
│              │ ────────────────────▶ │  (60 fps, click-   │
└──────────────┘   gyro deltas         │   through window)  │
                                       └────────────────────┘
```

* Commands are newline-delimited JSON over TCP. Each is acknowledged, so the
  phone can show honest errors instead of failing silently.
* Motion is 20-byte UDP datagrams (`SB` magic, token, sequence, dx/dy in
  radians) at ~60 Hz. UDP is only accepted from the IP that authenticated over
  TCP, and the token is checked on every packet.
* The desktop integrates deltas into a target position and renders the dot with
  a small lerp at 60 fps, so lost packets cost only their own displacement.
* The overlay is a transparent, always-on-top, **click-through** window: it
  never steals clicks, focus, or keyboard input from your presentation.

Full details: [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

## Building

| Target | Command | Output |
|---|---|---|
| Linux package | `./build/build_deb.sh` | `dist/SlideX` + `dist/slidex_1.0.0_amd64.deb` (menu entry + icon) |
| Windows exe + installer | `powershell -File build\build_exe.ps1` | `dist\SlideX.exe` + `dist\SlideX-1.0.0-setup.exe` |
| Windows build from Linux | `./build/build_exe_wine.sh` (exe) / `build/windows/slidex.iss` via Wine `ISCC` | best-effort; Wine + Windows Python + Inno Setup 6 |
| Android APK | `./build/make_keystore.sh` then `./build/build_apk.sh` | `dist/SlideX-1.0.0.apk` |
| Everything | GitHub Actions → *build* workflow | three artifacts + tagged release |

Requirements: Python 3.11+ (3.12 recommended), JDK 17 for Android, Inno Setup 6.3+
for the Windows installer. GitHub Actions runs the full matrix on every push.

### What installers create

| Platform | Installed | Shortcuts |
|---|---|---|
| Windows (Inno Setup) | `%LOCALAPPDATA%\Programs\SlideX` (per-user), uninstaller, firewall rules | **Desktop** + **Start Menu** |
| Linux (.deb) | `/usr/bin/slidex`, `/usr/share/applications/slidex.desktop`, hicolor icon | application menu / dock |
| Android (APK) | `com.slidex.app` | app drawer launcher |

The Windows exe is a PyInstaller one-file build (no Python needed). The Linux
deb wraps the same one-file binary. Both are built from `build/slidex.spec`.

### Release signing (Android)

`./build/make_keystore.sh` creates `android/release.jks` + `android/keystore.properties`
(both git-ignored) and prints the certificate SHA-256. **Back them up** — future
updates must be signed with the same key.

For CI, add these repository secrets (Settings → Secrets → Actions):

| Secret | Value |
|---|---|
| `ANDROID_KEYSTORE_BASE64` | `base64 -w0 android/release.jks` |
| `ANDROID_STORE_PASSWORD` | `storePassword` from `keystore.properties` |
| `ANDROID_KEY_ALIAS` | `slidex` |
| `ANDROID_KEY_PASSWORD` | `keyPassword` from `keystore.properties` |

Without them the release APK is debug-signed (installable, but not upgradeable
across CI runs).

## Install the APK on a phone

```bash
adb install -r -g dist/SlideX-1.0.0.apk
```

The APK is signed with `android/release.jks` when `android/keystore.properties`
exists (see below); otherwise the build falls back to the debug key so it still
installs.

MIUI/Xiaomi note: if `adb install` fails with `INSTALL_FAILED_USER_RESTRICTED`,
enable *Developer options → Install via USB* and use `adb install -r -g` again.

## Firewall

The desktop listens on `0.0.0.0:8765/tcp` and `8766/udp`. If the phone cannot
connect:

* **Windows** — allow the app when Windows Defender prompts, or run once in an
  elevated terminal:

  ```bat
  netsh advfirewall firewall add rule name="SlideX TCP" dir=in action=allow protocol=TCP localport=8765
  netsh advfirewall firewall add rule name="SlideX UDP" dir=in action=allow protocol=UDP localport=8766
  ```

* **Linux (ufw)** — `sudo ufw allow 8765/tcp && sudo ufw allow 8766/udp`
* **Linux (firewalld)** — `sudo firewall-cmd --add-port=8765/tcp --add-port=8766/udp --permanent && sudo firewall-cmd --reload`

`slidex --diagnose` prints the interfaces, the chosen pairing address, the
backend, the bind result **and** ready-to-paste firewall commands as JSON — it
works even when the ports are already in use.

## Hotspot mode (venue Wi-Fi blocks device-to-device traffic)

Campus and guest networks often use AP isolation, which silently drops every
packet between two clients. Use the phone as the access point instead:

1. Phone → *Settings → Hotspot & tethering → Wi-Fi hotspot*.
2. Join that hotspot from the laptop.
3. Reopen SlideX on the laptop — the QR now shows the hotspot address
   (`192.168.43.x`, `172.20.10.x`, …). Hotspot subnets are ranked above the
   default route automatically.
4. Scan the QR again on the phone.

## Linux input backends

| Session | Backend | Notes |
|---|---|---|
| Windows | `pynput` (Win32 `SendInput`) | nothing to install |
| Linux/X11 | `pynput` (XTEST) | nothing to install |
| Linux/Wayland | `ydotool` (preferred) or `wtype` | `sudo apt install ydotool` and enable the `ydotoold` service, or `sudo apt install wtype` |

The desktop window shows which backend is live and offers **Re-check keyboard**
after you install something. If no backend is available the phone still gets an
honest `injection_unavailable` error instead of a false success.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Phone can't connect | Same network? Try hotspot mode above. Check firewalls. Run `slidex --diagnose`. |
| QR code not fully visible / tiny window | Resize the window — the QR re-renders at the exact size available and the layout switches to one column below 900 px. Everything stays reachable via scrolling. |
| Dot doesn't move | Is the laser toggle on (red **LASER ON**)? Is the gyroscope available? Try **Recenter** in settings. |
| Dot moves the wrong way | Settings → *Invert horizontal* / *Invert vertical*. The mapping already adapts to upright/flat grips. |
| Keys don't reach the slideshow | Click the slideshow window first on the desktop; macOS-style focus stealing does not exist here, but some fullscreen apps ignore synthetic keys. |
| "Desktop closed the connection" | The desktop app quit — restart it; the phone reconnects automatically. |
| Black screen won't clear | Press **Esc** on the desktop (SlideX sends it on quit too). |
| Overlay eats clicks | Verified click-through on X11 and Windows; update to the latest build if you see this. |

## Privacy & security

* Nothing leaves your network. No accounts, no analytics, no update pings.
* The control channel is authenticated with a 6-character token (31⁶ ≈ 887
  million combinations), rate-limited and IP-banned after repeated failures.
* UDP motion packets are accepted only from the authenticated TCP peer and must
  carry the same token; a missing/incorrect token is dropped and counted.
* Traffic is **not** encrypted. Use it on networks you trust (home, hotspot) —
  see the backlog in `docs/TASKS.md` for TLS/PSK plans.
* The laser overlay is click-through and never captures keyboard input.

## Repository layout

```
desktop/            Python 3.11+ / PyQt6 desktop app + tests
android/            Kotlin / Jetpack Compose app (minSdk 26, targetSdk 34)
build/              icon generator, PyInstaller spec, .deb, Windows, APK scripts
.github/workflows/  CI: Linux deb, Windows exe+installer, Android APK, releases
docs/               PLAN, PROTOCOL, TASKS, MEMORY (design + progress record)
```

## License

MIT — see [`build/linux/copyright`](build/linux/copyright).
