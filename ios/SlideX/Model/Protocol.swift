import Foundation

/// Raised when a scanned or typed pairing code does not follow PROTOCOL §1.
struct InvalidPairingURI: LocalizedError {
    let reason: String

    var errorDescription: String? { reason }
}

struct PairingURI: Equatable, Codable {
    let host: String
    let tcpPort: Int
    let udpPort: Int
    let token: String

    var stringValue: String { "slidex://\(host):\(tcpPort):\(udpPort):\(token)" }
    var addressLabel: String { "\(host):\(tcpPort)" }
}

enum Action: String, Equatable {
    case next
    case prev
    case start
    case exit
    case black
    case laserOn = "laser_on"
    case laserOff = "laser_off"
    case recenter
    case stop
}

struct WelcomeInfo: Equatable {
    let session: String
    let server: String
    let version: String
    let os: String
    let screenWidth: Int
    let screenHeight: Int
    let features: [String]
    let heartbeatMs: Int
    let maxDeltaRad: Double

    func supports(_ feature: String) -> Bool { features.contains(feature) }
}

struct LaserStateInfo: Equatable {
    let active: Bool
    let clients: Int
    let backend: String
}

/// Server → client messages (PROTOCOL §2.1). Unknown types stay parseable so a
/// newer desktop can add frames without breaking this build.
enum ServerMessage: Equatable {
    case welcome(WelcomeInfo)
    case authError(code: String, message: String, retryAfterMs: Int)
    case ack(id: String, ok: Bool, error: String?)
    case pong(t: Int64, serverT: Int64)
    case laserState(LaserStateInfo)
    case serverError(code: String, message: String)
    case shutdown
    case unknown(String)
}

/// Wire-format mirror of `desktop/slidex/net/protocol.py`. Frozen at v1.
enum Wire {
    static let version = 1
    static let defaultTCPPort = 8765
    static let defaultUDPPort = 8766
    static let tokenLength = 6
    static let maxFrameBytes = 8192
    static let motionPacketBytes = 20
    static let flagLaserActive: UInt8 = 0x01
    static let flagCenter: UInt8 = 0x02
    static let tokenAlphabet = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"

    private static let scheme = "slidex://"
    private static let tokenPattern = "^[2-9A-HJKMNP-Z]{6}$"

    // MARK: - Tokens and addresses

    static func normalizeToken(_ raw: String) -> String {
        raw.trimmingCharacters(in: .whitespacesAndNewlines).uppercased()
    }

    static func isValidToken(_ raw: String) -> Bool {
        normalizeToken(raw).range(of: tokenPattern, options: .regularExpression) != nil
    }

    static func isValidIPv4(_ value: String) -> Bool {
        let parts = value.split(separator: ".", omittingEmptySubsequences: false)
        guard parts.count == 4 else { return false }
        var octets = [Int]()
        for part in parts {
            guard (1...3).contains(part.count), part.allSatisfy(\.isNumber) else { return false }
            if part.count > 1 && part.hasPrefix("0") { return false }
            guard let number = Int(part), (0...255).contains(number) else { return false }
            octets.append(number)
        }
        if octets.allSatisfy({ $0 == 0 }) { return false }
        if octets[0] == 127 { return false }
        if (224...239).contains(octets[0]) { return false }
        return true
    }

    // MARK: - Pairing URI

    static func parseURI(_ raw: String) throws -> PairingURI {
        let text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard text.lowercased().hasPrefix(scheme) else {
            throw InvalidPairingURI(reason: "Not a SlideX code")
        }
        let rest = String(text.dropFirst(scheme.count))
        guard !rest.isEmpty, !rest.contains(where: \.isWhitespace) else {
            throw InvalidPairingURI(reason: "Malformed pairing code")
        }
        if rest.hasSuffix("/") || rest.contains("?") || rest.contains("#") {
            throw InvalidPairingURI(reason: "Unexpected URI suffix")
        }
        let parts = rest.split(separator: ":", omittingEmptySubsequences: false)
        guard parts.count == 4 else {
            throw InvalidPairingURI(reason: "Malformed pairing code")
        }

        let host = String(parts[0])
        guard isValidIPv4(host) else {
            throw InvalidPairingURI(reason: "Invalid IP address")
        }
        let tcpPort = try parsePort(String(parts[1]), label: "TCP")
        let udpPort = try parsePort(String(parts[2]), label: "UDP")
        guard tcpPort != udpPort else {
            throw InvalidPairingURI(reason: "TCP and UDP ports must differ")
        }
        let token = normalizeToken(String(parts[3]))
        guard isValidToken(token) else {
            throw InvalidPairingURI(reason: "Invalid session token")
        }
        return PairingURI(host: host, tcpPort: tcpPort, udpPort: udpPort, token: token)
    }

    private static func parsePort(_ value: String, label: String) throws -> Int {
        guard (1...5).contains(value.count), value.allSatisfy(\.isNumber),
              let port = Int(value), (1...65535).contains(port) else {
            throw InvalidPairingURI(reason: "Invalid \(label) port")
        }
        return port
    }

    // MARK: - Frames

    static func helloFrame(token: String, device: String, appVersion: String) -> String {
        jsonString([
            "v": version,
            "type": "hello",
            "token": normalizeToken(token),
            "device": String(device.prefix(64)),
            "app": appVersion,
            "udp": true,
        ])
    }

    static func commandFrame(action: Action, id: String?, ack: Bool = true) -> String {
        var frame: [String: Any] = ["v": version, "type": "cmd", "action": action.rawValue]
        if let id { frame["id"] = String(id.prefix(32)) }
        if ack { frame["ack"] = true }
        return jsonString(frame)
    }

    static func pingFrame(epochMillis: Int64) -> String {
        jsonString(["v": version, "type": "ping", "t": epochMillis])
    }

    static func byeFrame() -> String {
        jsonString(["v": version, "type": "bye"])
    }

    // MARK: - Motion packet (PROTOCOL §3.3, little-endian)

    static func encodeMotion(token: String, seq: Int, dx: Float, dy: Float, flags: UInt8) -> [UInt8] {
        var bytes = [UInt8](repeating: 0, count: motionPacketBytes)
        bytes[0] = 0x53 // "S"
        bytes[1] = 0x42 // "B"
        bytes[2] = UInt8(version)
        bytes[3] = flags
        let tokenBytes = Array(token.utf8.prefix(tokenLength))
        for (index, byte) in tokenBytes.enumerated() {
            bytes[4 + index] = byte
        }
        let sequence = UInt16(truncatingIfNeeded: seq)
        bytes[10] = UInt8(sequence & 0xFF)
        bytes[11] = UInt8((sequence >> 8) & 0xFF)
        let dxBits = dx.bitPattern
        bytes[12] = UInt8(dxBits & 0xFF)
        bytes[13] = UInt8((dxBits >> 8) & 0xFF)
        bytes[14] = UInt8((dxBits >> 16) & 0xFF)
        bytes[15] = UInt8((dxBits >> 24) & 0xFF)
        let dyBits = dy.bitPattern
        bytes[16] = UInt8(dyBits & 0xFF)
        bytes[17] = UInt8((dyBits >> 8) & 0xFF)
        bytes[18] = UInt8((dyBits >> 16) & 0xFF)
        bytes[19] = UInt8((dyBits >> 24) & 0xFF)
        return bytes
    }

    static func decodeMotion(_ bytes: [UInt8]) -> (version: Int, flags: UInt8, token: String, seq: Int, dx: Float, dy: Float)? {
        guard bytes.count == motionPacketBytes, bytes[0] == 0x53, bytes[1] == 0x42 else { return nil }
        let tokenBytes = Array(bytes[4..<10])
        let token = String(decoding: tokenBytes, as: UTF8.self)
            .trimmingCharacters(in: CharacterSet(charactersIn: "\0"))
        let seq = Int(bytes[10]) | (Int(bytes[11]) << 8)
        let dxBits = UInt32(bytes[12]) | (UInt32(bytes[13]) << 8) | (UInt32(bytes[14]) << 16) | (UInt32(bytes[15]) << 24)
        let dyBits = UInt32(bytes[16]) | (UInt32(bytes[17]) << 8) | (UInt32(bytes[18]) << 16) | (UInt32(bytes[19]) << 24)
        return (Int(bytes[2]), bytes[3], token, seq, Float(bitPattern: dxBits), Float(bitPattern: dyBits))
    }

    // MARK: - Parsing

    static func parseServerMessage(_ line: String) -> ServerMessage? {
        guard let data = line.data(using: .utf8),
              let object = try? JSONSerialization.jsonObject(with: data),
              let frame = object as? [String: Any] else {
            return nil
        }

        switch string(frame, "type") {
        case "welcome":
            let screen = frame["screen"] as? [String: Any]
            return .welcome(WelcomeInfo(
                session: string(frame, "session"),
                server: string(frame, "server", "SlideX"),
                version: string(frame, "version"),
                os: string(frame, "os"),
                screenWidth: integer(screen, "width"),
                screenHeight: integer(screen, "height"),
                features: (frame["features"] as? [Any])?.compactMap { $0 as? String } ?? [],
                heartbeatMs: min(max(integer(frame, "heartbeat_ms", 2000), 500), 10_000),
                maxDeltaRad: min(max(double(frame, "max_delta_rad", 0.35), 0.05), 1.5)
            ))
        case "auth_error":
            return .authError(
                code: string(frame, "code", "bad_token"),
                message: string(frame, "message", "Authentication failed"),
                retryAfterMs: integer(frame, "retry_after_ms", 5000)
            )
        case "ack":
            let error = string(frame, "error")
            return .ack(
                id: string(frame, "id"),
                ok: boolean(frame, "ok"),
                error: error.isEmpty ? nil : error
            )
        case "pong":
            return .pong(t: int64(frame, "t"), serverT: int64(frame, "server_t"))
        case "state":
            return .laserState(LaserStateInfo(
                active: boolean(frame, "laser"),
                clients: integer(frame, "clients"),
                backend: string(frame, "input_backend")
            ))
        case "error":
            return .serverError(code: string(frame, "code"), message: string(frame, "message"))
        case "shutdown":
            return .shutdown
        default:
            return .unknown(string(frame, "type"))
        }
    }

    // MARK: - Helpers

    private static func jsonString(_ object: [String: Any]) -> String {
        guard let data = try? JSONSerialization.data(withJSONObject: object, options: []),
              let text = String(data: data, encoding: .utf8) else {
            return "{}"
        }
        return text
    }

    private static func string(_ frame: [String: Any]?, _ key: String, _ fallback: String = "") -> String {
        frame?[key] as? String ?? fallback
    }

    private static func integer(_ frame: [String: Any]?, _ key: String, _ fallback: Int = 0) -> Int {
        if let number = frame?[key] as? NSNumber { return number.intValue }
        if let text = frame?[key] as? String, let value = Int(text) { return value }
        return fallback
    }

    private static func int64(_ frame: [String: Any]?, _ key: String) -> Int64 {
        if let number = frame?[key] as? NSNumber { return number.int64Value }
        if let text = frame?[key] as? String, let value = Int64(text) { return value }
        return 0
    }

    private static func double(_ frame: [String: Any]?, _ key: String, _ fallback: Double) -> Double {
        if let number = frame?[key] as? NSNumber { return number.doubleValue }
        if let text = frame?[key] as? String, let value = Double(text) { return value }
        return fallback
    }

    private static func boolean(_ frame: [String: Any]?, _ key: String) -> Bool {
        if let number = frame?[key] as? NSNumber { return number.boolValue }
        if let text = frame?[key] as? String { return text == "true" || text == "1" }
        return false
    }
}
