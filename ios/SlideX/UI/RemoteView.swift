import SwiftUI
import UIKit

/// The remote: status, five presentation commands and the laser pad.
struct RemoteView: View {
    let host: PairingURI
    @EnvironmentObject private var session: RemoteSession
    @ObservedObject var client: HostClient

    @State private var showSettings = false

    var body: some View {
        VStack(spacing: 14) {
            header
            commands
            laserPad
            footer
        }
        .padding(18)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
        .background(Theme.background.ignoresSafeArea())
        .onAppear { UIApplication.shared.isIdleTimerDisabled = true }
        .onDisappear { UIApplication.shared.isIdleTimerDisabled = false }
        .sheet(isPresented: $showSettings) {
            SettingsView(host: host)
                .environmentObject(session)
                .presentationDetents([.medium, .large])
        }
    }

    // MARK: - Header

    private var header: some View {
        VStack(spacing: 6) {
            HStack {
                Circle()
                    .fill(statusColor)
                    .frame(width: 9, height: 9)
                Text(statusText)
                    .font(.system(size: 13, weight: .semibold))
                    .foregroundStyle(Theme.text)
                    .lineLimit(1)
                Spacer()
                if case .connected = client.state, client.latencyMs > 0 {
                    Text("\(client.latencyMs) ms")
                        .font(.caption.monospaced())
                        .foregroundStyle(Theme.muted)
                }
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .background(Theme.panel)
            .clipShape(Capsule())
            .overlay(Capsule().stroke(Theme.border, lineWidth: 1))

            if case .failed(let message) = client.state, message != statusText {
                Text(message)
                    .font(.caption2)
                    .foregroundStyle(Theme.accent)
                    .lineLimit(2)
            }
        }
    }

    private var statusColor: Color {
        switch client.state {
        case .connected: return Theme.ok
        case .connecting: return Theme.warn
        case .failed: return Theme.accent
        case .idle: return Theme.muted
        }
    }

    private var statusText: String {
        switch client.state {
        case .connected: return "Connected to \(host.addressLabel)"
        case .connecting: return "Connecting to \(host.addressLabel)…"
        case .failed(let message): return message
        case .idle: return "Disconnected"
        }
    }

    // MARK: - Commands

    private var commands: some View {
        VStack(spacing: 12) {
            command(.next, title: "NEXT", subtitle: "Right arrow", primary: true)
            HStack(spacing: 12) {
                command(.prev, title: "PREV", subtitle: "Left arrow")
                command(.start, title: "START", subtitle: "F5")
            }
            HStack(spacing: 12) {
                command(.black, title: "BLACK", subtitle: "B")
                command(.exit, title: "EXIT", subtitle: "Esc")
            }
        }
        .opacity(client.state.isConnected ? 1 : 0.45)
        .disabled(!client.state.isConnected)
    }

    private func command(_ action: Action, title: String, subtitle: String, primary: Bool = false) -> some View {
        Button {
            session.send(action)
        } label: {
            VStack(spacing: 2) {
                Text(title)
                    .font(.system(size: primary ? 26 : 18, weight: .heavy))
                Text(subtitle)
                    .font(.caption2)
                    .foregroundStyle(primary ? Color.black.opacity(0.6) : Theme.muted)
            }
            .frame(maxWidth: .infinity, minHeight: primary ? 84 : 66)
            .background(primary ? Theme.accent : Theme.panelAlt)
            .foregroundStyle(primary ? Color.black.opacity(0.85) : Theme.text)
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 16, style: .continuous)
                    .stroke(primary ? Color.clear : Theme.border, lineWidth: 1)
            )
        }
        .buttonStyle(.plain)
    }

    // MARK: - Laser

    private var laserPad: some View {
        VStack(spacing: 10) {
            Button {
                session.toggleLaser()
            } label: {
                ZStack {
                    RoundedRectangle(cornerRadius: 20, style: .continuous)
                        .fill(session.laserOn ? Theme.accent.opacity(0.16) : Theme.panelAlt)
                    RoundedRectangle(cornerRadius: 20, style: .continuous)
                        .stroke(session.laserOn ? Theme.accent : Theme.border, lineWidth: session.laserOn ? 2 : 1)
                    VStack(spacing: 6) {
                        Image(systemName: "scope")
                            .font(.system(size: 28, weight: .semibold))
                            .foregroundStyle(session.laserOn ? Theme.accent : Theme.muted)
                        Text(session.laserOn ? "AIMING — TAP TO STOP" : "TAP TO AIM")
                            .font(.system(size: 13, weight: .bold))
                            .tracking(0.8)
                            .foregroundStyle(session.laserOn ? Theme.accent : Theme.text)
                        Text(session.motionAvailable ? "Tilt the phone to move the dot" : "No gyroscope on this device")
                            .font(.caption2)
                            .foregroundStyle(Theme.muted)
                    }
                }
                .frame(maxWidth: .infinity, minHeight: 148)
            }
            .buttonStyle(.plain)
            .disabled(!client.state.isConnected)
            .opacity(client.state.isConnected ? 1 : 0.45)

            if session.laserOn {
                Button("Recenter dot") { session.recenter() }
                    .buttonStyle(SecondaryButtonStyle())
                    .frame(maxWidth: .infinity)
            }
        }
    }

    // MARK: - Footer

    private var footer: some View {
        HStack(spacing: 10) {
            Text(host.addressLabel)
                .font(.caption.monospaced())
                .foregroundStyle(Theme.muted)
            Spacer()
            Button {
                showSettings = true
            } label: {
                Image(systemName: "slider.horizontal.3")
                    .font(.system(size: 16, weight: .semibold))
            }
            .buttonStyle(SecondaryButtonStyle())

            Button("Disconnect") {
                session.forgetHost()
            }
            .buttonStyle(SecondaryButtonStyle())
        }
    }
}
