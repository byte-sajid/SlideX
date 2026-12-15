# SlideBeam — Task Board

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
- [x] `slidebeam/config.py` — `Config` dataclass, JSON load/save, XDG paths, validation + defaults
- [x] `slidebeam/logging_setup.py` — file (rotating) + console logging, `SLIDEBEAM_LOG` env override
- [x] `slidebeam/net/protocol.py` — version, action enums, line framing helpers, `MotionPacket` pack/unpack, pairing URI parse/build, token alphabet + generator
- [x] `slidebeam/net/netinfo.py` — enumerate IPv4, rank (hotspot 192.168.43/42/137, 172.20.10, 10.x, default-route iface), display name, change polling
- [x] `slidebeam/core/session.py` — token lifecycle, fail counters, ban list (LRU 256), client registry
- [x] `slidebeam/input/backend.py` — ABC + platform/Wayland detection + `NullBackend` (reports `injection_unavailable`)
- [x] `slidebeam/input/pynput_backend.py` — key mapping, press/release, error wrapping, thread-safe
- [x] `slidebeam/input/external_backend.py` — `ydotool` (evdev codes) and `wtype` backends, availability probe, subprocess timeouts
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
- [x] `python -m slidebeam --headless-selftest` exits 0 (protocol, sockets on loopback, backend probe) so CI can test without a display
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
- [x] Install on device/emulator (`adb install`), manual checklist: pair (manual entry + QR decode test), press Next (PC log shows injected Right), hold LASER (dot moves with gyro), release (dot hides), volume keys move slides, kill desktop → Disconnected → restart → auto-reconnect, notification actions work in background


## Phase 4 — Integration, tuning, resilience

- [ ] End-to-end loop test script (`desktop/tools/fake_remote.py`): drives 60 Hz motion + commands for N seconds, prints achieved rate/latency
- [ ] Measure: UDP rate achieved, dot latency (phone motion → visible move), packet loss at 60 Hz over 60 s (target 0 %)
- [ ] Tune defaults: gain 900 px/rad, deadzone 0.035, α 0.35, render lerp 0.45 (document actual measured feel)
- [ ] Axis sign verification matrix for: Pixel-class phone portrait, tablet landscape, cheap OEM sensor (`invert_x/y` covers)
- [ ] Hotspot path: PC on phone hotspot → QR shows hotspot IP → connect works; AP clients get ranked first
- [ ] Firewall handling: Windows firewall auto-rule attempt (elevated) or documented `netsh` commands; Linux `ufw` hint when bind is local-only
- [ ] Failure recovery: kill/restart desktop mid-session, Wi-Fi drop, IP change (DHCP) → desktop detects new IP, shows "IP changed — rescan QR", keeps server alive; Android reconnect backoff; `adb shell` network toggle
- [ ] Safety: quit while laser active hides overlay; disconnect while holding laser hides dot; black screen never leaves user stranded (Esc on quit)
- [ ] Performance: overlay idle CPU ≈ 0 % (no repaint when no motion), 60 fps motion CPU < 10 % on 1080p
- [ ] Long-run soak: 10 min session, no memory growth (`tracemalloc` spot check), no thread leaks
- [ ] Logging/diagnostics: `slidebeam --diagnose` prints interfaces, ports, bind result, backend, firewall hints

## Phase 5 — Packaging, scripts, docs

- [ ] `build/make_icon.py` — deterministic laser-dot icon → `assets/slidebeam.png` (256), `.ico` (16–256), Android mipmaps
- [ ] `build/slidebeam.spec` — onefile, windowed, icon, hidden imports, `exclude` unused Qt modules to shrink size
- [ ] `build/build_exe.ps1` (+ `build_windows.bat`) — venv, deps, pyinstaller, output `dist/SlideBeam.exe`, smoke `--headless-selftest`
- [ ] `build/build_exe_wine.sh` — best-effort local cross-build (documented as not primary)
- [ ] `build/windows/slidebeam.iss` — Inno Setup: per-user install, shortcuts, uninstall, firewall rules, icon
- [ ] `build/build_deb.sh` — venv-safe, staging tree, `dpkg-deb --build`, reproducible metadata, `lintian`-friendly perms, outputs `dist/slidebeam_<ver>_amd64.deb`
- [ ] `build/linux/control` + `postinst` (update desktop db/icon cache) + `prerm` + `slidebeam.desktop` + `copyright`
- [ ] `build/make_keystore.sh` + `keystore.properties.example` + `.gitignore` entries
- [ ] `build/build_apk.sh` — assembleRelease, copy to `dist/`, `apksigner verify`
- [ ] `build/.github/workflows/build.yml` — matrix: ubuntu (deb + pytest), windows (exe), android (apk release w/ debug fallback); upload artifacts
- [ ] Verify `.deb` installs (`sudo apt install ./dist/*.deb`), launcher entry works, icon appears, uninstall clean
- [ ] Verify `.exe` artifact from CI is present, spec loads under Windows path semantics (no hardcoded POSIX paths)
- [ ] `README.md` — features, quick start, build matrix, Wayland/ydotool setup, firewall, hotspot, troubleshooting table, security notes, license
- [ ] Final docs sync: PLAN/PROTOCOL/TASKS/MEMORY reflect shipped state; version 1.0.0 everywhere

---

## Backlog (explicitly out of v1)
- [~] Bluetooth HID fallback (no Wi-Fi)
- [~] macOS build
- [~] Multi-remote sessions with per-client colored dots
- [~] TLS/PSK encryption of the control channel
- [~] Presenter notes / timer / gesture (swipe) controls
- [~] Auto-discovery pairing without typing the token
