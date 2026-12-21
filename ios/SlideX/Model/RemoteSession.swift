import SwiftUI
import UIKit

/// Glue between the paired host, the TCP client, CoreMotion and the UDP sender.
///
/// Mirrors the Android `ConnectionManager`: the laser toggle survives a dropped
/// link, motion is suspended while disconnected and re-armed exactly once per
/// reconnection (PROTOCOL §3.3), never on every heartbeat.
@MainActor
final class RemoteSession: ObservableObject {
    @Published private(set) var host: PairingURI?
    @Published private(set) var laserOn = false
    @Published private(set) var motionAvailable = false
    @Published private(set) var settings: AppSettings

    let client = HostClient()

    private let engine = MotionEngine()
    private let sender = MotionSender()

    init() {
        host = Store.loadHost()
        settings = Store.loadSettings()
        motionAvailable = engine.available
        client.onStateChange = { [weak self] state in
            Task { @MainActor in
                self?.hostStateChanged(state)
            }
        }
    }

    // MARK: - Pairing

    func connect(_ uri: PairingURI) {
        host = uri
        Store.save(uri)
        client.start(uri)
    }

    func disconnect() {
        setLaser(false)
        client.stop()
    }

    func forgetHost() {
        disconnect()
        host = nil
        Store.save(nil)
    }

    // MARK: - Commands

    func send(_ action: Action) {
        client.send(action)
        haptic(style: action == .exit ? .medium : .light)
    }

    func toggleLaser() {
        setLaser(!laserOn)
    }

    func setLaser(_ active: Bool) {
        guard active != laserOn else { return }
        guard let host else { return }
        laserOn = active
        client.send(active ? .laserOn : .laserOff)
        haptic(style: active ? .medium : .light)
        if active {
            startStreaming(host)
        } else {
            stopStreaming()
        }
    }

    func recenter() {
        sender.send(dx: 0, dy: 0, center: true)
        haptic(style: .medium)
    }

    // MARK: - Motion

    private func startStreaming(_ host: PairingURI) {
        guard sender.open(host: host.host, port: host.udpPort, token: host.token) else { return }
        // PROTOCOL §3.3: cmd laser_on first, then one CENTER packet (seq 0),
        // then the ~60 Hz stream.
        sender.send(dx: 0, dy: 0, center: true)
        engine.start(settings: settings) { [weak self] dx, dy in
            self?.sender.send(dx: dx, dy: dy)
        }
    }

    private func stopStreaming() {
        engine.stop()
        sender.close()
    }

    private func hostStateChanged(_ state: HostClient.State) {
        switch state {
        case .connected:
            // Re-arm a held laser on the reconnect edge only.
            guard laserOn, let host else { return }
            client.send(.laserOn)
            startStreaming(host)
        case .failed, .idle:
            // Connecting/backoff: stop pushing datagrams into a dead session.
            stopStreaming()
        case .connecting:
            break
        }
    }

    // MARK: - Settings

    func update(settings newValue: AppSettings) {
        settings = newValue.sanitized()
        Store.save(settings)
        engine.update(settings: settings)
    }

    func haptic(style: UIImpactFeedbackGenerator.FeedbackStyle = .light) {
        guard settings.haptics else { return }
        UIImpactFeedbackGenerator(style: style).impactOccurred()
    }

    // MARK: - Lifecycle

    /// iOS suspends the app in the background, so the laser must be released
    /// instead of pretending to keep streaming.
    func appDidEnterBackground() {
        setLaser(false)
        stopStreaming()
    }
}
