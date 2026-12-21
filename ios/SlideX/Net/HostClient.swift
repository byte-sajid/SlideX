import Foundation
import Network
import UIKit

/// Token-authenticated TCP control channel (PROTOCOL §2).
///
/// Owns one connection at a time, reconnects with exponential backoff, sends a
/// heartbeat at the interval the desktop asked for and publishes every state
/// change on the main queue so SwiftUI can render it directly.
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

    private let queue = DispatchQueue(label: "com.slidex.tcp")
    private var connection: NWConnection?
    private var buffer = Data()
    private var target: PairingURI?
    private var heartbeat: DispatchSourceTimer?
    private var retryTask: DispatchWorkItem?
    private var retryDelay: TimeInterval = 1
    private var wantsConnection = false
    private var reconnectAllowed = true
    private var authenticated = false
    private var pingStartedAt: [Int64: Date] = [:]

    // MARK: - Lifecycle

    func start(_ uri: PairingURI) {
        queue.async {
            self.stopLocked(sendBye: false)
            self.target = uri
            self.wantsConnection = true
            self.reconnectAllowed = true
            self.retryDelay = 1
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
        retryTask?.cancel()
        retryTask = nil
        heartbeat?.cancel()
        heartbeat = nil
        if sendBye, authenticated, let connection {
            sendRaw(Wire.byeFrame(), connection)
        }
        connection?.cancel()
        connection = nil
        buffer.removeAll()
        authenticated = false
        pingStartedAt.removeAll()
        publishWelcome(nil)
        publishLatency(0)
        publishLaser(false)
    }

    // MARK: - Connection state

    private func handle(_ newState: NWConnection.State, _ connection: NWConnection) {
        switch newState {
        case .ready:
            retryDelay = 1
            let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0.2"
            sendRaw(Wire.helloFrame(token: target?.token ?? "", device: UIDevice.current.name, appVersion: version), connection)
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

    private func scheduleReconnect() {
        heartbeat?.cancel()
        heartbeat = nil
        connection?.cancel()
        connection = nil
        buffer.removeAll()
        authenticated = false
        guard wantsConnection, reconnectAllowed else { return }
        let delay = retryDelay
        retryDelay = min(retryDelay * 2, 15)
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
            publishWelcome(info)
            publishState(.connected)
            startHeartbeat(info.heartbeatMs, connection)
        case .authError(let code, let message, _):
            reconnectAllowed = false
            publishError("\(message) (\(code))")
            publishState(.failed(message))
            authFailed()
        case .ack(_, let ok, let error):
            if !ok, let error { publishError(error) }
        case .pong(let sentAt, _):
            guard let started = pingStartedAt.removeValue(forKey: sentAt) else { return }
            publishLatency(max(1, Int(Date().timeIntervalSince(started) * 1000)))
        case .laserState(let info):
            publishLaser(info.active)
        case .shutdown:
            publishError("Desktop shut down")
            publishState(.failed("Desktop shut down"))
            scheduleReconnect()
        case .serverError(let code, let message):
            publishError("\(message) (\(code))")
        case .unknown:
            break
        }
    }

    private func authFailed() {
        wantsConnection = false
        connection?.cancel()
        connection = nil
        buffer.removeAll()
        authenticated = false
    }

    private func startHeartbeat(_ intervalMs: Int, _ connection: NWConnection) {
        heartbeat?.cancel()
        let timer = DispatchSource.makeTimerSource(queue: queue)
        let interval = DispatchTimeInterval.milliseconds(max(500, intervalMs))
        timer.schedule(deadline: .now() + .seconds(1), repeating: interval)
        timer.setEventHandler { [weak self, weak connection] in
            guard let self, let connection, connection === self.connection else { return }
            let now = Int64(Date().timeIntervalSince1970 * 1000)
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
