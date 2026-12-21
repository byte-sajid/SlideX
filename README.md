<p align="center">
  <a href="https://github.com/byte-sajid/SlideX/releases">
    <img src="assets/banner.png" alt="SlideX — your phone is the remote, your wrist is the laser" width="100%">
  </a>
</p>

<p align="center">
  <a href="https://github.com/byte-sajid/SlideX/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/byte-sajid/SlideX?style=for-the-badge&color=FF3B30"></a>
  <img alt="Platforms" src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS%20%7C%20Android-1f2937?style=for-the-badge">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-1f2937?style=for-the-badge">
  <img alt="Python" src="https://img.shields.io/badge/python-3.11%2B-1f2937?style=for-the-badge">
  <img alt="Android" src="https://img.shields.io/badge/Android-8.0%2B-1f2937?style=for-the-badge">
</p>

<p align="center">
  <b>Turn your Android phone into a presentation remote — with a real laser pointer.</b><br>
  Next / previous, start / end, black screen, volume-key shortcuts and a gyroscope laser dot<br>
  that tracks your hand over the projected slide. Local network only. No account, no cloud, no telemetry.
</p>

<p align="center">
  <img src="assets/screenshot-desktop.png" width="620" alt="SlideX desktop app showing the pairing QR code and a connected phone">
  <img src="assets/screenshot-phone.png" width="250" alt="SlideX Android remote: prev, next, start, black, exit and laser pad">
</p>

---

## Why SlideX

| | |
|---|---|
| 🎯 **A laser that actually points** | The dot is drawn in a click-through overlay on top of the projected slide and follows the phone's gyroscope at ~60 Hz — no laser hardware, no HDMI capture. |
| 📶 **Works on the venue Wi-Fi** | Plain TCP/UDP on your LAN, with a hotspot mode for networks that block device-to-device traffic. Nothing touches the internet. |
| 🔒 **Pair once, reconnect forever** | A 6-character token in a QR code, persisted on both sides. Restart the laptop or lose Wi-Fi — the phone reconnects on its own. |
| ⌨️ **Real key presses** | Sends `Right` / `Left` / `F5` / `B` / `Esc` through `pynput` (Windows, macOS, X11) or `ydotool` / `wtype` (Wayland), so it works with PowerPoint, Impress, Google Slides and anything else that listens to a keyboard. |
| 🖤 **Built for a dark room** | Pure-black Android UI, screen kept awake, haptic feedback, and a foreground-service notification with Prev / Next / Disconnect. |

## Download

Grab everything from the **[latest release](https://github.com/byte-sajid/SlideX/releases/latest)**.

| Platform | File | What it does |
|---|---|---|
| **Windows 10/11** | `SlideX-1.0.2-setup.exe` | Installer: Desktop + Start Menu shortcuts, firewall rules, uninstaller. Per-user, no admin prompt. |
| **Windows portable** | `SlideX.exe` | Single executable, no Python required. |
| **macOS 11+ (Intel & Apple Silicon)** | `SlideX-1.0.2.dmg` | Drag-to-Applications disk image. Ad-hoc signed, not notarized — first launch is right-click → **Open**. |
| **Linux (Debian/Ubuntu)** | `slidex_1.0.2_amd64.deb` | Installs `/usr/bin/slidex`, an application-menu entry and the icon. |
| **Linux portable** | `SlideX` | Single executable. |
| **Android 8.0+** | `SlideX-1.0.2.apk` | Release-signed app (`com.slidex.app`). |
| **iOS 16+ (scaffold)** | [`ios/`](ios/README.md) + `slidex-ios-simulator` CI artifact | SwiftUI remote (pairing, keys, gyro laser). Builds and tests in CI; installing on a physical iPhone needs an Apple ID team in Xcode. Not on the App Store yet. |

> The phone and the laptop must be on the same network. Venue Wi-Fi with AP isolation? Use the phone's hotspot — see [Hotspot mode](#hotspot-mode).

## Quick start

### 1 · Desktop

**Windows** — run `SlideX-1.0.2-setup.exe`, then launch **SlideX** from the Desktop or Start Menu.

**Linux** — install the package:

```bash
sudo apt install ./slidex_1.0.2_amd64.deb
slidex
```

**macOS** — open the DMG, drag **SlideX** into *Applications*, then right-click → **Open** the first time (the build is ad-hoc signed rather than notarized). macOS asks for **Accessibility** once — that permission is what lets SlideX type keys into Keynote, PowerPoint and Google Slides. The laser and the pairing window work before you grant it, and the app shows a banner with a direct link to the right settings pane.

**From source**:

```bash
cd desktop
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m slidex
```

### 2 · Phone

Install `SlideX-1.0.2.apk`, open it, tap **Scan QR** and point the camera at the QR in the desktop window. Manual entry (`IP:TCP:UDP:TOKEN`) is available under the scan button.

```bash
adb install -r -g SlideX-1.0.2.apk
```

<sub>MIUI/Xiaomi: if `adb install` says `INSTALL_FAILED_USER_RESTRICTED`, enable *Developer options → Install via USB* and retry.</sub>

### 3 · Present

| Action | On the phone |
|---|---|
| Next slide | **NEXT** or **Volume Up** |
| Previous slide | **PREV** or **Volume Down** |
| Start slideshow | **START** (`F5`) |
| Black screen | **BLACK** (`B`) |
| End slideshow | **EXIT** (`Esc`) |
| Laser | Tap **TAP TO AIM** once to show the dot, tap again to hide it. Tilt the phone to move it. |

## How it works

```
┌──────────────┐   TCP 8765 · NDJSON     ┌────────────────────┐
│ Android app  │ ──────────────────────▶ │ Desktop server     │──▶ pynput / ydotool
│              │   auth + commands       │ (Python + PyQt6)   │     └─▶ key presses
│              │   heartbeat every 2 s   │                    │
│              │   UDP 8766 · 20 B       │ laser overlay      │
│              │ ──────────────────────▶ │ 60 fps, click-     │
└──────────────┘   gyro deltas           │ through window     │
                                         └────────────────────┘
```

- **Commands** are newline-delimited JSON over TCP. Every command is acknowledged, so the phone can show honest errors instead of failing silently.
- **Motion** is a 20-byte UDP datagram (`SB` magic, token, sequence, `dx`/`dy` in radians) at ~60 Hz. UDP is accepted only from the IP that authenticated over TCP, and the token is checked on every packet.
- The desktop integrates angular displacement into a target position and renders the dot with a short lerp at 60 fps. A lost packet costs only its own movement — no drift, no rubber-banding.
- The overlay is transparent, always-on-top and **click-through**: it never steals clicks, focus or keyboard input from your slideshow.
- Gyro axes are derived from gravity, so the mapping stays correct whether the phone is upright, flat or tilted. `Invert horizontal` / `Invert vertical` cover mirrored sensors.

Full wire format, timers and error codes: [`docs/PROTOCOL.md`](docs/PROTOCOL.md).

## Building

| Target | Command | Output |
|---|---|---|
| Linux package | `./build/build_deb.sh` | `dist/SlideX`, `dist/slidex_1.0.2_amd64.deb` |
| Windows exe + installer | `powershell -File build\build_exe.ps1` | `dist\SlideX.exe`, `dist\SlideX-1.0.2-setup.exe` |
| Windows from Linux | `./build/build_exe_wine.sh`, then `ISCC build\windows\slidex.iss /DVersion=1.0.2` | best effort (Wine + Windows Python + Inno Setup 6) |
| macOS app + DMG | `./build/build_macos.sh` (must run on macOS) | `dist/SlideX.app`, `dist/SlideX-1.0.2.dmg` |
| Android APK | `./build/make_keystore.sh` then `./build/build_apk.sh` | `dist/SlideX-1.0.2.apk` |
| iOS app | `cd ios && xcodegen generate` then build `SlideX` (Xcode, or the `ios` CI job) | `SlideX.app` (simulator artifact; device builds need a signing team) |
| Everything | GitHub Actions → **build** workflow | artifacts + tagged release |

Requirements: Python 3.11+ (3.12 recommended), JDK 17 for Android, Inno Setup 6.3+ for the Windows installer, macOS 11+ with Xcode command line tools for the DMG, Xcode 15+ and XcodeGen for iOS. CI runs the full matrix on every push and publishes a release for `v*` tags.

### Installers create

| Platform | Installed | Shortcuts |
|---|---|---|
| Windows (Inno Setup) | `%LOCALAPPDATA%\Programs\SlideX`, uninstaller, TCP 8765 / UDP 8766 firewall rules | **Desktop** + **Start Menu** |
| Linux (.deb) | `/usr/bin/slidex`, `/usr/share/applications/slidex.desktop`, hicolor icon | application menu / dock |
| macOS (.dmg) | `/Applications/SlideX.app`, ad-hoc signed, `NSLocalNetworkUsageDescription` in `Info.plist` | Launchpad / Spotlight |
| Android (APK) | `com.slidex.app` | app drawer |

### Android release signing

`./build/make_keystore.sh` creates `android/release.jks` + `android/keystore.properties` (both git-ignored) and prints the certificate SHA-256. **Back them up** — updates must be signed with the same key.

For CI, add these repository secrets (Settings → Secrets → Actions):

| Secret | Value |
|---|---|
| `ANDROID_KEYSTORE_BASE64` | `base64 -w0 android/release.jks` |
| `ANDROID_STORE_PASSWORD` | `storePassword` from `keystore.properties` |
| `ANDROID_KEY_ALIAS` | `slidex` |
| `ANDROID_KEY_PASSWORD` | `keyPassword` from `keystore.properties` |

Without them the release APK is debug-signed (installable, but not upgradeable across CI runs).

## Firewall

The desktop listens on `0.0.0.0:8765/tcp` and `8766/udp`. If the phone cannot connect:

- **Windows** — the installer adds the rules; if you use the portable exe, run once in an elevated terminal:

  ```bat
  netsh advfirewall firewall add rule name="SlideX TCP" dir=in action=allow protocol=TCP localport=8765
  netsh advfirewall firewall add rule name="SlideX UDP" dir=in action=allow protocol=UDP localport=8766
  ```

- **Linux (ufw)** — `sudo ufw allow 8765/tcp && sudo ufw allow 8766/udp`
- **Linux (firewalld)** — `sudo firewall-cmd --add-port=8765/tcp --add-port=8766/udp --permanent && sudo firewall-cmd --reload`
- **macOS** — allow incoming connections when prompted; to change it later: System Settings → Network → Firewall → Options → enable **SlideX**. macOS also asks for **Local Network** access the first time the phone connects.

`slidex --diagnose` prints the interfaces, the chosen pairing address, the input backend, the bind result **and** ready-to-paste firewall commands as JSON — it works even when the ports are already in use.

## Hotspot mode

Campus and guest networks often use AP isolation, which silently drops every packet between two clients. Use the phone as the access point:

1. Phone → *Settings → Hotspot & tethering → Wi-Fi hotspot*.
2. Join that hotspot from the laptop.
3. Reopen SlideX on the laptop — the QR now shows the hotspot address (`192.168.43.x`, `172.20.10.x`, …). Hotspot subnets are ranked above the default route automatically.
4. Scan the QR again on the phone.

## Keyboard input backends

| Platform | Backend | Notes |
|---|---|---|
| Windows | `pynput` (Win32 `SendInput`) | nothing to install |
| macOS | `pynput` (Quartz `CGEventPost`) | grant **Accessibility** once (System Settings → Privacy & Security) |
| Linux/X11 | `pynput` (XTEST) | nothing to install |
| Linux/Wayland | `ydotool` (preferred) or `wtype` | `sudo apt install ydotool` and enable `ydotoold`, or `sudo apt install wtype` |

The desktop window shows which backend is live and offers **Re-check keyboard** after you install something. If no backend is available, the phone receives an honest `injection_unavailable` error instead of a false success.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Phone can't connect | Same network? Try hotspot mode. Check firewalls. Run `slidex --diagnose`. |
| QR not fully visible / tiny window | Resize the window — the QR re-renders at the exact size available and the layout switches to one column below 900 px. Everything stays reachable via scrolling. |
| Dot doesn't move | Is the laser on (red **LASER ON**)? Does the phone have a gyroscope? Try **Recenter** in settings. |
| Dot moves the wrong way | Settings → *Invert horizontal* / *Invert vertical*. The mapping already adapts to upright/flat grips. |
| Keys don't reach the slideshow | Click the slideshow window first on the desktop. Some fullscreen apps ignore synthetic keys. On macOS also check **Accessibility** — the app shows a banner until it is granted. |
| macOS says "SlideX is damaged" or "unidentified developer" | The build is ad-hoc signed, not notarized. Right-click the app → **Open**, or run `xattr -dr com.apple.quarantine /Applications/SlideX.app`. |
| macOS: phone can't connect | Allow incoming connections when macOS prompts, or enable SlideX in System Settings → Network → Firewall → Options. |
| macOS: dot hidden behind fullscreen Keynote | Update to 1.0.2 or newer — 1.0.0/1.0.1 could not float over another application's Space. |
| "Desktop closed the connection" | The desktop app quit — restart it; the phone reconnects automatically. |
| Black screen won't clear | Press **Esc** on the desktop (SlideX sends it on quit too). |
| Overlay eats clicks | Verified click-through on X11 and Windows; update to the latest build if you see this. |

## Privacy & security

- Nothing leaves your network. No accounts, no analytics, no update pings.
- The control channel is authenticated with a 6-character token (31⁶ ≈ 887 million combinations), rate-limited and IP-banned after repeated failures.
- UDP motion is accepted only from the authenticated TCP peer and must carry the same token; a missing/incorrect token is dropped and counted.
- Traffic is **not** encrypted. Use it on networks you trust (home, hotspot). TLS/PSK is on the backlog in [`docs/TASKS.md`](docs/TASKS.md).
- The laser overlay is click-through and never captures keyboard input.
- macOS asks for **Local Network** (incoming Wi-Fi connections) and **Accessibility** (synthetic keys) the first time; both are local permissions with no data leaving the machine.

## Repository layout

```
desktop/            Python 3.11+ / PyQt6 app + pytest suite
android/            Kotlin / Jetpack Compose app (minSdk 26, targetSdk 34)
ios/                SwiftUI remote scaffold (XcodeGen project + XCTest suite)
build/              icon + branding generators, PyInstaller spec, .deb, Windows, macOS and APK scripts
.github/workflows/  CI: Linux deb, Windows exe + installer, macOS app + DMG, iOS simulator build, Android APK, tagged releases
docs/               PLAN, PROTOCOL, TASKS, MEMORY (design + progress record)
assets/             banner, icon, social preview, screenshots
```

## Developer

<p>
  <a href="https://github.com/byte-sajid"><img src="https://github.com/byte-sajid.png" width="88" alt="byte-sajid"></a>
</p>

**Sajid** · [@byte-sajid](https://github.com/byte-sajid)

Designed and built SlideX end-to-end — the wire protocol, the PyQt6 desktop app, the Kotlin/Compose remote, the laser overlay and the packaging pipeline.

| | |
|---|---|
| GitHub | [github.com/byte-sajid](https://github.com/byte-sajid) |
| Email | [byte.sajid09@gmail.com](mailto:byte.sajid09@gmail.com) |
| Issues & ideas | [github.com/byte-sajid/SlideX/issues](https://github.com/byte-sajid/SlideX/issues) |

If SlideX saved your presentation, a ⭐ on the repo is the best thank-you.

## License

MIT — see [`build/linux/copyright`](build/linux/copyright).
