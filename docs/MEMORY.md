# SlideX — Session Memory

Append-only log. Newest session at the top. Read this + `TASKS.md` at the start of every session; append here after every completed task block.

## Session 009 — 2026-12-21 — 1.0.2 macOS CI fix + iOS scaffold

**Goal:** make the macOS job actually run, then ship the iOS scaffold without owning a Mac.

- macOS CI had two distinct failures, both fixed:
  1. `runs-on: macos-14` was rejected before any step ran (`configuration 'macos-14-arm64-us-default' is not supported`) — a retired runner image, not billing. `macos-latest` provisions; docs updated.
  2. The macOS test run segfaulted in `test_overlay_shows_with_dot`: with `QT_QPA_PLATFORM=offscreen`, `QWidget.winId()` is a dummy handle, not an `NSView`, and PyObjC dereferenced it. `macos_window.apply_overlay_behaviour()` now returns early unless `QGuiApplication.platformName() == "cocoa"`, rejects a zero pointer, and checks `respondsToSelector_(b"setCollectionBehavior:")` before touching the window. New offscreen regression test.
- iOS scaffold (`ios/`, XcodeGen): `Model/Protocol.swift` ports the frozen v1 wire format (URI/token validation, frames, welcome/auth/ack/pong parsing, 20-byte LE motion packet); `Smoothing.swift` ports the gravity-aware mapping; `HostClient` uses `NWConnection` with a 5 s hello watchdog, 6 s pong watchdog, protocol backoff (0.5/1/2/4/5 s), 5 s after `shutdown`, and no retry after auth errors; `MotionEngine` (CoreMotion) + `MotionSender` (BSD UDP socket on a serial queue) stream at ~60 Hz; `RemoteSession` sends the initial CENTER packet and re-arms a held laser once per reconnect; SwiftUI pairing (QR/paste/manual), remote, settings and dark theme; `Info.plist` has camera + local-network strings.
- CI `ios` job (macos-latest): `xcodegen generate`, simulator build with `CODE_SIGNING_ALLOWED=NO`, XCTest suite (pairing URI, frames, motion codec, smoothing), zipped `SlideX.app` artifact.
- Debugging note: the first iOS build failed with `use of 'close' refers to instance method rather than global function 'close'` (our `close()` shadowed `Darwin.close`). It took two runs because the workflow piped `xcodebuild` through `tail -40`, which discarded the compiler diagnostics. CI now tees the full build/test log and prints `error:`/`warning:` lines on failure. Fixed with an explicit `Darwin.close`.
- Verification: run `50724348529` is green on all five jobs — Linux `.deb`, Windows exe + Inno, macOS `.app`/`.dmg`, iOS simulator build + tests, Android APK. Desktop suite remains **118 tests**, `ruff` clean.
- Release `v1.0.2` published from tag run `50725423309` (also green, including iOS): 7 assets — `SlideX` (80.0 MB), `SlideX.exe` (44.0 MB), `SlideX-1.0.2-setup.exe` (45.7 MB), `slidex_1.0.2_amd64.deb` (78.9 MB), `SlideX-1.0.2.dmg` (35.5 MB), `SlideX-1.0.2.apk` (30.2 MB), `SlideX-1.0.2-debug.apk` (33.7 MB). Re-verified from the **downloads**: extracted `.deb` → `--headless-selftest` 13/13 `ok:true` at version 1.0.2; `apksigner` → same `CN=SlideX` cert `fb950599…9ea0e`, `versionCode 3`, `versionName 1.0.2`, minSdk 26; `7z l` on the DMG → `SlideX 1.0.2/SlideX.app` with Qt frameworks (342 files).
- Docs: `ios/README.md` (build, CI-without-a-Mac, signing ladder, iOS limitations, layout), README adds macOS to the platform badge, an iOS row to the download/building tables and `ios/` to the repository layout; PLAN gains an iOS subsection + Phase 8 exit criteria; TASKS Phase 8 marked done except physical-device install.
- Not verified: the iOS app has never run on hardware or a simulator by a human (CI compiles and unit-tests it); the macOS laser dot over a real fullscreen Keynote still needs a borrowed Mac.

---

## Session 008 — 2026-12-21 — 1.0.2: macOS support (no Mac required)

**Goal:** run SlideX on macOS without owning a Mac; ship a downloadable build and keep iOS as the next step.

- Found five real blockers, not cosmetic gaps:
  1. `pynput_backend._init_controller()` rejected every non-Windows platform without `DISPLAY` → on macOS `available` was always `False`, so no key was ever injected. Now the check is Linux-only (`session_display_error()`).
  2. `available_backends()` only listed `pynput` for win32/X11.
  3. `config_dir()` fell into the Linux branch → `~/.config/slidex`; now `~/Library/Application Support/SlideX`.
  4. The spec had no `BUNDLE`, no darwin pynput hidden imports and no `.icns`.
  5. The overlay used Qt flags only; a `Qt.Tool` window cannot float over another app's fullscreen Space.
- Overlay: `ui/macos_window.py` sets `NSWindowCollectionBehaviorCanJoinAllSpaces | FullScreenAuxiliary | Stationary | IgnoresCycle`, screen-saver level, `setIgnoresMouseEvents_`, `setHidesOnDeactivate_(False)`, re-applied in `start()` and `showEvent()` (AppKit resets panel behaviour on show). Kept a reference on the widget so the objc wrapper cannot be collected mid-repaint.
- Permissions: `ui/permissions.py` calls `AXIsProcessTrusted()` through `ctypes.CDLL(ApplicationServices)` — deliberately no `pyobjc-framework-ApplicationServices` dependency. The pairing window shows a macOS-only banner (Open settings / Dismiss) and polls every 2 s; it disappears by itself once ticked. Keys are the only thing blocked, laser and pairing keep working.
- Packaging: `.icns` is written by `make_icon.py` as PNG-in-ICNS (`ic07`–`ic10`), so it is reproducible on Linux and covered by a structural test. The spec branches: macOS uses `EXE(exclude_binaries=True) + COLLECT + BUNDLE` (onedir avoids re-extracting a onefile archive into `/var/folders` on every launch); other platforms keep the onefile path. `Info.plist` carries `NSLocalNetworkUsageDescription` (Sonoma/Sequoia otherwise silently block LAN sockets), min macOS 11 and factory version from `__init__`.
- `build/build_macos.sh` refuses to run off macOS, runs the suite, signs ad-hoc (`codesign --deep -s -`), builds a DMG with an `/Applications` symlink and runs `--headless-selftest` on the bundled binary before printing the SHA-256.
- CI: new `macos-latest` job (free for public repos) lints/tests/builds, verifies the signature and `PlistBuddy` keys, smoke-runs the bundle and uploads the DMG; `release` now needs `macos`. Notarization intentionally deferred (needs the $99 account).
- Runner gotcha: `runs-on: macos-14` failed **instantly with zero steps** (`The configuration 'macos-14-arm64-us-default' is not supported`), which reads like a billing problem but is a retired runner image. Probed both labels on a throwaway branch: `macos-latest` provisions fine, `macos-14` does not. CI now pins `macos-latest`.
- Verification so far: **118 desktop tests pass**, `ruff` clean, refactored spec exercised locally (Linux onefile build + packaged `--headless-selftest` exit 0). The macOS-specific paths are unit-tested where possible and otherwise validated by the `macos-latest` CI job; nobody has yet seen the dot over a real fullscreen Keynote (needs a borrowed or cloud Mac for an hour).
- Version 1.0.2 everywhere (desktop, Android `versionCode 3`, Inno default), README gains macOS download/install/build/backend/troubleshooting/privacy sections, PLAN gains the macOS packaging subsection, TASKS gains Phase 7 + Phase 8 (iOS) and drops "macOS build" from the backlog.

---

## Session 007 — 2026-12-15 — 1.0.1: Windows laser freeze + console flash

**Report:** on Windows the laser dot froze after a few seconds and a terminal window appeared and disappeared. Reproduced from the code path, fixed, shipped as 1.0.1.

- Root cause: `MainWindow` had a `QTimer` at 3000 ms calling `_refresh_interfaces()`, which called `netinfo.snapshot()` **on the GUI thread**. On Windows `_enumerate()` always appended `_from_ipconfig()`, i.e. `subprocess.run(["ipconfig"])`. Two consequences: (1) a GUI (console-less) process starting a console program makes Windows allocate a **new console window** — the black flash; (2) the GUI thread is blocked for the duration of `ipconfig` (100 ms–3 s, worse with dead VPN adapters, timeout was 3.0 s), so the 16 ms overlay timer stopped and the dot froze. The 2 s interface cache never helped because the timer fired at 3 s, and the frozen 1.0.0 build had no `psutil`, so ipconfig was the only source.
- Fix, three layers:
  1. `_quiet_console_kwargs()` / `_run_quiet()` in `netinfo.py`: every helper command now runs with `CREATE_NO_WINDOW` (+ hidden `STARTUPINFO`/`SW_HIDE`). Applies to `ipconfig`, `ip`, `ifconfig`.
  2. psutil is a real dependency (`requirements.txt`) and a PyInstaller hidden import; Windows now calls `ipconfig` **only** when psutil yields no interface. psutil never spawns a process.
  3. Interface scans run on a daemon thread; results arrive through the queued `MainWindow.interfaces_ready` signal and are applied to the combo/QR on the GUI thread. The first scan stays synchronous (before `show()`) so the QR is correct on the first frame.
- Tests: added hidden-console, psutil-first, ipconfig-fallback and missing-helper cases → **105 desktop tests pass**, `ruff` clean. Offscreen smoke test confirmed a background scan lands (`scan_busy` resets, QR URI set) while the event loop stays responsive.
- Version 1.0.1 everywhere: desktop `__version__`, Android `versionCode 2` / `versionName 1.0.1`, README artifact names, Inno default `#define Version`, PLAN, PROTOCOL examples, banner chip.
- Verification on Linux (same Python path): tests, ruff, packaged `.deb` rebuilt → `--headless-selftest` 13/13; the Windows-specific behaviour is covered by unit tests and validated by the native `windows-latest` CI job.

---

## Session 006 — 2026-12-15 — CI green, signed release, branding

**Shipped:** the first public release, fully verified from the published assets, plus the README/branding pass.

- CI (`.github/workflows/build.yml`) is green end-to-end on `windows-latest` + `ubuntu-latest`: run `49506522700` (push) and `49507062822` (tag). Two bugs found while bringing it up:
  1. The packaged exe is a **windowed** binary — PowerShell does not wait for GUI processes, so `$LASTEXITCODE` read the wrong process. Fixed with `Start-Process -Wait -PassThru` + `.ExitCode`.
  2. Reading the version through nested Python quoting broke on `cmd`. Replaced with `Select-String -Pattern '__version__\s*=\s*"([^"]+)"'` + `$Matches[1]`.
- Android **release signing in CI**: generated `android/release.jks` locally (4096-bit RSA, 10 000 days), then stored the four secrets (`ANDROID_KEYSTORE_BASE64`, `ANDROID_STORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`) with `gh secret set`. The first tag run produced a **debug-signed** APK because the secrets were absent; the tag was re-pushed and the rebuilt APK now verifies as `CN=SlideX, OU=Mobile, O=SlideX` with SHA-256 `fb950599…9ea0e`, byte-identical certificate to the local `dist/` build.
- Release `v1.0.0` (https://github.com/byte-sajid/SlideX/releases/tag/v1.0.0) carries 6 assets: `SlideX` (79.7 MB), `SlideX.exe` (43.7 MB), `SlideX-1.0.0-setup.exe` (45.5 MB), `slidex_1.0.0_amd64.deb` (78.7 MB), `SlideX-1.0.0.apk` (30.2 MB), `SlideX-1.0.0-debug.apk` (33.7 MB).
- Published artifacts re-verified from the **downloads**, not from `dist/`: extracted the release `.deb` → `usr/bin/slidex --headless-selftest` = 13/13; `aapt2 dump badging` → `com.slidex.app`, versionName `1.0.0`, label `SlideX`; `apksigner verify` → release cert.
- Branding: `build/make_branding.py` renders deterministic Pillow assets — `assets/banner.png` (1280×400, gradient, laser beam, wordmark, platform chips), `assets/social-preview.png` (1280×640), and framed screenshots (rounded corners + soft shadow) from real desktop/phone captures. README now opens with the banner, badge row, a two-up screenshot hero, a "Why SlideX" table, the download/installer matrix, architecture diagram, troubleshooting, privacy model and a developer card. Screenshots are real: desktop at 980×700 with the phone connected, phone showing `Connected · 5 ms` + `Desktop · 192.168.1.192:8765`.
- Note: GitHub exposes **no API** for the repository social-preview image (Settings → Social preview is web-UI only); `assets/social-preview.png` is ready to drag in.

---

## Session 005 — 2026-12-15 — Phase 5 complete (production builds: Windows, Linux, Android)

**Shipped:** version 1.0.0 under the SlideX name, with real artifacts in `dist/`:

| Artifact | Size | Contents |
|---|---|---|
| `dist/slidex_1.0.0_amd64.deb` | 67 MB | PyInstaller one-file binary, `.desktop` entry, 256 px hicolor icon, postinst/prerm, MIT copyright |
| `dist/SlideX` | 68 MB | the same Linux binary, standalone |
| `dist/SlideX.exe` | 29 MB | Windows one-file GUI exe (PE32+ x86-64) |
| `dist/SlideX-1.0.0-setup.exe` | 31 MB | Inno Setup installer (per-user, shortcuts, firewall rules, uninstaller) |
| `dist/SlideX-1.0.0.apk` | 29 MB | release-signed Android APK (`com.slidex.app`, minSdk 26, targetSdk 34) |

- `build/make_icon.py` draws the laser-on-slide icon deterministically (Pillow) and writes desktop PNG/ICO + all five Android mipmaps.
- `build/slidex.spec` is one spec for both OSes: `SPECPATH`-relative paths, per-platform pynput hidden imports, ~35 unused Qt modules excluded. **Fix:** PyQt6 calls `__import__("pkgutil")`, invisible to static analysis, so `pkgutil` is now an explicit hidden import — without it the frozen app died with `No module named 'pkgutil'`.
- Linux: `build/build_deb.sh` builds in `build/.venv-build`, regenerates the icon, runs the test suite, PyInstaller, stages `/usr/bin/slidex` + desktop entry + icon, then `dpkg-deb --root-owner-group`. Payload verified by `dpkg-deb -x` + `--version` + `--headless-selftest` 13/13 (no passwordless sudo on this machine, so `apt install` itself is the user's step).
- Windows: built locally under Wine 10 with Windows Python 3.12 (`build_exe_wine.sh` path) and Inno Setup 6.7.4. The installer was executed silently with `/CURRENTUSER /TASKS="desktopicon"` and verified to install into `%LOCALAPPDATA%\Programs\SlideX`, create a **Desktop shortcut** (`SlideX.lnk`) and a **Start Menu** shortcut, and write the uninstaller. Firewall rules are added on install and removed on uninstall (`RunOnceId`s set). The desktop shortcut task is checked by default.
- Wine caveat (documented in TASKS): the Qt exe cannot be *run* inside Wine — `QtCore` reports `DLL load failed` even for plain `wine C:\Py312\python.exe -c "from PyQt6.QtCore import QPoint"`, i.e. a Wine/PyQt6 library gap, not a packaging bug. Native `windows-latest` CI (and any real Windows box) is the runtime check.
- Android release signing: `build/make_keystore.sh` generates a 4096-bit RSA key, 10 000-day validity, random 32-char passwords, `android/release.jks` + `keystore.properties` at mode 600 (both git-ignored); `build/build_apk.sh` picks a JDK 17 that actually has `jlink` (a JRE 21 without it breaks AGP), runs unit tests + `assembleRelease`, verifies with `apksigner`, and copies to `dist/`.
- Packaged Linux binary launched on the real X11 desktop: complete QR at 980×700 and, in the 760×520 mini window, the QR still renders whole inside the scroll area.
- Production APK installed on the real phone and re-tested end-to-end: authenticated to the desktop, NEXT injected (`pynput sent right`), laser toggled on/off, foreground notification present with Prev/Next/Disconnect actions.
- `.github/workflows/build.yml`: three jobs (Linux deb + tests + selftest, Windows exe + Inno installer + packaged selftest, Android unit tests + debug/release APK with optional secret signing) and a tag-triggered release that uploads every artifact.
- README rewritten for 1.0.0: features, quick start, artifact/installer table, release-signing secrets, Wayland backends, firewall, hotspot, troubleshooting, security model, repository layout.

---

## Session 004 — 2026-12-15 — Phase 4 completion (hardware tuning + interaction redesign)

**Shipped:** real-phone validation, Android root-cause fixes, toggle-style laser, gravity-aware axis mapping, QR/mini-window fix, project renamed SlideBeam → SlideX.

- Deleted `desktop/tools/fake_remote.py`; every validation since has used the physical Xiaomi 22101317C (`adb -s a8d24040523`).
- Hardware numbers: 47–50 UDP packets/s sustained, apply→paint 8 ms, 0 drops in 60 s; dot moved ~700 px horizontally and ~220 px vertically between screenshots (both axes confirmed).
- Android root causes fixed: `NetworkOnMainThreadException` → single-thread `UdpMotionSender`; re-center on every pong → edge-triggered via `wasConnected`; `ForegroundServiceDidNotStartInTimeException` → `startForegroundService()` once per connection edge and `startForeground()` on every service start.
- Interaction redesign: hold-to-aim removed. One tap on the pad toggles LASER ON/OFF (`toggleLaser()`), zero-delta UDP packets keep the dot alive, dispose/quit/disconnect still forces it off. Copy: `TAP TO AIM` / `LASER ON`.
- Axis bug (up/down worked, left/right did not): mapping now derives screen rates from gravity — `yaw = dot(ω, up)`, `pitch = dot(ω, horizontal(device X))`; upright reduces to `(-ω_y, +ω_x)`, fallback up `(0,1,0)`. JVM tests cover upright, flat, tilted and no-gravity.
- `--diagnose` hardened: reports interfaces, backend, firewall hints and bind result even when the ports are busy (`Controller.static_diagnostics()`), with a test.
- QR fix (user report: "mini window full qr code is not showing"): new `QrView` renders at whole-module size × DPR so it always fits; main layout lives in a `QScrollArea`; `startup_geometry()` clamps min/initial size to the available screen (min 760×520, start 980×700); one-column layout below 900 px with a full-size code; no trailing stretch in the pair card so spare space grows the code first.
- Quality: desktop 101 tests + ruff clean, `--headless-selftest` 13/13, `--diagnose` with ports in use; Android 24 JVM tests + 1 instrumented ML Kit decode test.
- Renamed the whole project to SlideX: package `slidex` / `com.slidex.app`, `slidex://` URI scheme, `SLIDEX_CONFIG_DIR`, `~/.config/slidex`, `ic_stat_slidex`, `SlideXApp`; 83 text files swept, zero `slidebeam` references remain.

---

## Session 003 — 2026-12-15 — Phase 3 complete (Android app)

### Built
- `android/`: Gradle 8.7 / AGP 8.5.2 / Kotlin 1.9.24 project, package `com.slidex.app`, minSdk 26 / targetSdk 34, Compose (BOM 2024.10.01), CameraX 1.3.4, ML Kit bundled barcode 17.3.0, org.json frames, `java.net` sockets + coroutines.
- `net/`: `Protocol.kt` (URI/token/IPv4 rules, `Action`, server-message parser, 20-byte motion codec), `PairedHost.kt` (+ `PairedHostStore`, `AppSettings`), `TcpClient.kt` (LF-framed read loop, heartbeat 2 s, 6 s pong watchdog, hello timeout), `UdpMotionSender.kt`, `ConnectionManager.kt` (singleton, `RemoteUiState`, backoff 0.5/1/2/4/5 s, laser hold/recenter/restore, notices), `NetworkMonitor.kt`.
- `sensor/`: `Smoothing.kt` (pure: deadzone, EMA, `gyroToScreen`, integration, dt clamp), `GyroStreamer.kt` (uncalibrated preferred, bias-subtracted, 16 ms flush).
- `scan/`: `QrAnalyzer.kt` (ML Kit, KEEP_ONLY_LATEST, debounce), `QrScannerScreen.kt` (CameraX preview, scrim + translucent instruction card, torch, permission states).
- `ui/`: `theme/Theme.kt` (pure black + red, Material3 typography), `PairingScreen.kt` (recents, manual form with inline validation), `RemoteScreen.kt` (status, Prev/Next/Start/Black/Exit with confirm, hold-to-aim pad, banners), `SettingsSheet.kt` (sensitivity, deadzone, invert, haptics, session info, reconnect/disconnect/forget).
- `RemoteService.kt` foreground service (`connectedDevice`) with ongoing notification (Prev / Next / Disconnect), `MainActivity.kt` (permissions, pair↔remote nav, volume keys, haptics), `util/Haptics.kt`, `ic_stat_slidex.xml`.
- Tests: `ProtocolTest` (14), `SmoothingTest` (6), `PairedHostTest` (4) = 24 JVM cases; `QrDecodeTest` instrumented (bundled ML Kit decodes a real QR asset).

### Verification (emulator `slidex34`, android-34 x86_64, headless)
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
| Resilience | `kill -9` desktop → banner "Desktop not reachable — is SlideX running?" + disabled controls; desktop restart → auto-reconnect in ~1 s |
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
**Phase 4**: physical-phone validation (real gyro → UDP → desktop dot), overlay CPU, default tuning (gain 900, deadzone 0.035, α 0.35, lerp 0.45), grip-independent axis mapping, hotspot path, failure recovery, long-run soak; then Phase 5 packaging (spec, deb, iss, keystore, release APK script, GH Actions, README).

---

## Session 002 — 2026-12-15 — Phase 2 complete (desktop app)

### Built
- `desktop/slidex/`: `config.py` (XDG paths, tolerant JSON load), `logging_setup.py`, `net/{protocol,netinfo,tcpserver,udpserver,discovery}.py`, `core/{laser,session,controller}.py`, `input/{backend,pynput_backend,external}.py`, `ui/{qr,icons,styles,laser_overlay,main_window,tray}.py`, `app.py`, `selftest.py`, `__main__.py`.
- `desktop/tests/`: 82 cases — protocol/URI/packet, laser math, auth limiter/registry, interface ranking, real-socket TCP + UDP e2e.
- `desktop/pyproject.toml` (ruff + pytest config), `requirements*.txt`, `run_dev.sh`.

### Verification (all on this machine, X11 :0.0)
| Check | Result |
|---|---|
| `pytest` | 82 passed |
| `ruff check slidex tests` | clean |
| `python -m slidex --headless-selftest` | 14/14 checks, exit 0 |
| Real GUI + fake phone over TCP/UDP | keys injected: Right, Left, F5, b, Escape |
| Laser dot | 113 red px at expected point when ON, 1 when OFF (dot renders and hides) |
| QR content | rendered 333×333 pixmap decodes to the exact pairing URI (cv2) |
| Click-through | overlay maps full-screen above everything; synthetic click still reaches the window beneath; focus never moves |
| Tray | starts without errors; `--diagnose` JSON correct |

### Bugs found and fixed this session
1. **Interleaved `state` pushes**: controller broadcasts `state` right after authenticate; the self-test and any client must read-until-type instead of assuming the next frame is `ack`. Added `recv_until()` in selftest; Android client must tolerate async pushes (already specified in PROTOCOL §2).
2. **QR rescaling**: forcing the pixmap to exactly N px produced uneven module widths (296→300 NEAREST). Now the QR is emitted at whole-module size (333 px for size 340) — decodes reliably.
3. **QCoreApplication garbage collection**: `QCoreApplication.instance() or QCoreApplication([])` without a retained reference let Python free the object, so queued signals stopped being delivered (selftest command dispatch silently failed). Fixed with a module-level `_qapp` + `_ensure_qapp()`.
4. **Duplicate warning text** ("Keyboard injection unavailable — Keyboard injection unavailable: …") and duplicated window title (`… — SlideX` suffix from `setApplicationDisplayName`).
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
Answer the four questions above (or accept defaults), then start **Phase 2.1**: `desktop/slidex/config.py`, `logging_setup.py`, `net/protocol.py`, `net/netinfo.py`, `core/session.py`, and the `input/` backends, followed by their pytest files. First install `pynput` (`pip install -r desktop/requirements.txt`).
