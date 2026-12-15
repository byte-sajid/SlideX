# SlideBeam — Session Memory

Append-only log. Newest session at the top. Read this + `TASKS.md` at the start of every session; append here after every completed task block.

---

## Session 003 — 2026-12-15 — Phase 3 complete (Android app)

### Built
- `android/`: Gradle 8.7 / AGP 8.5.2 / Kotlin 1.9.24 project, package `com.slidebeam.app`, minSdk 26 / targetSdk 34, Compose (BOM 2024.10.01), CameraX 1.3.4, ML Kit bundled barcode 17.3.0, org.json frames, `java.net` sockets + coroutines.
- `net/`: `Protocol.kt` (URI/token/IPv4 rules, `Action`, server-message parser, 20-byte motion codec), `PairedHost.kt` (+ `PairedHostStore`, `AppSettings`), `TcpClient.kt` (LF-framed read loop, heartbeat 2 s, 6 s pong watchdog, hello timeout), `UdpMotionSender.kt`, `ConnectionManager.kt` (singleton, `RemoteUiState`, backoff 0.5/1/2/4/5 s, laser hold/recenter/restore, notices), `NetworkMonitor.kt`.
- `sensor/`: `Smoothing.kt` (pure: deadzone, EMA, `gyroToScreen`, integration, dt clamp), `GyroStreamer.kt` (uncalibrated preferred, bias-subtracted, 16 ms flush).
- `scan/`: `QrAnalyzer.kt` (ML Kit, KEEP_ONLY_LATEST, debounce), `QrScannerScreen.kt` (CameraX preview, scrim + translucent instruction card, torch, permission states).
- `ui/`: `theme/Theme.kt` (pure black + red, Material3 typography), `PairingScreen.kt` (recents, manual form with inline validation), `RemoteScreen.kt` (status, Prev/Next/Start/Black/Exit with confirm, hold-to-aim pad, banners), `SettingsSheet.kt` (sensitivity, deadzone, invert, haptics, session info, reconnect/disconnect/forget).
- `RemoteService.kt` foreground service (`connectedDevice`) with ongoing notification (Prev / Next / Disconnect), `MainActivity.kt` (permissions, pair↔remote nav, volume keys, haptics), `util/Haptics.kt`, `ic_stat_slidebeam.xml`.
- Tests: `ProtocolTest` (14), `SmoothingTest` (6), `PairedHostTest` (4) = 24 JVM cases; `QrDecodeTest` instrumented (bundled ML Kit decodes a real QR asset).

### Verification (emulator `slidebeam34`, android-34 x86_64, headless)
| Check | Result |
|---|---|
| `./gradlew :app:testDebugUnitTest` | 24 passed |
| `:app:connectedDebugAndroidTest` | 1 passed — QR decoded in 151 ms, URI parsed |
| `:app:assembleDebug` / `:app:assembleRelease` | both succeed (release debug-signed until Phase 5 keystore) |
| `apksigner verify` + `aapt dump badging` | v1/v2 signatures valid; minSdk 26, targetSdk 34; camera/gyro optional features; all 8 permissions present |
| Live TCP session vs desktop (10.0.2.2) | `authenticated as session …`, RTT 1–2 ms |
| Commands | Next/Prev from buttons **and** volume keys → `pynput sent right/left` on the PC; F5, B, Esc all injected |
| Laser | hold pad → UDP motion applied on desktop (`Motion: 2 applied · 3 received · laser ON`), red dot visible on screen; release → dot hidden |
| Background | Home + notification shade: 3 actions, Prev/Next tapped → keys injected while activity stopped |
| Resilience | `kill -9` desktop → banner "Desktop not reachable — is SlideBeam running?" + disabled controls; desktop restart → auto-reconnect in ~1 s |
| QR asset | 396×396 PNG generated from the pairing URI decodes exactly (also covered by cv2 on the desktop QR) |

### Bugs found and fixed this session
1. **`buildList` + `let(::add)` inference** in `PairedHostStore.hosts()` produced `Nothing` element type; rewritten with explicit `List<PairedHost>` and `continue` loops.
2. **Composable lambda in a `val`** (`val banner: (@Composable () -> Unit)? = when …`) is not callable from a composable scope → `@Composable invocations can only happen …`. Rewritten as a plain `when` that emits banners directly.
3. **Emulator tap coordinates** are device px (1080×2400) while screenshots render at 900×2000; drives were landing in the wrong fields. Recipe: `uiautomator dump` bounds are device px → tap those centers.
4. **Scanner legibility**: white text over a bright camera feed was unreadable; added a vertical scrim plus a translucent rounded card behind the instructions and a pill behind "Torch on".
5. **Stored "desktop name" was the phone model** (QR path passed `Build.MODEL`); removed — paired hosts now show "Desktop" + address, and the phone model still reaches the PC in the `hello` frame.
6. **Stale countdown** in the disconnect banner ("retry in 4s" froze); banner now shows the reason + "Retry now" only.

### Decisions confirmed by measurements
- `connectedDebugAndroidTest` uninstalls the app afterwards → it clears pairing state; re-pair before continuing manual checks, or run it last.
- Gradle **requires** `JAVA_HOME=/home/sajid/.jdks/jdk-17.0.21.1+2`; the system JDK 21 JRE lacks `jlink` and breaks `compileDebugJavaWithJavac`. Not committed to `gradle.properties` (machine-specific).
- Emulator camera is a synthetic test pattern → real QR capture still needs a physical phone; decode path is covered by the instrumented ML Kit test.
- Bundled ML Kit ships `libbarhopper_v3.so` for `arm64-v8a` and `x86_64` → works without Play Services and on the emulator.

### Next step to resume
**Phase 4**: `desktop/tools/fake_remote.py` soak/latency script, measured 60 Hz packet loss + overlay CPU, default tuning (gain 900, deadzone 0.035, α 0.35, lerp 0.45), axis-sign matrix, hotspot path, failure recovery, long-run soak; then Phase 5 packaging (spec, deb, iss, keystore, release APK script, GH Actions, README).

---

## Session 002 — 2026-12-15 — Phase 2 complete (desktop app)

### Built
- `desktop/slidebeam/`: `config.py` (XDG paths, tolerant JSON load), `logging_setup.py`, `net/{protocol,netinfo,tcpserver,udpserver,discovery}.py`, `core/{laser,session,controller}.py`, `input/{backend,pynput_backend,external}.py`, `ui/{qr,icons,styles,laser_overlay,main_window,tray}.py`, `app.py`, `selftest.py`, `__main__.py`.
- `desktop/tests/`: 82 cases — protocol/URI/packet, laser math, auth limiter/registry, interface ranking, real-socket TCP + UDP e2e.
- `desktop/pyproject.toml` (ruff + pytest config), `requirements*.txt`, `run_dev.sh`.

### Verification (all on this machine, X11 :0.0)
| Check | Result |
|---|---|
| `pytest` | 82 passed |
| `ruff check slidebeam tests` | clean |
| `python -m slidebeam --headless-selftest` | 14/14 checks, exit 0 |
| Real GUI + fake phone over TCP/UDP | keys injected: Right, Left, F5, b, Escape |
| Laser dot | 113 red px at expected point when ON, 1 when OFF (dot renders and hides) |
| QR content | rendered 333×333 pixmap decodes to the exact pairing URI (cv2) |
| Click-through | overlay maps full-screen above everything; synthetic click still reaches the window beneath; focus never moves |
| Tray | starts without errors; `--diagnose` JSON correct |

### Bugs found and fixed this session
1. **Interleaved `state` pushes**: controller broadcasts `state` right after authenticate; the self-test and any client must read-until-type instead of assuming the next frame is `ack`. Added `recv_until()` in selftest; Android client must tolerate async pushes (already specified in PROTOCOL §2).
2. **QR rescaling**: forcing the pixmap to exactly N px produced uneven module widths (296→300 NEAREST). Now the QR is emitted at whole-module size (333 px for size 340) — decodes reliably.
3. **QCoreApplication garbage collection**: `QCoreApplication.instance() or QCoreApplication([])` without a retained reference let Python free the object, so queued signals stopped being delivered (selftest command dispatch silently failed). Fixed with a module-level `_qapp` + `_ensure_qapp()`.
4. **Duplicate warning text** ("Keyboard injection unavailable — Keyboard injection unavailable: …") and duplicated window title (`… — SlideBeam` suffix from `setApplicationDisplayName`).
5. **`core/session.py` relative import** was `from .net.protocol`, should be `from ..net.protocol`.

### Decisions confirmed by measurements
- Overlay `WindowTransparentForInput` works on X11/KDE: clicks pass through, no focus steal; `raise_()` every 1 s keeps it above fullscreen apps.
- Render loop (`tick()` at 60 fps, lerp 0.45) hides packet jitter without visible lag; UDP integration is loss-tolerant as designed.
- Default dot increased to core 7 px / glow 30 px for projector visibility.
- Wayland has no `ydotool`/`wtype` on this box, and the fallback path is exercised only by unit-level probes; real Wayland validation is deferred to Phase 4 (documented limitation).

### Next step to resume
**Phase 3.1**: scaffold the Gradle project in `/android` (wrapper 8.7, AGP 8.5.2, Kotlin 1.9.24, Compose BOM), then implement `net/Protocol.kt` against PROTOCOL.md, then TCP/UDP transport, gyroscope streamer, and the Compose screens.

---

## Session 001 — 2026-12-15 — Phase 1 bootstrap

### Goal
Freeze architecture and protocol before any implementation; create persistent memory; ask the user to confirm defaults.

### Environment facts (verified on this machine)
| Item | Value |
|---|---|
| Workspace | `/home/sajid/Desktop/SlideX` (git repo initialized, no commits yet) |
| OS / session | Linux, `XDG_SESSION_TYPE=x11`, `DISPLAY=:0.0`, root window 1920×1080, depth 24 |
| Python | 3.14.8 (`/usr/bin/python3`), PyQt6 6.11.0 / Qt 6.11.2 present, `qrcode` present, **`pynput` NOT installed**, PyInstaller 6.22.2 present |
| Tooling | JDK 21, Android SDK `/home/sajid/Android/Sdk` (platform 34, build-tools 34.0.0), Gradle 8.7 dist cached in `~/.gradle/wrapper/dists`, `wine` + `dpkg-deb` + `fakeroot` + `desktop-file-validate` present, `ydotool`/`wtype` absent |
| Network | Internet reachable (`dl.google.com` Maven + Maven Central HTTP 200) → Gradle deps fetchable |
| X11 test capability | Real display available → overlay can be smoke-tested here with screenshots |

### Decisions made (with rationale)

1. **Protocol files frozen before code.** `PROTOCOL.md` defines the pairing URI grammar, TCP NDJSON schema, 20-byte UDP struct, error codes, timers, and config file. Both implementations must be written against it; changes require doc+code+test in one commit.
2. **Commands on TCP, motion on UDP.** Commands are rare and must not be lost; motion is high-rate and loss-tolerant.
3. **UDP carries *integrated angular displacement* in radians, not pixel deltas.** Loss of one packet costs only that packet's displacement (no drift, no rubber-banding); desktop converts radians → pixels with a single gain (900 px/rad default). This also keeps the phone resolution-independent.
4. **Token = 31-char alphabet, 6 chars** (`23456789ABCDEFGHJKMNPQRSTUVWXYZ`, excludes `0/O/1/I/L`) → 31⁶ ≈ 8.9×10⁸. Corrected an early draft claim of "32 chars / 1.07 B" (verified by counting: 8 digits + 23 letters = 31).
5. **UDP authorization is two-factor:** valid token **and** source IP must belong to an authenticated TCP session; sequence numbers drop duplicates. Prevents blind LAN injectors.
6. **`pynput` is optional at import time.** A `NullBackend` keeps the app fully functional (server/QR/overlay) on Wayland-without-ydotool and reports `injection_unavailable` to the phone instead of crashing.
7. **Laser rendering decoupled from packet arrival.** UDP thread mutates locked `LaserState`; a Qt 60 fps timer lerps render→target and repaints only the dirty rects. Avoids flooding the Qt event loop with 60 signals/s.
8. **Android: no third-party HTTP/WS stack.** `java.net.Socket`/`DatagramSocket` + coroutines on `Dispatchers.IO`. Smaller APK, fewer failure modes on LANs without internet.
9. **QR scanning: CameraX + ML Kit bundled barcode model** (works without Play Services). Manual entry always available; discovery beacon optional and off by default, never broadcasts the token.
10. **Android signing never blocks the build:** `keystore.properties` present → release keystore; absent → debug signing config, so `assembleRelease` works for anyone.
11. **Windows exe is built natively in GitHub Actions** (`windows-latest`) as the reliable path; local Wine cross-build is provided but documented as best-effort/fragile.
12. **`--headless-selftest` and `pytest` cover the desktop logic**, so CI and this headless-ish environment can verify without a user clicking.

### Known limitations (documented, not bugs)
- Wayland: keyboard injection needs `ydotool` (root/uinput) or `wtype`; GNOME-on-Wayland `wtype` support is hit-or-miss. Overlay click-through on Wayland depends on compositor support for input regions.
- X11 overlay requires a compositing manager for real transparency (most DEs enable one).
- `black` (`B`) only works in apps that implement it (PowerPoint, Impress, Google Slides, Keynote won't be hit — macOS out of scope); documented.
- Single laser dot across N remotes; single presenter assumption.
- No transport encryption (LAN + token trust model); README warns against internet exposure.

### Open questions for the user (asked at end of session 001)
1. Run all phases straight through, or stop for review after each phase?
2. Keep ML Kit bundled (larger APK, no GMS needed) or switch to ZXing-embedded (smaller, embedded lib)?
3. Generate a local self-signed release keystore now so the `.apk` is directly installable?
4. Windows `.exe`: rely on GitHub Actions (recommended), local Wine, or both?

**Defaults chosen if no answer:** straight through phases 2→5 with doc updates after each; ML Kit bundled; generate self-signed keystore; both build paths (CI primary).

### Next step to resume
Answer the four questions above (or accept defaults), then start **Phase 2.1**: `desktop/slidebeam/config.py`, `logging_setup.py`, `net/protocol.py`, `net/netinfo.py`, `core/session.py`, and the `input/` backends, followed by their pytest files. First install `pynput` (`pip install -r desktop/requirements.txt`).
