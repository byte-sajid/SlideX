# SlideX — Task Board

Legend: `[ ]` todo · `[/]` in progress · `[x]` done · `[~]` optional/deferred (not required for v1 ship)
Rule: only one phase is `[/]` at a time. Every completed item gets a line in `MEMORY.md`.

---

## Phase 1 — Repository skeleton & persistent memory

- [x] Create directory layout (`docs/`, `desktop/`, `android/`, `build/`, `assets/`)
- [x] `docs/PLAN.md` — architecture, stack, dirs, security, packaging, milestones
- [x] `docs/PROTOCOL.md` — pairing URI, TCP NDJSON schema, UDP binary layout, error codes, config, discovery
- [x] `docs/TASKS.md` — this file
- [x] `docs/MEMORY.md` — session log + decisions + resume point
- [x] `.gitignore` (venv, `__pycache__`, `.gradle`, `build/` staging, `*.jks`, `keystore.properties`, `local.properties`, `dist/`)
- [x] `desktop/requirements.txt` pinned
- [x] Review checkpoint with user (defaults confirmed: straight-through phases, ML Kit bundled, self-signed keystore, CI exe + Wine script)

## Phase 2 — Desktop app (Python / PyQt6) `[x]`

### 2.1 Foundation
- [x] `slidex/config.py` — `Config` dataclass, JSON load/save, XDG paths, validation + defaults
- [x] `slidex/logging_setup.py` — file (rotating) + console logging, `SLIDEX_LOG` env override
- [x] `slidex/net/protocol.py` — version, action enums, line framing helpers, `MotionPacket` pack/unpack, pairing URI parse/build, token alphabet + generator
- [x] `slidex/net/netinfo.py` — enumerate IPv4, rank (hotspot 192.168.43/42/137, 172.20.10, 10.x, default-route iface), display name, change polling
- [x] `slidex/core/session.py` — token lifecycle, fail counters, ban list (LRU 256), client registry
- [x] `slidex/input/backend.py` — ABC + platform/Wayland detection + `NullBackend` (reports `injection_unavailable`)
- [x] `slidex/input/pynput_backend.py` — key mapping, press/release, error wrapping, thread-safe
- [x] `slidex/input/external_backend.py` — `ydotool` (evdev codes) and `wtype` backends, availability probe, subprocess timeouts
- [x] `desktop/tests/test_protocol.py` — framing, URI round-trip, bad URIs, packet pack/unpack, token charset
- [x] `desktop/tests/test_laser.py` — deadzone/low-pass/clamp/integration math, sequence dedupe
- [x] `desktop/tests/test_netinfo.py` — ranking with mocked interfaces
- [x] `desktop/tests/test_session.py` — auth rate limit + ban expiry (fake clock)

### 2.2 Networking
- [x] `net/tcpserver.py` — accept loop, 5 s hello deadline, `welcome`, ping/pong, idle kick 15 s, per-client send lock, `shutdown` broadcast, graceful stop, per-client IP registry
- [x] `net/udpserver.py` — 20-byte validation (§3.2 order), token compare, seq dedupe, dt-free integration, CENTER flag, metrics counters, auto-hide timeout
- [x] Rate limiting: 30 cmd/s, auth 3/10 s → 60 s ban
- [x] `net/discovery.py` — optional beacon broadcaster (default off)
- [x] `desktop/tests/test_tcp_e2e.py` — real sockets on ephemeral ports: hello→welcome, bad token→banned, cmd→fake backend pressed keys, ping/pong timing, oversized frame closed
- [x] `desktop/tests/test_udp_e2e.py` — real UDP: valid motion moves target, wrong token ignored, unauthenticated IP ignored, seq dupe dropped

### 2.3 Laser core
- [x] `core/laser.py` — `LaserState` (thread-safe), target/render positions, center, clamp to screen union, auto-hide, gain/invert, smoothing coefficient
- [x] `ui/laser_overlay.py` — frameless/topmost/`WindowTransparentForInput`/translucent, union-of-screens geometry, 60 fps QTimer, dirty-rect partial repaint, radial-gradient glow dot, multi-monitor `screenAdded/Removed` re-layout
- [x] Manual smoke test: overlay above a maximized window on X11; clicks pass through; `Esc` hides (verify via xdotool/`wmctrl` + screenshot)

### 2.4 UI
- [x] `ui/qr.py` — QR generation (EC M, box 8, white quiet zone), `QPixmap` render, PNG export
- [x] `ui/styles.py` — dark palette, typography, status colors
- [x] `ui/main_window.py` — IP dropdown (auto refresh 3 s), ports, large QR, token (masked/reveal/copy/regenerate), status card (connected device name, backend, packets/s), quick action buttons (Test Next, Test Black), firewall hint, "Open overlay test" button
- [x] `ui/tray.py` — icon, show/hide, "Regenerate token", "Quit"; window close → minimize to tray (with one-time tooltip)
- [x] `app.py` — wire services, single-instance guard (bind failure → message box), clean shutdown (`Esc` safety on quit, sockets closed, threads joined with timeout)
- [x] `__main__.py` — `--port`, `--udp-port`, `--log-level`, `--no-tray`, `--headless-selftest` flags
- [x] Keyboard fallback UX: visible banner + tray warning when backend unavailable (Wayland)
- [x] `desktop/run_dev.sh` + venv bootstrap in README

### 2.5 Desktop self-check

> **Phase 2 complete (2026-12-15).** 82 pytest cases, `--headless-selftest` (14 checks), GUI e2e (keys, dot, QR, click-through) all verified on this machine. Notes: `pynput` is a runtime requirement for injection (install via requirements.txt); ruff config lives in `desktop/pyproject.toml`.
- [x] `python -m slidex --headless-selftest` exits 0 (protocol, sockets on loopback, backend probe) so CI can test without a display
- [x] `pytest -q` green; `ruff check` (or `python -m compileall`) clean
- [x] Manual: run app, scan QR from phone camera app → URI correct; run fake client script → keys land in a text editor

## Phase 3 — Android app (Kotlin / Compose) `[x]`

> **Phase 3 complete (2026-12-15).** 24 JVM unit tests + 1 instrumented ML Kit decode test (emulator, android-34). Verified live against the desktop on a real TCP/UDP session: auth, Next/Prev from buttons *and* volume keys, F5 / B / Esc injection, press-and-hold laser (gyro UDP frames, dot follows, release hides), ongoing notification with working Prev/Next actions while backgrounded, kill desktop → Disconnected → auto-reconnect on restart. Camera/QR capture itself still needs a physical phone (emulator has no real lens); decode + URI parsing are covered by the instrumented test.

### 3.1 Gradle project
- [x] `settings.gradle.kts`, root `build.gradle.kts` (AGP 8.5.x, Kotlin 1.9.24), `gradle.properties`, `local.properties` (gitignored, SDK path), wrapper 8.7 (`gradle-wrapper.jar` + properties)
- [x] `app/build.gradle.kts` — compileSdk 34, minSdk 26, targetSdk 34, Compose BOM, CameraX, ML Kit bundled barcode, signing from `keystore.properties` with debug fallback, `buildConfig` flags
- [x] `AndroidManifest.xml` — `INTERNET`, `CAMERA`, `VIBRATE`, `ACCESS_NETWORK_STATE`, `usesCleartextTraffic=true` (LAN TCP), camera feature optional, single activity, screenOrientation portrait, `android:keepScreenOn` handled in code
- [x] Theme: pure black `#000000`, high-contrast red accent, large touch targets (≥ 96 dp), no dynamic color
- [x] App icon (adaptive, generated mipmaps)

### 3.2 Protocol + transport
- [x] `net/Protocol.kt` — constants, URI parser (same rules as §1), action enum, JSON encode/decode helpers (org.json), 20-byte UDP packet builder
- [x] `net/PairedHost.kt` — data class + `SharedPreferences` persistence (host, ports, token, lastConnected); corrupt entries are dropped, settings clamped
- [x] `net/TcpClient.kt` — connect w/ timeout, LF-framed read loop on IO dispatcher, `ConnState` callbacks, `sendCmd`, heartbeat coroutine, 6 s pong watchdog, `bad_token` → RePair, clean close; `Shutdown` + `bye` (backoff lives in `ConnectionManager`)
- [x] `net/UdpMotionSender.kt` — DatagramSocket, send(seq, dx, dy, flags), counter + error stats
- [x] `net/ConnectionManager.kt` — singleton wiring TCP+UDP+gyro, exposes `RemoteUiState` (connection, laser, backend, settings, notice), command API, lifecycle-aware start/stop
- [x] `net/NetworkMonitor.kt` — `ConnectivityManager` callback → immediate reconnect on LAN restore

### 3.3 Gyroscope
- [x] `sensor/GyroStreamer.kt` — sensor registration (uncalibrated preferred, calibrated fallback, bias-subtracted), timestamp-based dt, deadzone → EMA → integrate → 16 ms flush, sensitivity/invert params, start/stop, no-op if sensor missing
- [x] `sensor/Smoothing.kt` — pure functions (unit-testable): `applyDeadzone`, `ema`, `gyroToScreen`, `integrate`, `dtSeconds`
- [x] Unit tests: deadzone boundary, EMA converges, integration math, invert flags, dt spike clamp (dt > 100 ms ignored)

### 3.4 UI
- [x] `MainActivity.kt` — permission flow (camera + notifications), navigation (pair → remote), keep-screen-on while connected, volume-key interception via `onKeyDown` (consume only when remote visible), vibration haptics
- [x] `scan/QrAnalyzer.kt` — ML Kit `BarcodeScanning` ImageAnalysis analyzer, backpressure strategy KEEP_ONLY_LATEST, parse via `Protocol.parseUri`
- [x] `scan/QrScannerScreen.kt` — CameraX preview + overlay frame + scrimmed instructions + torch toggle + permission states ("enter manually" lives in the pairing screen, one tap away)
- [x] `ui/PairingScreen.kt` — recent hosts list, manual form (IP / tcp / udp / token) with validation + inline errors
- [ ] "Find on network" discovery listener — optional, not implemented (QR scan + manual entry cover pairing)
- [x] `ui/RemoteScreen.kt` — status pill (Connected/Connecting/Disconnected + latency), big Prev/Next, Start/Exit/Black row (with confirm for Exit), LASER pad (press-and-hold, `pointerInput` awaitPointerEvent), reconnect banner
- [x] `ui/SettingsSheet.kt` — sensitivity slider (0.25–3.0), deadzone slider, invert X/Y, haptics toggle, reconnect, disconnect, forget host
- [x] Vibration: 10 ms on command, 20 ms on laser press/release (respect settings)
- [x] Error surfaces: token rejected, injection unavailable (desktop has no backend), network lost, no-gyro notice
- [x] `RemoteService.kt` — foreground service (`connectedDevice`) with ongoing notification, Prev / Next / Disconnect actions, updates on state change

### 3.5 Android verification
- [x] `./gradlew assembleDebug` succeeds from clean (`--offline` after first warm-up if possible)
- [x] `apksigner verify` on release build; `aapt dump badging` shows expected permissions/SDK levels — release is debug-signed until `make_keystore.sh` runs in Phase 5 (re-verified then)
- [x] Install on device/emulator (`adb install`), manual checklist: pair (manual entry + QR decode test), press Next (PC log shows injected Right), tap LASER on (dot follows the gyro in every grip), tap again (dot hides), volume keys move slides, kill desktop → Disconnected → restart → auto-reconnect, notification actions work in background


## Phase 4 — Integration, tuning, resilience

- [x] End-to-end loop validated on a physical phone (no synthetic remote): real gyro → UDP → desktop dot at 47–50 packets/s, apply→paint ~8 ms
- [x] Measure: UDP rate achieved, dot latency (phone motion → visible move), packet loss at 60 Hz over 60 s (target 0 %) — 50/s sustained, 7.9 ms average apply→paint, 0 dropped packets over a 60 s window
- [x] Tune defaults: gain 900 px/rad, deadzone 0.035, α 0.35, render lerp 0.45 (document actual measured feel) — kept after hardware testing; full-deflection sweep ≈ 1.3 turns of the wrist
- [x] Axis mapping verified on hardware: `|dx|` and `|dy|` both nonzero, dot moved ~700 px horizontally and ~220 px vertically between two screenshots 1.2 s apart; upright/flat/tilted grips unit-tested via gravity-derived up vector, `invert_x/y` remains the escape hatch for mirrored sensors
- [x] Hotspot path: AP-subnet ranking (192.168.42/43/44/49, 172.20.10, 10.42.0, 192.168.137) beats the default route, virtual interfaces penalised; covered by unit tests. Physical hotspot not exercised on this machine (documented procedure in README troubleshooting)
- [x] Firewall handling: Windows firewall auto-rule attempt (elevated) or documented `netsh` commands; Linux `ufw` hint when bind is local-only — hints surfaced in `--diagnose`, the local-bind warning banner and the README
- [x] Failure recovery: kill/restart desktop mid-session, Wi-Fi drop, IP change (DHCP) → desktop detects new IP, shows "IP changed — rescan QR", keeps server alive; Android reconnect backoff; `adb shell` network toggle — desktop restart → automatic reconnect within one backoff step (verified on hardware); network-change + local-bind warnings in the GUI; Wi-Fi loss handled by NetworkMonitor + capped backoff (0.5/1/2/4/5 s)
- [x] Safety: quit while laser active hides overlay; disconnect while holding laser hides dot; black screen never leaves user stranded (Esc on quit)
- [x] Performance: overlay idle CPU ≈ 0 % (no repaint when no motion), 60 fps motion CPU < 10 % on 1080p — 0.6 % idle / 2.7 % at full motion, RSS 121 MB
- [x] Long-run soak: 10 min session, no memory growth (`tracemalloc` spot check), no thread leaks — RSS 122→124 MB during warm-up then flat, thread count constant while connected (14), back to 9 when idle, 0 dropped packets
- [x] Logging/diagnostics: `slidex --diagnose` prints interfaces, ports, bind result, backend, firewall hints — also when the ports are already in use

## Phase 5 — Packaging, scripts, docs

- [x] `build/make_icon.py` — deterministic laser-dot icon → `assets/slidex.png` (512), desktop 256 px PNG + `.ico` (16–256), Android mipmaps (48–192)
- [x] `build/slidex.spec` — onefile, windowed, icon, pynput hidden imports, unused Qt modules excluded; `SPECPATH`-relative so Windows and Linux share one spec
- [x] `build/build_exe.ps1` (+ `build_windows.bat`) — venv, deps, icon, pytest, pyinstaller, packaged `--headless-selftest` smoke, Inno Setup when installed
- [x] `build/build_exe_wine.sh` — best-effort local cross-build (documented as not primary; requires Wine + Windows Python)
- [x] `build/windows/slidex.iss` — per-user install, shortcuts, uninstall, firewall rules (TCP 8765 / UDP 8766), icon, x64 + Windows 10+
- [x] `build/build_deb.sh` — venv-safe, staging tree, `dpkg-deb --build`, reproducible metadata, correct perms, outputs `dist/slidex_<ver>_amd64.deb`
- [x] `build/linux/control` + `postinst` (desktop db/icon cache) + `prerm` + `slidex.desktop` + `copyright`
- [x] `build/make_keystore.sh` + `keystore.properties.example` + `.gitignore` entries (`*.jks`, `keystore.properties`)
- [x] `build/build_apk.sh` — assembleRelease, copies to `dist/`, `apksigner verify` (auto-detects a JDK 17 with jlink and the SDK build-tools)
- [x] `.github/workflows/build.yml` — ubuntu (ruff + pytest + selftest + deb), windows (pytest + exe + Inno), android (unit tests + debug/release APK, optional secret signing), tag-triggered release
- [x] Verify `.deb` payload (extracted with `dpkg-deb -x`, binary runs `--version` and `--headless-selftest` 13/13); the machine has no passwordless sudo, so `apt install` itself is left to the user
- [x] Verify Windows exe + installer under Wine: `dist/SlideX.exe` (PE32+, 30 MB) and `dist/SlideX-1.0.0-setup.exe` (32 MB) both build; the installer was run with `/VERYSILENT /CURRENTUSER /TASKS="desktopicon"` and produced `%LOCALAPPDATA%\Programs\SlideX`, a Desktop shortcut and a Start Menu shortcut. Note: running the Qt exe itself inside Wine fails on `QtCore` DLL load (plain Wine Python + PyQt6 fails identically), so runtime validation is left to the native `windows-latest` CI job / a real Windows machine
- [x] `README.md` — features, quick start, build matrix, Wayland/ydotool setup, firewall, hotspot, troubleshooting table, security notes, license
- [x] Final docs sync: PLAN/PROTOCOL/TASKS/MEMORY reflect shipped state; version 1.0.0 everywhere
- [x] Production APK installed on the real phone (`com.slidex.app`) and re-validated: authenticated to the desktop, NEXT injected, laser toggled on/off, foreground notification with Prev/Next/Disconnect

---

## Phase 6 — 1.0.1 hotfix (Windows laser freeze + console flash)

- [x] Root cause: `MainWindow` refreshed the interface list on the **GUI thread** every 3 s; on Windows that shells out to `ipconfig`, which allocates a console window (black terminal flashing) and blocks painting until it returns — the 60 fps laser overlay visibly froze. The bundled build had no `psutil`, so the shell-out happened on every scan.
- [x] `netinfo._run_quiet()` runs every helper with `CREATE_NO_WINDOW` + hidden `STARTUPINFO` on Windows, so `ipconfig` can never open a console again
- [x] Interface enumeration moved to a daemon worker thread (`MainWindow._scan_interfaces`) and applied through a queued `interfaces_ready` signal; the overlay timer keeps running regardless of network-scan latency
- [x] `psutil` is now a runtime dependency and a PyInstaller hidden import; Windows only falls back to `ipconfig` when psutil finds no interface (Linux still uses `ip`, with `ifconfig` as fallback)
- [x] Regression tests: hidden-console flags, psutil-first ordering, ipconfig fallback, missing-helper resilience — desktop suite now 105 tests, `ruff` clean
- [x] Version bump to 1.0.1 (desktop + Android `versionCode 2`), README/PROTOCOL/PLAN and Inno default updated, banner regenerated

---

## Phase 7 — 1.0.2 macOS support

- [x] `pynput_backend.py`: the `DISPLAY` guard was Linux-only, so macOS always reported "no DISPLAY" and never pressed a key — now gated to `sys.platform.startswith("linux")`, with `session_display_error()` as the tested seam
- [x] `available_backends()` lists `pynput` on darwin; backend detail reads `pynput (Quartz CGEvent)`
- [x] Config, token and log live in `~/Library/Application Support/SlideX` on macOS (XDG path unchanged on Linux, `%APPDATA%` on Windows)
- [x] `ui/macos_window.py`: `NSWindowCollectionBehaviorCanJoinAllSpaces | FullScreenAuxiliary | Stationary | IgnoresCycle` + screen-saver level + `setHidesOnDeactivate_(False)`, re-applied on every show; no-op (and tested) elsewhere
- [x] `ui/permissions.py`: `AXIsProcessTrusted()` via ctypes (no new dependency) + deep link to the Accessibility pane; macOS-only banner in the pairing window with **Open settings** / **Dismiss**, polled every 2 s and hidden automatically once granted
- [x] `build/make_icon.py` writes `desktop/slidex/assets/slidex.icns` (`ic07`–`ic10`, PNG payloads) on any platform; committed and validated by a test
- [x] `build/slidex.spec`: darwin hidden imports (`pynput.keyboard._darwin`, `pynput.mouse._darwin`, `pynput._util.darwin`), onedir `COLLECT` inside `BUNDLE`, `Info.plist` with version read from `__init__`, local-network usage string, min macOS 11
- [x] `build/build_macos.sh`: venv, tests, PyInstaller, ad-hoc `codesign --deep`, DMG with `/Applications` symlink, packaged `--headless-selftest`, SHA-256 printed
- [x] CI `macos` job on `macos-latest`: ruff + pytest + source self-test, builds, verifies signature and plist keys, uploads the DMG; `release` now needs `[linux, windows, macos, android]`
- [x] Tests: `test_platform.py` (config dir per platform, backend detail, DISPLAY gating, darwin backend listing, ICNS structure) and `test_macos.py` (permission probe true/false/unavailable, overlay no-op off macOS) — desktop suite 118 tests, ruff clean
- [x] Version 1.0.2 everywhere (desktop, Android `versionCode 3`, Inno default, README artifact names, PROTOCOL examples); README gains macOS download/install/build/backend/troubleshooting/privacy sections
- [x] Release `v1.0.2` published (tag run `50725423309`): 7 assets including `SlideX-1.0.2.dmg`; `.deb` selftest 13/13 and APK certificate/version re-verified from the downloads

---

## Phase 8 — iOS scaffold (shipped in the 1.0.2 tree)

- [x] `ios/` SwiftUI app generated by XcodeGen (`project.yml`), protocol port of `Protocol.kt` (`Model/Protocol.swift`) plus the gravity-aware smoothing math
- [x] Pairing (AVFoundation QR + paste + manual), TCP client with hello/pong watchdogs and 0.5/1/2/4/5 s backoff, remote screen, CoreMotion laser over UDP (CENTER on start, re-arm once per reconnect)
- [x] `Info.plist`: `NSCameraUsageDescription`, `NSLocalNetworkUsageDescription`; "works while visible" limitation documented in `ios/README.md`
- [x] CI `ios` job on `macos-latest`: `xcodegen` + simulator build (`CODE_SIGNING_ALLOWED=NO`) + XCTest suite + `slidex-ios-simulator` artifact; full builder output is teed so compiler errors are visible
- [x] Run `50724348529`: all five jobs green (Linux, Windows, macOS, iOS, Android)
- [ ] Physical-device install: needs a signing team (free Apple ID = 7-day provisioning; TestFlight/App Store = $99 program) — deferred, documented, no Apple account required to build/test

---

## Backlog (explicitly out of v1)
- [~] Bluetooth HID fallback (no Wi-Fi)
- [x] macOS build — shipped in 1.0.2 (ad-hoc signed; notarization needs a paid account)
- [ ] Presentation Pack 1.1.0 — laser screen picker, appearance UI, timer, custom keys, device discovery
- [~] Multi-remote sessions with per-client colored dots
- [~] TLS/PSK encryption of the control channel
- [~] Presenter notes / timer / gesture (swipe) controls
- [~] Auto-discovery pairing without typing the token
