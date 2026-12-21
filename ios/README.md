# SlideX for iOS

A SwiftUI remote for the SlideX desktop app. It speaks the frozen v1 wire
protocol (`docs/PROTOCOL.md`), so it pairs with the same QR code and the same
6-character token as the Android app.

**Status:** scaffold, buildable and unit-tested in CI. It has not yet been run
on a physical iPhone (signing needs an Apple ID/team), so treat it as a starting
point rather than a finished store app.

## What works

| Feature | Implementation |
|---|---|
| QR pairing | `AVCaptureMetadataOutput` (`UI/QRScannerView.swift`) |
| Manual pairing | IP + token + optional ports (`UI/PairingView.swift`) |
| Pairing URI validation | Exact port of `Protocol.kt` / `protocol.py` (`Model/Protocol.swift`) |
| TCP control channel | `NWConnection`, NDJSON, hello/welcome, ping/pong (`Net/HostClient.swift`) |
| Backoff + liveness | 0.5/1/2/4/5 s, 5 s hello watchdog, 6 s pong watchdog |
| Presentation keys | Next / Prev / Start / Black / Exit |
| Laser | CoreMotion at 60 Hz → 20-byte UDP packets (`Net/MotionEngine.swift`, `Net/MotionSender.swift`) |
| Settings | sensitivity, deadzone, invert X/Y, haptics (`UI/SettingsView.swift`) |
| Persistence | `UserDefaults`: last desktop + settings (`Model/AppSettings.swift`) |

`MotionSender` uses a BSD `socket()` on a serial queue instead of
`NWConnection`: 20-byte datagrams at 60 Hz are cheaper, and a single queue keeps
`seq` ordered.

## Build

Requirements: macOS with Xcode 15 or newer and
[XcodeGen](https://github.com/yonaskolb/XcodeGen) (`brew install xcodegen`).

```bash
cd ios
xcodegen generate
open SlideX.xcodeproj
```

Select the `SlideX` scheme and run. For a simulator build from the command line:

```bash
cd ios
xcodegen generate
xcodebuild -project SlideX.xcodeproj -scheme SlideX \
  -configuration Debug -sdk iphonesimulator -derivedDataPath build \
  -destination 'generic/platform=iOS Simulator' \
  CODE_SIGNING_ALLOWED=NO build
```

Tests (pure protocol and motion math, no device needed):

```bash
UDID="$(python3 scripts/pick_simulator.py)"
xcodebuild test -project SlideX.xcodeproj -scheme SlideX \
  -destination "id=$UDID" CODE_SIGNING_ALLOWED=NO
```

## Without a Mac

CI (`.github/workflows/build.yml`, job `ios`) runs on `macos-latest`,
generates the project, builds for the simulator, runs the XCTest suite and
uploads `slidex-ios-simulator` (`SlideX.app` zipped for the simulator). That
proves the code compiles without owning Apple hardware, but the simulator
binary cannot be installed on a physical iPhone.

To run on a real device you need *some* Mac (borrowed, cloud, or a CI runner
with a signing certificate) plus a team in Xcode:

* **Free Apple ID:** works for 7 days per signing, 3 apps at a time, no push
  or TestFlight. Fine for testing on your own phone.
* **Paid Apple Developer Program ($99/year):** required for TestFlight,
  App Store distribution, and provisioning that does not expire weekly.

Set `DEVELOPMENT_TEAM` (and optionally `CODE_SIGN_IDENTITY`) in Xcode or
`ios/project.yml`, then build to the device. Nothing in the source is
tied to an Apple account.

## iOS limitations (by platform, not by bug)

* iOS suspends apps in the background, so the remote works while SlideX is on
  screen. Backgrounding sends `laser_off` + `bye`, and the app cannot keep the
  control session alive like the Android foreground service does.
* The laser needs the gyroscope (`CMMotionManager.isDeviceMotionAvailable`).
  Without one the buttons still work and the dot stays centered.
* Direct IP connections trigger the Local Network permission prompt on first
  use (`NSLocalNetworkUsageDescription`). If it was denied, re-enable it in
  Settings → Privacy & Security → Local Network → SlideX.
* No App Store assets beyond the 1024 px icon and accent colour; screenshots,
  privacy manifest and review metadata are part of a future release.

## Layout

```
ios/
├── project.yml                 # XcodeGen project (app + tests + scheme)
├── SlideX/
│   ├── SlideXApp.swift         # @main
│   ├── Info.plist              # camera + local network strings, portrait
│   ├── Model/                  # protocol, settings, smoothing, session glue
│   ├── Net/                    # TCP client, CoreMotion engine, UDP sender
│   ├── UI/                     # pairing, remote, settings, QR scanner, theme
│   └── Assets.xcassets/        # AppIcon (1024 px) + AccentColor
├── SlideXTests/                # pairing URI, frames, motion packet, smoothing
└── scripts/pick_simulator.py   # newest available iPhone simulator, for CI
```
