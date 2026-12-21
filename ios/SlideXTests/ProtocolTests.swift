import XCTest
@testable import SlideX

final class ProtocolTests: XCTestCase {
    func testParsesValidURI() throws {
        let uri = try Wire.parseURI("slidex://192.168.1.20:8765:8766:K7M2QX")
        XCTAssertEqual(uri.host, "192.168.1.20")
        XCTAssertEqual(uri.tcpPort, 8765)
        XCTAssertEqual(uri.udpPort, 8766)
        XCTAssertEqual(uri.token, "K7M2QX")
        XCTAssertEqual(uri.stringValue, "slidex://192.168.1.20:8765:8766:K7M2QX")
    }

    func testNormalizesLowercaseToken() throws {
        let uri = try Wire.parseURI("slidex://192.168.1.20:8765:8766:k7m2qx")
        XCTAssertEqual(uri.token, "K7M2QX")
    }

    func testRejectsHostnameAndBadPorts() {
        XCTAssertThrowsError(try Wire.parseURI("slidex://example.com:8765:8766:K7M2QX"))
        XCTAssertThrowsError(try Wire.parseURI("slidex://192.168.1.20:8765:8765:K7M2QX"))
        XCTAssertThrowsError(try Wire.parseURI("slidex://192.168.1.20:0:8766:K7M2QX"))
        XCTAssertThrowsError(try Wire.parseURI("https://192.168.1.20:8765:8766:K7M2QX"))
        XCTAssertThrowsError(try Wire.parseURI("slidex://192.168.1.20:8765:8766:TOKEN!"))
    }

    func testRejectsLoopbackAndMulticast() {
        XCTAssertFalse(Wire.isValidIPv4("127.0.0.1"))
        XCTAssertFalse(Wire.isValidIPv4("0.0.0.0"))
        XCTAssertFalse(Wire.isValidIPv4("224.0.0.1"))
        XCTAssertFalse(Wire.isValidIPv4("192.168.01.2"))
        XCTAssertTrue(Wire.isValidIPv4("192.168.1.2"))
    }

    func testMotionPacketLayout() throws {
        let bytes = Wire.encodeMotion(token: "K7M2QX", seq: 1, dx: 1.5, dy: -2.0, flags: Wire.flagLaserActive)
        XCTAssertEqual(bytes.count, Wire.motionPacketBytes)
        XCTAssertEqual(bytes[0], 0x53)
        XCTAssertEqual(bytes[1], 0x42)
        XCTAssertEqual(bytes[2], 1)
        XCTAssertEqual(bytes[3], Wire.flagLaserActive)
        XCTAssertEqual(String(decoding: bytes[4..<10], as: UTF8.self), "K7M2QX")

        let decoded = try XCTUnwrap(Wire.decodeMotion(bytes))
        XCTAssertEqual(decoded.seq, 1)
        XCTAssertEqual(decoded.token, "K7M2QX")
        XCTAssertEqual(decoded.dx, 1.5, accuracy: 1e-6)
        XCTAssertEqual(decoded.dy, -2.0, accuracy: 1e-6)
    }

    func testWelcomeParsing() throws {
        let line = #"{"v":1,"type":"welcome","session":"9f3c1a","server":"SlideX","version":"1.0.2","os":"linux","screen":{"x":0,"y":0,"width":1920,"height":1080},"features":["laser","udp","volume"],"heartbeat_ms":2000,"max_delta_rad":0.35}"#
        let message = try XCTUnwrap(Wire.parseServerMessage(line))
        guard case .welcome(let info) = message else {
            return XCTFail("expected welcome, got \(message)")
        }
        XCTAssertEqual(info.session, "9f3c1a")
        XCTAssertEqual(info.screenWidth, 1920)
        XCTAssertEqual(info.features, ["laser", "udp", "volume"])
        XCTAssertTrue(info.supports("udp"))
        XCTAssertEqual(info.heartbeatMs, 2000)
    }

    func testAuthErrorAndUnknownTypes() throws {
        let auth = try XCTUnwrap(Wire.parseServerMessage(#"{"v":1,"type":"auth_error","code":"bad_token","message":"Bad token"}"#))
        guard case .authError(let code, _, _) = auth else {
            return XCTFail("expected auth_error")
        }
        XCTAssertEqual(code, "bad_token")

        let unknown = try XCTUnwrap(Wire.parseServerMessage(#"{"v":1,"type":"timer","running":true}"#))
        guard case .unknown(let type) = unknown else {
            return XCTFail("newer frames must stay parseable")
        }
        XCTAssertEqual(type, "timer")
    }

    func testCommandFrame() {
        let frame = Wire.commandFrame(action: .next, id: "abc123")
        XCTAssertTrue(frame.contains("\"action\":\"next\""))
        XCTAssertTrue(frame.contains("\"type\":\"cmd\""))
        XCTAssertTrue(frame.contains("\"ack\":true"))
    }

    func testSmoothingDeadzoneAndUprightMapping() {
        XCTAssertEqual(Smoothing.applyDeadzone(0.01, deadzone: 0.035), 0)
        XCTAssertEqual(Smoothing.applyDeadzone(0.5, deadzone: 0.035), 0.5)

        let (yaw, pitch) = Smoothing.screenRates(
            wx: 0.1, wy: 0.2, wz: 0.3,
            gravity: (0, 9.81, 0), hasGravity: true
        )
        XCTAssertEqual(yaw, 0.2, accuracy: 1e-9)
        XCTAssertEqual(pitch, 0.1, accuracy: 1e-9)

        let (dx, dy) = Smoothing.gyroToScreen(yaw: 0.2, pitch: 0.1, invertX: false, invertY: false)
        XCTAssertEqual(dx, -0.2, accuracy: 1e-9)
        XCTAssertEqual(dy, 0.1, accuracy: 1e-9)
    }
}
