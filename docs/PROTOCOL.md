# SlideX Wire Protocol — v1

**Status:** frozen for v1.0.1 · Any change requires a `v` bump and matching changes in `desktop/slidex/net/protocol.py` + `android/.../net/Protocol.kt` + this document.

Ports are defaults, overridable in `~/.config/slidex/config.json`.

| Channel | Transport | Default port | Purpose |
|---|---|---|---|
| Control | TCP, NDJSON | **8765** | Auth/handshake, commands, heartbeat, server→client state pushes |
| Motion | UDP, binary | **8766** | ~60 Hz gyroscope displacement for the laser dot |
| Discovery (optional) | UDP broadcast, JSON | **8767** | Manual-pairing helper; disabled by default |

All multi-byte integers/floats in the UDP packet are **little-endian**. TCP is UTF-8. No TLS (LAN + shared token model, see PLAN §5).

---

## 1. Pairing URI (QR payload)

```
slidex://<ip>:<tcp_port>:<udp_port>:<token>
```

Example (131 chars fits any QR version ≤ 5 at EC level M):

```
slidex://192.168.43.117:8765:8766:K7M2QX
```

**Grammar**

```
uri        = "slidex://" ipv4 ":" port ":" port ":" token
ipv4       = dec-octet 3("." dec-octet)          ; dotted-quad, no leading zeros
dec-octet  = "0" / %x31-39 *2DIGIT                ; 0-255 (validated by parser)
port       = 1*5DIGIT                             ; 1-65535
token      = 6 token-char
token-char = %x32-39 / %x41-48 / %x4A-4E / %x50-5A ; 2-9 and A-Z minus I and O
```

**Token alphabet** (31 chars, no `0/O/1/I/L` look-alikes → 31⁶ ≈ 8.9×10⁸):
`23456789ABCDEFGHJKMNPQRSTUVWXYZ`

* Generated with `secrets.choice` on the desktop at every launch (persisted if `persist_token=true`).
* Case-sensitive on the wire; the Android parser upper-cases typed input and rejects other characters.
* Rotating the token (tray menu or "New token" button) disconnects all clients immediately.

**Parsing rules (both sides must implement identically)**

1. Scheme must be exactly `slidex://` (case-insensitive) — reject `http`, `slidex:/`, whitespace, and anything after the token (no trailing `/`).
2. Split the remainder on `:` → exactly 4 fields.
3. Validate IP with `ipaddress.IPv4Address` (desktop) / `InetAddresses`-style manual check (Android) — reject hostnames, IPv6, `0.0.0.0`, multicast, and loopback (`127.*`) for the desktop side.
4. Ports: int, `1 ≤ p ≤ 65535`, `tcp_port != udp_port`.
5. Token: exactly `^[2-9A-HJKMNP-Z]{6}$` after upper-casing.
6. Any failure → `InvalidPairingUri(reason)`; Android shows "Invalid QR code — not a SlideX code" and stays on the scanner.

---

## 2. TCP control channel — framing

* One JSON object per line, terminated by a single `\n` (LF). No `\r`, no length prefix.
* Each frame is a compact JSON object (UTF-8, no BOM).
* **Max frame size 8192 bytes.** A longer line is a protocol violation → server sends `error` (`frame_too_large`) and closes.
* Every message has `v` (int, currently `1`) and `type` (string). Unknown `type` → `error` with `code:"unknown_type"` but the connection stays open (forward compatibility).
* Unknown extra fields are ignored. Missing required fields → `error` (`bad_request`) and, for `hello`, the connection closes.
* Clients must tolerate server pushes at any time.

### 2.1 Server → client messages

#### `welcome`
Sent immediately after a valid `hello`. First server message on every connection.

```json
{"v":1,"type":"welcome","session":"9f3c1a","server":"SlideX","version":"1.0.1",
 "os":"linux","screen":{"x":0,"y":0,"width":1920,"height":1080},
 "features":["laser","udp","volume","recenter"],
 "heartbeat_ms":2000,"max_delta_rad":0.35}
```

| field | type | meaning |
|---|---|---|
| `session` | string, 6 hex | opaque id; logged on both sides |
| `server` / `version` / `os` | string | display + diagnostics (`linux` \| `windows`) |
| `screen` | object | union geometry of all screens (dots are clamped to it) |
| `features` | array | capability flags; unknown ones must be ignored |
| `heartbeat_ms` | int | client must `ping` at least this often (see §2.4) |
| `max_delta_rad` | number | per-packet clamp; client should not exceed it |

#### `auth_error`
Invalid/missing token, or IP banned. Connection is closed by the server 50 ms after send.

```json
{"v":1,"type":"auth_error","code":"bad_token","message":"Invalid session token","retry_after_ms":5000}
```

`code` ∈ `bad_token` | `missing_token` | `banned` | `unsupported_version`.
The Android app shows `message` verbatim and stops auto-reconnecting when `code=="bad_token"` (requires re-pair).

#### `ack`
Reply to a `cmd` when the client sent `"ack":true` (Android always does).

```json
{"v":1,"type":"ack","id":"c-17","ok":true}
{"v":1,"type":"ack","id":"c-18","ok":false,"error":"injection_unavailable"}
```

#### `pong`
Heartbeat reply, echoes the client's `t`.

```json
{"v":1,"type":"pong","t":1765800123456,"server_t":1765800123459}
```

#### `state`
Pushed whenever laser/connection state changes (also after each `laser_*` command).

```json
{"v":1,"type":"state","laser":true,"clients":1,"input_backend":"pynput"}
```

#### `error`
Non-fatal protocol problem; connection remains open unless stated.

```json
{"v":1,"type":"error","code":"unknown_type","message":"Unsupported message type: foo"}
```

#### `shutdown`
Desktop is quitting (tray → Quit). Client should show "Desktop closed" and not hot-loop reconnect for 5 s.

### 2.2 Client → server messages

#### `hello` (required first message, within 5000 ms of connect)

```json
{"v":1,"type":"hello","token":"K7M2QX","device":"Pixel 7","app":"1.0.1","udp":true}
```

| field | required | notes |
|---|---|---|
| `v` | yes | must be `1` |
| `token` | yes | 6-char token from the QR |
| `device` | no | Android `Build.MODEL`, shown in the desktop client list |
| `app` | no | app version |
| `udp` | no | `true` if the client intends to send motion |

Server validates token → `welcome` or `auth_error`. No other client message is accepted before `welcome` (`error:"not_authenticated"`, connection closed).

#### `cmd`

```json
{"v":1,"type":"cmd","action":"next","id":"c-17","ack":true}
```

| action | Desktop effect | Backend |
|---|---|---|
| `next` | `Right` | keyboard press |
| `prev` | `Left` | keyboard press |
| `start` | `F5` | keyboard press |
| `exit` | `Escape` | keyboard press |
| `black` | `B` | keyboard press |
| `laser_on` | center dot, show overlay | laser state |
| `laser_off` | hide dot/overlay | laser state |
| `recenter` | move dot to screen center | laser state |
| `stop` | `Escape` (alias of `exit`, for muscle-memory/API clarity) | keyboard press |

`id` (string ≤ 32 chars) is optional; when `ack:true` the server replies with `ack` carrying the same `id`. Unknown action → `ack{ok:false,error:"unknown_action"}`, connection stays open. Each accepted `cmd` is logged.

#### `ping`

```json
{"v":1,"type":"ping","t":1765800123456}
```

`t` = client epoch millis (echoed). Client sends every `heartbeat_ms` (2000 ms).

#### `bye`

```json
{"v":1,"type":"bye"}
```

Graceful disconnect (app backgrounded/closed). Server closes the socket without logging it as an error.

### 2.3 Handshake sequence

```
Android                                          Desktop
   |  TCP connect --------------------------------->|
   |                                                | accept (1 s timeout)
   |  {"type":"hello",...}  ----------------------->| validate token + ban list
   |<----------------------- {"type":"welcome",...} | register client IP for UDP
   |                                                |
   |  {"type":"ping"} every 2 s ------------------->|
   |<---------------------- {"type":"pong",...}      |
   |                                                |
   |  {"type":"cmd","action":"next","ack":true} --->| inject Right, emit ack
   |<----------------------- {"type":"ack",...}      |
   |                                                |
   |  UDP motion packets 60 Hz -------------------->| move dot (token+IP checked)
   |                                                |
   |  {"type":"bye"} / socket close --------------->| deregister client IP
```

### 2.4 Liveness, timeouts, reconnect (must match Android implementation)

| Timer | Value | Action |
|---|---|---|
| hello deadline (server) | 5 s | close socket, log `hello_timeout` |
| heartbeat interval (client) | 2 s (`heartbeat_ms`) | send `ping` |
| client timeout (client side) | 6 s without `pong` | treat as dead → close, show **Disconnected**, reconnect |
| idle kick (server) | 15 s without any client frame | send `error:"timeout"`, close |
| server TCP keepalive | on, 60 s idle/10 s interval (where supported) | — |
| reconnect backoff (client) | 0.5, 1, 2, 4, 5, 5… s, reset on success | infinite while app in foreground |
| post-`shutdown` wait | 5 s before first reconnect | lets the desktop restart |
| `bad_token` | stop retrying | user must re-pair |
| UDP motion while disconnected | suppress | no packets without a live TCP session |

**Android connection state machine**

```
Idle → Connecting → Handshaking → Connected → Degraded(no pong 2 s) → Disconnected → Connecting…
                                   └────────────── bye/shutdown ─────┘
Any state --bad_token--> RePairRequired (no auto-retry)
```

### 2.5 Auth rate limiting (desktop)

* Per source IP: 3 failed `hello` in a 10 s window → 60 s ban (`auth_error:"banned"`), logged at WARNING.
* A successful `hello` clears that IP's failure counter.
* Bans live in memory only (restart clears); max 256 entries (LRU).

---

## 3. UDP motion channel

### 3.1 Packet layout — **20 bytes**

`struct.pack("<2sBB6sHff", MAGIC, VERSION, FLAGS, TOKEN, SEQ, DX, DY)`

| Offset | Size | Field | Type | Value / meaning |
|---:|---:|---|---|---|
| 0 | 2 | `magic` | bytes | `b"SB"` (0x53 0x42) |
| 2 | 1 | `version` | uint8 | `1` |
| 3 | 1 | `flags` | uint8 | bit0 `LASER_ACTIVE`, bit1 `CENTER`, bits2–7 reserved = 0 |
| 4 | 6 | `token` | 6×ASCII | same token as TCP `hello`, `0x00`-padded if shorter (never happens in v1) |
| 10 | 2 | `seq` | uint16 LE | increments per packet, wraps 65535→0 |
| 12 | 4 | `dx` | float32 LE | horizontal angular displacement since previous packet, **radians**, + = device yawed right |
| 16 | 4 | `dy` | float32 LE | vertical angular displacement, **radians**, + = device pitched up |

Total 20 bytes; no padding with `<`. Any packet whose length ≠ 20 is dropped (and counted in `udp_badlen` metrics).

### 3.2 Receiver validation order (desktop, per datagram)

1. Length == 20, `magic == b"SB"` → else drop.
2. `version == 1` → else drop.
3. `token == current session token` (constant-time compare) → else drop.
4. Source IP ∈ authenticated TCP client IPs → else drop.
5. If `flags & 0x01 == 0` → drop (no laser session).
6. `dx, dy` finite (`math.isfinite`) and `|dx|,|dy| ≤ max_delta_rad (0.35)` after clamping (clamp, don't drop).
7. `seq == last_seq` → drop duplicate. Out-of-order (older) packets are still applied, because displacement is additive and order only matters for duplicates; `last_seq` updates to the newest seen.
8. If `flags & 0x02` (CENTER) → set target to screen center, ignore `dx/dy`, reset smoothing state.

### 3.3 Sender behaviour (Android)

* Sensors: `TYPE_GYROSCOPE_UNCALIBRATED` minus its bias estimate when present, else `TYPE_GYROSCOPE`; plus `TYPE_GRAVITY` (fallback: low-passed `TYPE_ACCELEROMETER`). Both register at `SENSOR_DELAY_GAME` (~50 Hz) on a private `HandlerThread`, never on the main thread.
* Per sample (`dt` from `SensorEvent.timestamp`, clamped to 100 ms):
  ```
  (yaw, pitch) = screenRates(ω, up)      # gravity-aware, §3.4
  dx_rate = -yaw   (invert_x flips it)
  dy_rate = +pitch (invert_y flips it)
  apply deadzone: |w| < dz → 0
  low-pass: s = s + α·(w − s)
  delta += s · dt_s · sensitivity
  ```
* Every ~16 ms (`LASER_TICK_MS`) send one packet with the accumulated deltas and reset the accumulator. **Zero deltas are sent as well**: the desktop stops showing the dot after `auto_hide_ms` without packets, so a phone that is held still must keep the ~60 Hz stream alive (cheap, see §3.5).
* The laser is a **toggle**, not a press-and-hold: the first tap sends TCP `cmd laser_on`, one `CENTER` packet (seq 0), then begins streaming; the next tap sends `cmd laser_off` and stops streaming immediately.
* On connection loss while the toggle is on: stop the sensors, close the UDP socket, leave the toggle on. On the reconnect edge re-send `laser_on` + `CENTER` and restart streaming exactly once per reconnection — never on every heartbeat, which would re-center the dot every 2 s.
* UDP socket: single `DatagramSocket`, `soTimeout=0`, fire-and-forget; `IOException` → count and keep going (never crash the stream thread). Sends run on one dedicated executor so `seq` stays ordered and the sensor callback never blocks.

### 3.4 Axis mapping (device → dot) and tuning

A gyroscope measures rotation, so the mapping must know which way is up. The phone's gravity vector `g` (points away from the ground) gives the true vertical, and aiming is grip-independent:

```
u = normalize(g)
yaw   = ω · u                                 # rotation about true vertical
h     = normalize(X − (X·u)·u)                # horizontal projection of device X
pitch = ω · h
dx = -yaw, dy = +pitch                        # dot-space: +dy = up
```

With the phone **upright** (portrait, screen facing the presenter, top edge up) `u ≈ +Y`, so this reduces to the familiar `dx = -gyro[1]`, `dy = +gyro[0]`. With the phone **flat** (screen up) `u ≈ +Z`, so yaw is read from `gyro[2]` — mapping a fixed axis instead made left/right completely dead in that grip. Without any gravity source the sender assumes upright.

| Motion the presenter makes | Rotation axis (any grip) | Dot should move |
|---|---|---|
| Rotate wrist right (yaw right) | about `u`, negative | right |
| Rotate wrist left | about `u`, positive | left |
| Tilt top of phone away (pitch up) | about `h`, positive | up |
| Tilt top of phone toward self | about `h`, negative | down |

Defaults: `deadzone = 0.035 rad/s`, `α = 0.35`, `sensitivity = 1.0` (multiplies integrated deltas before sending), desktop `GAIN_PX_PER_RAD = 900`.

Both invert toggles (`invert_x`, `invert_y`) and the sensitivity slider are persisted in `SharedPreferences`; the desktop gain is in `config.json`. If a device reports axes differently (tablet landscape, some OEMs), the presenter toggles inversion in Settings — documented in README troubleshooting.

### 3.5 Bandwidth & loss

60 Hz × 20 B = 1.2 kB/s (9.6 kbit/s) — negligible even on a congested 2.4 GHz AP. Lost packets lose only their own small displacement. Out-of-order delivery is harmless (additive). The overlay hides gaps via render-side interpolation (PLAN §2.2).

---

## 4. Error codes (shared)

| Code | Channel | Meaning |
|---|---|---|
| `bad_token` | TCP auth_error | Token mismatch |
| `missing_token` | TCP auth_error | `hello` had no/invalid token |
| `banned` | TCP auth_error | Too many failures from this IP |
| `unsupported_version` | TCP auth_error | `v != 1` |
| `bad_request` | TCP error / ack | Missing/invalid field |
| `unknown_type` | TCP error | Unrecognised `type` |
| `unknown_action` | TCP ack | Unrecognised `action` |
| `not_authenticated` | TCP error | Message before `hello` |
| `frame_too_large` | TCP error | Line > 8192 B |
| `timeout` | TCP error | 15 s idle kick |
| `injection_unavailable` | TCP ack | No input backend (Wayland without ydotool/wtype) |
| `injection_failed` | TCP ack | Backend raised while sending keys |
| `rate_limited` | TCP error | Command flood (> 30 cmd/s) |

Command flood protection: >30 `cmd` frames/second sustained for 2 s → `error:"rate_limited"` and further cmds ignored until the rate drops (protects the target app from key-repeat storms).

---

## 5. Desktop config file (`~/.config/slidex/config.json`)

Created on first run; unknown keys ignored; invalid values fall back to defaults with a log warning.

```json
{
  "tcp_port": 8765,
  "udp_port": 8766,
  "discovery_port": 8767,
  "discovery_enabled": false,
  "persist_token": true,
  "bind_address": "0.0.0.0",
  "preferred_ip": null,
  "gain_px_per_rad": 900,
  "invert_x": false,
  "invert_y": false,
  "laser": {"core_px": 6, "glow_px": 26, "color": "#FF2A2A", "opacity": 0.95},
  "smoothing": 0.45,
  "auto_hide_laser_ms": 1000,
  "wayland_backend": "auto",
  "log_level": "INFO"
}
```

`preferred_ip: null` = automatic hotspot-aware ranking (PLAN §2 / `netinfo.rank_interfaces`).

---

## 6. Discovery beacon (optional, `discovery_enabled`)

Broadcast to `255.255.255.255:8767` every 2 s (also to each interface's directed broadcast where determinable):

```json
{"v":1,"magic":"SLIDEX","name":"sajid-desktop","ip":"192.168.43.117","tcp":8765,"udp":8766}
```

* **No token** is ever broadcast — discovery only fills host/ports; the token is still typed manually (or scanned). This keeps a leaked broadcast from granting control.
* Android listens for 3 s on "Find on network", lists unique `(ip, name)` entries, and merges them with manual entry. If the sub-net has no broadcast reachability, manual entry remains.
* Receivers must ignore beacons whose `magic != "SLIDEX"` or `v != 1`.

---

## 7. Compatibility & versioning

* `v` is the protocol major version. Minor additions (new optional fields, new actions, new feature flags) do **not** bump `v`; receivers ignore unknown fields/actions gracefully.
* A v1 desktop must reject a `hello` with `v:2` (`unsupported_version`) rather than guessing.
* Wire compatibility matrix lives here; when the protocol changes, update this file, `protocol.py`, `Protocol.kt`, and add a test in `desktop/tests/test_protocol.py` in the same commit.
