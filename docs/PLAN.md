# SlideX — Architecture & Plan

**Version:** 1.0.2 · **Status:** shipped (Phases 1–6 complete, 7 in progress) · **Last updated:** 2026-12-21

SlideX is a local-network presentation remote composed of two apps:

| App | Platform | Role |
|---|---|---|
| **SlideX Desktop** | Windows 10/11 `.exe`, macOS 11+ `.app`/`.dmg`, Linux `.deb` (X11 + Wayland fallback) | TCP command server, UDP motion sink, keyboard injector, transparent laser overlay, QR pairing window |
| **SlideX Remote** | Android 8.0+ (API 26) `.apk` | QR pairing, slide buttons, hardware volume-key mapping, 60 Hz gyroscope → UDP stream, sensitivity + smoothing |

No cloud, no accounts, no internet dependency at runtime. Everything is peer-to-peer on the local L2/L3 network.

---

## 1. Design principles

1. **Reliability for commands, low latency for motion.** Commands (next/prev/start/exit/black/laser on/off) run over a token-authenticated TCP session. Laser movement runs over fire-and-forget UDP at ~60 Hz. Nothing important is ever sent over UDP.
2. **Fail visible, never silently.** Every connection state, injected key, dropped packet burst and auth failure is surfaced in the desktop UI (status line + tray tooltip) and the Android status pill.
3. **No placeholder code.** Each phase ends with something runnable and testable. `TODO` bodies are not allowed in committed code.
4. **Provider-agnostic input injection.** A small `InputBackend` interface with `pynput` (Windows / macOS / X11) and `ydotool` / `wtype` (Wayland) implementations chosen at runtime.
5. **Zero runtime config required.** Sensible defaults; optional `~/.config/slidex/config.json` for gain, port, token persistence, and laser appearance.

---

## 2. System architecture

```
┌───────────────────────────── Android (Kotlin/Compose) ─────────────────────────────┐
│  MainActivity                                                                      │
│   ├── PairingScreen   CameraX + ML Kit QR → slidex://ip:tcp:udp:token            │
│   │                   + manual IP/port/token entry                                  │
│   ├── RemoteScreen    Next / Prev / Start(F5) / Exit(Esc) / Black(B) + LASER pad    │
│   └── Settings        sensitivity slider, inversion, smoothing, haptics             │
│                                                                                     │
│  ConnectionManager (@Singleton)                                                     │
│   ├── TcpClient  (coroutine IO thread, NDJSON frames, heartbeat 2 s, backoff)        │
│   ├── UdpMotionSender (DatagramSocket, 60 Hz, 20-byte binary packet)                │
│   └── GyroStreamer  (SensorManager TYPE_GYROSCOPE → deadzone → low-pass → integrate) │
└──────────────────────────────────┬──────────────────────────────────────────────────┘
                                   │ Wi-Fi / phone hotspot
             TCP 8765 (NDJSON)     │      UDP 8766 (binary motion)
┌──────────────────────────────────┴──────────────────────────────────────────────────┐
│                              Desktop (Python 3.11+ / PyQt6)                          │
│                                                                                     │
│  net/TcpServer  ──► CommandRouter ──► input/InputBackend ──► OS (pynput/ydotool)     │
│      │                    │                                                          │
│      │  auth, heartbeat   └──► LaserController.state (thread-safe)                   │
│      │                                 ▲                                            │
│  net/UdpServer ── validate token/IP ───┘                                            │
│                                                                                     │
│  ui/MainWindow  (IP, port, QR, status, session token, copy/regenerate, settings)     │
│  ui/LaserOverlay (frameless, click-through, always-on-top, 60 fps dot)               │
│  ui/TrayIcon     (show/hide, laser test, quit)                                       │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Threading model (desktop)

| Thread | Owns | Communication |
|---|---|---|
| Qt main thread | All widgets, overlay, tray, QTimer 60 fps render | Slot learning via signals |
| `TcpAcceptThread` | `socket.accept()` loop + per-client reader threads | Emits Qt signals (`client_connected`, `command`, `client_disconnected`) |
| Per-client reader thread | Socket recv, line framing, JSON decode, heartbeat bookkeeping | Emits signals; writes replies on the socket with a per-client lock |
| `UdpReceiverThread` | `recvfrom`, struct unpack, token/IP/seq checks, laser integration under a lock | Updates `LaserState` (locking) — no signal per packet (avoids Qt event flooding) |
| `LaserRenderTimer` (Qt) | Reads `LaserState`, lerps render position, `update(dirty_rect)` | — |

Key rule: **no widget is touched off the Qt thread.** Worker threads only emit signals or mutate locked state objects.

### 2.2 Laser motion pipeline

Android (per sensor sample, ~200 Hz on device):
```
rad/s (gyro x,y) → deadzone (default 0.035 rad/s) → low-pass EMA (α=0.35) → integrate over dt
→ accumulate dx,dy → every 16 ms flush as one UDP packet (dx,dy in radians, float32)
→ ×sensitivity multiplier (0.25…3.0) applied before integrate
```
Desktop:
```
packet → target += (dx,dy) × GAIN_PX_PER_RAD (default 900)
render += (target − render) × 0.45   # per 60 fps frame; hides packet jitter, adds ~1 frame lag
clamp to union of all screen geometries
```
Sending integrated angular displacement (not accumulated pixel deltas) means a lost UDP packet costs only that packet's tiny displacement, never a permanent offset or rubber-banding.

### 2.3 Wayland strategy

* Detect `XDG_SESSION_TYPE=wayland` (or `WAYLAND_DISPLAY` set and `DISPLAY` unset).
* Prefer `ydotool` (`ydotool key 106:1 106:0` style press/release of Linux evdev codes) — requires `ydotoold` running with `/dev/uinput` access.
* If only `wtype` exists, use `wtype -k Right` (works on wlroots/KDE, not GNOME).
* If neither works, the app still runs (server, overlay, QR) and shows a persistent banner: *"Keyboard injection unavailable — install ydotool (see README)"*. No crash, no silent no-op.
* Overlay on Wayland: window is still composited but `WindowTransparentForInput` is honoured by Qt's Wayland backend for `wl_surface` input regions in most compositors; documented limitation if unsupported.

---

## 3. Tech stack (pinned)

### Desktop
| Concern | Choice | Notes |
|---|---|---|
| Runtime | Python 3.11+ (dev box: 3.14.8) | `from __future__ import annotations` everywhere |
| GUI | `PyQt6==6.11.*` (env has 6.11.0 / Qt 6.11.2) | LGPL; PyInstaller hooks exist |
| QR | `qrcode==8.*` + `Pillow==11.*` | Rendered to a `QPixmap`, saved PNG for docs |
| Key injection | `pynput==1.8.*`; `ydotool`/`wtype` binaries | Runtime-probed |
| Networking | stdlib `socket`, `threading`, `json`, `struct` | No aiohttp/websockets dependency |
| Packaging | PyInstaller 6.x + `dpkg-deb` + Inno Setup 6 + `hdiutil` | `slidex.spec` shared by all three OSes |

Rationale: PyQt6 over Tkinter for a real translucent, always-on-top, click-through window; stdlib sockets over FastAPI/websockets because the protocol is tiny and we must ship a `.deb` with no service management.

### Android
| Concern | Choice |
|---|---|
| Language / UI | Kotlin 1.9.24, Jetpack Compose (BOM 2024.06.00), Material3 |
| SDK | `compileSdk 34`, `minSdk 26`, `targetSdk 34` |
| Build | AGP 8.5.2, Gradle 8.7 (wrapper dist already cached on dev box), JDK 17 toolchain (JDK 21 installed — Gradle toolchain auto-provisions 17 or falls back) |
| QR scan | CameraX 1.3.4 + ML Kit `barcode-scanning:17.3.0` (bundled model, no Play Services required) |
| Networking | `java.net.Socket` + `DatagramSocket` on `Dispatchers.IO`; no OkHttp/Ktor |
| Persistence | `SharedPreferences` (host, token, sensitivity) |
| Architecture | Single-activity Compose + a `ConnectionManager` singleton holding `StateFlow`s |

Rationale: no third-party networking stack keeps the APK small and removes a whole class of TLS/OkHttp config issues on LAN; ML Kit bundled avoids "works only on Play devices".

---

## 4. Directory structure

```
SlideX/
├── docs/                      # persistent memory (this system)
│   ├── PLAN.md  PROTOCOL.md  TASKS.md  MEMORY.md
├── desktop/
│   ├── requirements.txt
│   ├── run_dev.sh
│   ├── slidex/
│   │   ├── __main__.py        # entrypoint: CLI args, config, QApplication bootstrap
│   │   ├── app.py             # wires services + UI, single-instance guard
│   │   ├── config.py          # dataclass config, load/save, paths
│   │   ├── logging_setup.py
│   │   ├── net/
│   │   │   ├── protocol.py    # constants, framing, validation, structs
│   │   │   ├── netinfo.py     # interface enumeration + hotspot-aware IP ranking
│   │   │   ├── tcpserver.py   # accept loop, auth, heartbeat, dispatch
│   │   │   ├── udpserver.py   # motion receiver + laser integration
│   │   │   └── discovery.py   # optional UDP beacon (8767)
│   │   ├── input/
│   │   │   ├── backend.py     # InputBackend ABC + factory + Wayland detection
│   │   │   ├── pynput_backend.py
│   │   │   └── external_backend.py  # ydotool / wtype subprocess backend
│   │   ├── core/
│   │   │   ├── controller.py  # command router, state machine, Qt signals
│   │   │   ├── laser.py       # LaserState (locked geometry) + dot rendering params
│   │   │   └── session.py     # token generation, auth rate limiting, ban list
│   │   └── ui/
│   │       ├── main_window.py  laser_overlay.py  qr.py  tray.py  styles.py
│   ├── tests/                 # pytest: protocol, laser math, token, netinfo, ipc
├── android/
│   ├── settings.gradle.kts  build.gradle.kts  gradle.properties  local.properties(gitignored)
│   ├── gradle/wrapper/gradle-wrapper.properties (+ jar)
│   └── app/
│       ├── build.gradle.kts  proguard-rules.pro
│       └── src/main/
│           ├── AndroidManifest.xml
│           ├── java/com/slidex/app/
│           │   ├── MainActivity.kt  SlideXApp.kt
│           │   ├── net/  (PairedHost, TcpClient, UdpMotionSender, ConnectionManager, Protocol)
│           │   ├── sensor/ (GyroStreamer, Smoothing.kt)
│           │   ├── scan/ (QrAnalyzer, QrScannerScreen)
│           │   └── ui/   (PairingScreen, RemoteScreen, SettingsSheet, theme/)
│           └── res/ (values, xml/backup_rules, mipmap icons)
├── build/
│   ├── slidex.spec            # PyInstaller (onefile, windowed)
│   ├── build_exe.ps1 / .bat      # Windows native build
│   ├── windows/slidex.iss     # Inno Setup
│   ├── build_deb.sh              # Linux .deb
│   ├── linux/{control,postinst,prerm,slidex.desktop}
│   ├── build_apk.sh  make_keystore.sh  keystore.properties.example
│   ├── make_icon.py              # deterministic PNG/ICO/ICNS generation (Pillow)
│   └── .github/workflows/build.yml
├── assets/                       # icon source + generated artifacts
└── README.md
```

---

## 5. Security model

| Risk | Mitigation |
|---|---|
| Random LAN device hijacks slides | 6-char token (alphabet `2-9A-Z` minus `I/L/O`; 31⁶ ≈ 8.9×10⁸) required in `hello`; UDP packets must carry the same token **and** originate from a currently authenticated IP |
| Token brute force | Failed `hello` → connection dropped; 3 failures / 10 s per IP → 60 s ban; all attempts logged |
| Token shoulder-surf / QR photo | Token displayed only masked by default, "reveal" toggle; tray menu "Regenerate token" rotates it and disconnects clients |
| Stale/duplicate UDP motion | 16-bit sequence per client session; duplicates/regressions dropped |
| Pathological motion (buggy client) | Per-packet delta clamped to ±0.35 rad (~20°), per-second budget clamp; dot stays clamped to screen bounds |
| Accidental whole-screen black | `black` is a toggle keystroke only; quitting resets `Esc` once to restore any blacked-out slideshow |
| Single instance | TCP bind failure → second process refuses to start with a clear dialog (port already in use) |

Threat model boundary: SlideX assumes a trusted-ish LAN and physical proximity. It is not a hardened remote-access tool and must not be exposed to the internet (documented in README).

---

## 6. Packaging strategy

### Windows `.exe`
* PyInstaller `--onefile --windowed`, spec at `build/slidex.spec`, icon `assets/slidex.ico`, hidden imports `pynput.keyboard._win32`, `pynput.mouse._win32`.
* Artifact: `dist/SlideX.exe` (~45–60 MB, PyQt6).
* Installer: Inno Setup script adding Start-menu + Desktop shortcuts, `.pyw`-free, per-user install to `{localappdata}\SlideX`, plus firewall rules for TCP 8765 / UDP 8766 (both optional prompts).
* **Primary reliable path:** GitHub Actions `windows-latest` job (native build). Secondary: local cross-build under Wine (`build/build_exe_wine.sh`) documented as best-effort, since PyQt6 + Wine + PyInstaller is fragile.

### Linux `.deb`
* `build/build_deb.sh`: venv → PyInstaller onefile → stage `build/stage/`:
  * `/opt/slidex/SlideX` (+ `assets/`)
  * `/usr/bin/slidex` symlink wrapper
  * `/usr/share/applications/slidex.desktop`
  * `/usr/share/icons/hicolor/256x256/apps/slidex.png`
  * `/usr/share/doc/slidex/` changelog + copyright
  * `DEBIAN/control`, `postinst`, `prerm`
* Depends: `libxcb-cursor0, libxkbcommon-x11-0, libgl1, libegl1` (Qt 6.5+ X11 requirements) + Recommends `ydotool`.
* Verified with `dpkg-deb --info`, `--contents`, install into a fresh `fakeroot` tree and `dpkg --dry-run`. `desktop-file-validate` must pass.

### macOS `.app` / `.dmg`
* One spec (`build/slidex.spec`) branches on `sys.platform`: macOS gets `COLLECT` (onedir) inside `BUNDLE` so launch does not re-extract the onefile archive to `/var/folders`.
* `Info.plist` carries `CFBundleIdentifier com.slidex.app`, `NSHighResolutionCapable`, `LSMinimumSystemVersion 11.0` and `NSLocalNetworkUsageDescription` (required by Sonoma/Sequoia before sockets may receive LAN traffic).
* `build/build_macos.sh`: venv → tests → PyInstaller → `codesign --deep -s -` (ad-hoc) → DMG with an `/Applications` symlink → packaged `--headless-selftest`.
* `.icns` is generated by `build/make_icon.py` with a minimal PNG-in-ICNS writer (`ic07`–`ic10`), so the icon is reproducible on Linux too.
* The laser overlay needs native AppKit tweaks (`NSWindowCollectionBehaviorCanJoinAllSpaces | FullScreenAuxiliary`, screen-saver level) to appear over Keynote/PowerPoint in their own Space; Qt flags alone cannot express it.
* Keys go through pynput's Quartz backend and require the **Accessibility** permission; the app probes `AXIsProcessTrusted()` via ctypes and shows a banner until it is granted.
* CI: `macos-latest` job (free for public repos) builds, verifies the signature, prints the plist keys and uploads the DMG. Notarization is deferred until a paid Apple Developer account exists.

### Android `.apk`
* `build/make_keystore.sh` generates `build/slidex-release.jks` (keytool) + gitignored `keystore.properties`.
* `app/build.gradle.kts` reads `keystore.properties` if present → signed release; otherwise falls back to `signingConfigs.getByName("debug")` so `assembleRelease` never fails for contributors.
* `build/build_apk.sh` → `./gradlew assembleRelease`, copies to `dist/SlideX-Remote-<version>.apk`, verifies with `apksigner verify --print-certs`.

### iOS scaffold
* `ios/project.yml` (XcodeGen) generates the `SlideX` app + `SlideXTests` scheme; sources live under `ios/SlideX/{Model,Net,UI}` and the app id is `com.slidex.app`.
* `Model/Protocol.swift` is a line-by-line port of `protocol.py`/`Protocol.kt`: pairing URI validation, hello/cmd/ping/bye frames, welcome/auth/ack/pong/state parsing and the 20-byte little-endian motion packet. `Model/Smoothing.swift` ports the gravity-aware axis mapping.
* `Net/HostClient.swift` owns one `NWConnection` at a time, implements the §2.4 timers (hello watchdog 5 s, pong watchdog 6 s, backoff 0.5/1/2/4/5 s, 5 s after `shutdown`, no retry after auth errors) and publishes state for SwiftUI.
* `Net/MotionEngine.swift` (CoreMotion) and `Net/MotionSender.swift` (BSD UDP socket on a serial queue) stream the laser at ~60 Hz; the held laser is suspended while disconnected and re-armed once per reconnect.
* `UI/` provides pairing (QR + manual + paste), the remote (Next/Prev/Start/Black/Exit + laser pad + recenter), settings (sensitivity/deadzone/invert/haptics) and the local-network permission guidance.
* `Info.plist` carries `NSCameraUsageDescription` and `NSLocalNetworkUsageDescription`. The platform limitation is explicit: iOS suspends background apps, so the remote works while visible (unlike the Android foreground service).
* CI: `ios` job on `macos-latest` runs `xcodegen`, a simulator build with `CODE_SIGNING_ALLOWED=NO`, the XCTest suite and uploads `SlideX.app` zipped as `slidex-ios-simulator`.
* No Apple account is needed to compile or unit-test. Installing on a physical device needs a signing team (free Apple ID = 7-day provisioning; TestFlight/App Store needs the $99 program). Documented in `ios/README.md`.

---

## 7. Milestones & exit criteria

| Phase | Deliverable | Exit criteria (verifiable) |
|---|---|---|
| **1** | docs + skeleton | 4 docs complete and consistent, dirs created |
| **2** | Desktop app | `python -m slidex` runs; QR renders & decodes back to the exact URI; `pytest` green (protocol/laser/token/netinfo); fake TCP client drives keys end-to-end; overlay visible/click-through above a fullscreen window on X11; UDP motion moves the dot at 60 fps |
| **3** | Android app | `assembleDebug` succeeds; QR scanner decodes the desktop QR; buttons send correct commands; volume keys map to prev/next in remote screen; gyro stream increments a debug counter shown in UI |
| **4** | Integration | Full loop phone→PC measured; packet loss 0 % over 60 s at 60 Hz; kill PC server → Android shows Disconnected ≤ 6 s → auto-reconnects; hotspot path tested; smoothing/gain tuned; firewall + error recovery documented |
| **5** | Packaging | `.deb` builds and installs on this machine; `.exe` builds in CI (artifact uploaded); signed release `.apk` installs and runs; README complete with setup, Wayland notes, troubleshooting |
| **6** | 1.0.1 hotfix | Windows console flash + overlay freeze fixed and covered by tests; release assets rebuilt |
| **7** | macOS 1.0.2 | `.app`/`.dmg` builds in CI, ad-hoc signature verifies, bundled self-test passes, overlay joins fullscreen Spaces, Accessibility banner appears when untrusted |
| **8** | iOS scaffold (1.0.2 tree) | XcodeGen project builds for the simulator in CI, XCTest suite green, QR/manual pairing and protocol port match the frozen v1 wire format; physical-device install documented (needs a signing team) |

Non-goals for v1: cloud relay, multi-remote simultaneous lasers (architecture allows N clients but laser is single-dot), iOS App Store distribution (the scaffold builds and tests in CI; device installs need Apple signing), presentation-app-specific APIs (we use plain keystrokes), encrypted transport (LAN + token only, documented).
