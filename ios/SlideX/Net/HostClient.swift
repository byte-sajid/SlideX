import Combine
import Foundation
import Network
import UIKit

/// Token-authenticated TCP control channel (PROTOCOL §2).
///
/// Owns one connection at a time, reconnects with the backoff from PROTOCOL §2.4,
/// sends a heartbeat at the interval the desktop asked for and publishes every
/// state change on the main queue so SwiftUI can render it directly.
final class HostClient: ObservableObject {
    enum State: Equatable {
        case idle
        case connecting
        case connected
        case failed(String)

        var isConnected: Bool {
            if case .connected = self { return true }
            return false
        }
    }

    @Published private(set) var state: State = .idle
    @Published private(set) var welcome: WelcomeInfo?
    @Published private(set) var latencyMs: Int = 0
    @Published private(set) var lastError: String?
    @Published private(set) var laserActive: Bool = false

    /// Called on the network queue for every published state; use it to
    /// suspend/resume motion instead of polling `state`.
    var onStateChange: ((State) -> Void)?

    private let queue = DispatchQueue(label: "com.slidex.tcp")
    private var connection: NWConnection?
    private var buffer = Data()
    private var target: PairingURI?
    private var heartbeat: DispatchSourceTimer?
    private var retryTask: DispatchWorkItem?
    private var helloWatchdog: DispatchWorkItem?
    private var retryAttempt = 0
    private var wantsConnection = false
    private var authenticated = false
    private var lastPongAt: Date?
    private var pingStartedAt: [Int64: Date] = [:]

    /// PROTOCOL §2.4: 0.5, 1, 2, 4, 5 s, then 5 s forever.
    private static let backoff: [TimeInterval] = [0.5, 1, 2, 4, 5]
    private static let pongTimeout: TimeInterval = 6
    private static let helloTimeout: TimeInterval = 5
    private static let shutdownWait: TimeInterval = 5

    // MARK: - Lifecycle

    func start(_ uri: PairingURI) {
        queue.async {
            self.stopLocked(sendBye: false)
            self.target = uri
            self.wantsConnection = true
            self.retryAttempt = 0
            self.openLocked()
        }
    }

    func stop() {
        queue.async {
            self.wantsConnection = false
            self.stopLocked(sendBye: true)
        }
        publishState(.idle)
    }

    private func openLocked() {
        guard wantsConnection, let uri = target else { return }
        publishState(.connecting)
        guard let port = NWEndpoint.Port(rawValue: UInt16(uri.tcpPort)) else { return }
        let connection = NWConnection(host: NWEndpoint.Host(uri.host), port: port, using: .tcp)
        self.connection = connection
        connection.stateUpdateHandler = { [weak self, weak connection] newState in
            guard let self, let connection, connection === self.connection else { return }
            self.handle(newState, connection)
        }
        connection.start(queue: queue)
    }

    private func stopLocked(sendBye: Bool) {
        cancelTimers()
        if sendBye, authenticated, let connection {
            sendRaw(Wire.byeFrame(), connection)
        }
        connection?.cancel()
        connection = nil
        buffer.removeAll()
        authenticated = false
        lastPongAt = nil
        pingStartedAt.removeAll()
        publishWelcome(nil)
        publishLatency(0)
        publishLaser(false)
    }

    private func cancelTimers() {
        retryTask?.cancel()
        retryTask = nil
        helloWatchdog?.cancel()
        helloWatchdog = nil
        heartbeat?.cancel()
        heartbeat = nil
    }

    // MARK: - Connection state

    private func handle(_ newState: NWConnection.State, _ connection: NWConnection) {
        switch newState {
        case .ready:
            let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0.2"
            sendRaw(Wire.helloFrame(token: target?.token ?? "", device: UIDevice.current.name, appVersion: version), connection)
            startHelloWatchdog(connection)
            receive(connection)
        case .waiting(let error):
            // A `waiting` state is usually the Local Network permission prompt
            // or a dropped Wi-Fi route: keep the UI honest instead of failing.
            publishError(describe(error))
            publishState(.connecting)
        case .failed(let error):
            let message = describe(error)
            publishError(message)
            publishState(.failed(message))
            scheduleReconnect()
        case .cancelled:
            break
        default:
            break
        }
    }

    private func startHelloWatchdog(_ connection: NWConnection) {
        helloWatchdog?.cancel()
        let item = DispatchWorkItem { [weak self, weak connection] in
            guard let self, let connection, connection === self.connection, !self.authenticated else { return }
            let message = "Desktop did not answer the handshake"
            self.publishError(message)
            self.publishState(.failed(message))
            self.scheduleReconnect()
        }
        helloWatchdog = item
        queue.asyncAfter(deadline: .now() + Self.helloTimeout, execute: item)
    }

    private func receive(_ connection: NWConnection) {
        connection.receive(minimumIncompleteLength: 1, maximumLength: Wire.maxFrameBytes) { [weak self] data, _, isComplete, error in
            guard let self, connection === self.connection else { return }
            if let data, !data.isEmpty {
                self.consume(data, connection)
            }
            if let error {
                let message = self.describe(error)
                self.publishError(message)
                self.publishState(.failed(message))
                self.scheduleReconnect()
                return
            }
            if isComplete {
                self.publishError("Desktop closed the connection")
                self.publishState(.failed("Desktop closed the connection"))
                self.scheduleReconnect()
                return
            }
            self.receive(connection)
        }
    }

    /// Closes the current socket and comes back after the protocol backoff.
    /// `minimum` is used for the 5 s wait after a desktop `shutdown`.
    private func scheduleReconnect(minimum: TimeInterval = 0) {
        cancelTimers()
        connection?.cancel()
        connection = nil
        buffer.removeAll()
        authenticated = false
        lastPongAt = nil
        guard wantsConnection else { return }

        let step = Self.backoff[min(retryAttempt, Self.backoff.count - 1)]
        retryAttempt += 1
        let delay = max(step, minimum)
        let task = DispatchWorkItem { [weak self] in
            guard let self, self.wantsConnection else { return }
            self.openLocked()
        }
        retryTask = task
        queue.asyncAfter(deadline: .now() + delay, execute: task)
    }

    // MARK: - Frames

    private func consume(_ data: Data, _ connection: NWConnection) {
        buffer.append(data)
        if buffer.count > Wire.maxFrameBytes * 4 {
            buffer.removeAll()
            return
        }
        while let index = buffer.firstIndex(of: 0x0A) {
            let lineData = buffer[buffer.startIndex..<index]
            buffer.removeSubrange(buffer.startIndex...index)
            guard lineData.count <= Wire.maxFrameBytes,
                  let line = String(data: Data(lineData), encoding: .utf8) else { continue }
            if !line.isEmpty {
                handleLine(line, connection)
            }
        }
    }

    private func handleLine(_ line: String, _ connection: NWConnection) {
        guard let message = Wire.parseServerMessage(line) else { return }
        switch message {
        case .welcome(let info):
            authenticated = true
            retryAttempt = 0
            helloWatchdog?.cancel()
            helloWatchdog = nil
            lastPongAt = Date()
            publishWelcome(info)
            publishState(.connected)
            startHeartbeat(info.heartbeatMs, connection)
        case .authError(let code, let message, _):
            // Any auth failure needs a fresh pairing, matching the Android app.
            wantsConnection = false
            reconnectBlocked()
            publishError("\(message) (\(code))")
            publishState(.failed(message))
        case .ack(_, let ok, let error):
            if !ok, let error { publishError(error) }
        case .pong(let sentAt, _):
            lastPongAt = Date()
            guard let started = pingStartedAt.removeValue(forKey: sentAt) else { return }
            publishLatency(max(1, Int(Date().timeIntervalSince(started) * 1000)))
        case .laserState(let info):
            publishLaser(info.active)
        case .shutdown:
            publishError("Desktop shut down")
            publishState(.failed("Desktop shut down"))
            retryAttempt = 0
            scheduleReconnect(minimum: Self.shutdownWait)
        case .serverError(let code, let message):
            publishError("\(message) (\(code))")
        case .unknown:
            break
        }
    }

    private func reconnectBlocked() {
        cancelTimers()
        connection?.cancel()
        connection = nil
        buffer.removeAll()
        authenticated = false
        lastPongAt = nil
    }

    private func startHeartbeat(_ intervalMs: Int, _ connection: NWConnection) {
        heartbeat?.cancel()
        let timer = DispatchSource.makeTimerSource(queue: queue)
        let interval = DispatchTimeInterval.milliseconds(max(500, intervalMs))
        timer.schedule(deadline: .now() + .seconds(1), repeating: interval)
        timer.setEventHandler { [weak self, weak connection] in
            guard let self, let connection, connection === self.connection else { return }
            // PROTOCOL §2.4: no pong for 6 s means the socket is dead.
            if let lastPong = self.lastPongAt, Date().timeIntervalSince(lastPong) > Self.pongTimeout {
                let message = "Heartbeat lost — reconnecting…"
                self.publishError(message)
                self.publishState(.failed(message))
                self.scheduleReconnect()
                return
            }
            let now = Int64(Date().timeIntervalSince1970 * 1000)
            if self.pingStartedAt.count > 16 {
                self.pingStartedAt.removeAll()
            }
            self.pingStartedAt[now] = Date()
            self.sendRaw(Wire.pingFrame(epochMillis: now), connection)
        }
        timer.resume()
        heartbeat = timer
    }

    private func sendRaw(_ line: String, _ connection: NWConnection) {
        guard let data = (line + "\n").data(using: .utf8) else { return }
        connection.send(content: data, completion: .contentProcessed { [weak self] error in
            if let error {
                self?.publishError("Send failed: \(error.localizedDescription)")
            }
        })
    }

    // MARK: - Commands

    func send(_ action: Action) {
        queue.async {
            guard self.authenticated, let connection = self.connection else { return }
            let id = String(UUID().uuidString.prefix(8))
            self.sendRaw(Wire.commandFrame(action: action, id: id), connection)
        }
    }

    // MARK: - Publishing

    private func publishState(_ newState: State) {
        DispatchQueue.main.async { self.state = newState }
        onStateChange?(newState)
    }

    private func publishWelcome(_ info: WelcomeInfo?) {
        DispatchQueue.main.async { self.welcome = info }
    }

    private func publishLatency(_ ms: Int) {
        DispatchQueue.main.async { self.latencyMs = ms }
    }

    private func publishError(_ message: String) {
        DispatchQueue.main.async { self.lastError = message }
    }

    private func publishLaser(_ active: Bool) {
        DispatchQueue.main.async { self.laserActive = active }
    }

    // MARK: - Errors

    private func describe(_ error: NWError) -> String {
        switch error {
        case .posix(let code):
            switch code {
            case .ECONNREFUSED: return "Desktop refused the connection — is SlideX running?"
            case .EPERM: return "Local Network access is off. Enable it in Settings → SlideX."
            case .EHOSTUNREACH, .ENETUNREACH: return "Desktop not reachable — same Wi-Fi?"
            case .ETIMEDOUT: return "Connection timed out"
            default: return "Network error (\(code.rawValue))"
            }
        case .dns:
            return "Cannot resolve the desktop address"
        default:
            return error.localizedDescription
        }
    }
}
