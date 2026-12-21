import SwiftUI
import UIKit

/// Pairing screen: scan the desktop QR, paste a `slidex://` code, or type the
/// address and the 6-character token by hand.
struct PairingView: View {
    @EnvironmentObject private var session: RemoteSession

    @State private var host = ""
    @State private var token = ""
    @State private var tcpPort = String(Wire.defaultTCPPort)
    @State private var udpPort = String(Wire.defaultUDPPort)
    @State private var error: String?
    @State private var showScanner = false
    @State private var showAdvanced = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                header
                if let recent = session.host {
                    recentCard(recent)
                }
                pairingCard
                helpCard
            }
            .padding(20)
        }
        .background(Theme.background.ignoresSafeArea())
        .sheet(isPresented: $showScanner) {
            scannerSheet
        }
    }

    // MARK: - Sections

    private var header: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text("SlideX")
                .font(.system(size: 30, weight: .bold))
                .foregroundStyle(Theme.text)
            Text("Point the camera at the QR code in the desktop window.")
                .font(.footnote)
                .foregroundStyle(Theme.muted)
        }
    }

    private func recentCard(_ uri: PairingURI) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("LAST DESKTOP")
                .font(.caption2.weight(.bold))
                .tracking(1.2)
                .foregroundStyle(Theme.muted)
            Text(uri.addressLabel)
                .font(.body.monospaced().weight(.semibold))
                .foregroundStyle(Theme.text)
            HStack(spacing: 10) {
                Button("Connect") { session.connect(uri) }
                    .buttonStyle(PrimaryButtonStyle())
                Button("Forget") { session.forgetHost() }
                    .buttonStyle(SecondaryButtonStyle())
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .card()
    }

    private var pairingCard: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("NEW PAIRING")
                .font(.caption2.weight(.bold))
                .tracking(1.2)
                .foregroundStyle(Theme.muted)

            Button {
                showScanner = true
            } label: {
                Label("Scan QR code", systemImage: "qrcode.viewfinder")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(PrimaryButtonStyle())

            Button {
                pasteCode()
            } label: {
                Label("Paste pairing code", systemImage: "doc.on.clipboard")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(SecondaryButtonStyle())

            Divider().overlay(Theme.border)

            Text("Or type it")
                .font(.footnote)
                .foregroundStyle(Theme.muted)

            TextField("Desktop IP, e.g. 192.168.1.20", text: $host)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .keyboardType(.numbersAndPunctuation)
                .padding(12)
                .background(Theme.panelAlt)
                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))

            TextField("6-character code", text: $token)
                .textInputAutocapitalization(.characters)
                .autocorrectionDisabled()
                .font(.body.monospaced())
                .padding(12)
                .background(Theme.panelAlt)
                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))

            DisclosureGroup("Ports", isExpanded: $showAdvanced) {
                HStack(spacing: 12) {
                    TextField("TCP", text: $tcpPort)
                        .keyboardType(.numberPad)
                        .padding(12)
                        .background(Theme.panelAlt)
                        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                    TextField("UDP", text: $udpPort)
                        .keyboardType(.numberPad)
                        .padding(12)
                        .background(Theme.panelAlt)
                        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                }
                .padding(.top, 8)
            }
            .tint(Theme.muted)
            .foregroundStyle(Theme.muted)

            if let error {
                Text(error)
                    .font(.footnote)
                    .foregroundStyle(Theme.accent)
            }

            Button("Connect") { connectTyped() }
                .buttonStyle(PrimaryButtonStyle())
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .card()
    }

    private var helpCard: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("IF IT DOESN'T CONNECT")
                .font(.caption2.weight(.bold))
                .tracking(1.2)
                .foregroundStyle(Theme.muted)
            Text("• Both devices must share a network. Venue Wi-Fi often blocks device-to-device traffic — join the phone's hotspot from the laptop instead.")
            Text("• Allow **SlideX** in the System Settings → Privacy → Local Network prompt.")
            Text("• The code is case-insensitive; no 0, O, 1, I or L.")
        }
        .font(.footnote)
        .foregroundStyle(Theme.muted)
        .frame(maxWidth: .infinity, alignment: .leading)
        .card()
    }

    private var scannerSheet: some View {
        NavigationStack {
            QRScannerView { code in
                showScanner = false
                pair(code: code)
            }
            .ignoresSafeArea()
            .navigationTitle("Scan the desktop QR")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close") { showScanner = false }
                }
            }
        }
    }

    // MARK: - Actions

    private func connectTyped() {
        pair(code: "slidex://\(host):\(tcpPort):\(udpPort):\(token)")
    }

    private func pasteCode() {
        guard let text = UIPasteboard.general.string else {
            error = "Nothing to paste"
            return
        }
        pair(code: text)
    }

    private func pair(code: String) {
        do {
            let uri = try Wire.parseURI(code)
            error = nil
            session.connect(uri)
        } catch {
            self.error = error.localizedDescription
            session.haptic(style: .rigid)
        }
    }
}

struct PrimaryButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 15, weight: .semibold))
            .foregroundStyle(Color.black.opacity(0.85))
            .padding(.vertical, 12)
            .padding(.horizontal, 16)
            .background(Theme.accent.opacity(configuration.isPressed ? 0.75 : 1))
            .clipShape(RoundedRectangle(cornerRadius: 11, style: .continuous))
    }
}

struct SecondaryButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 15, weight: .semibold))
            .foregroundStyle(Theme.text)
            .padding(.vertical, 12)
            .padding(.horizontal, 16)
            .background(Theme.panelAlt.opacity(configuration.isPressed ? 0.6 : 1))
            .clipShape(RoundedRectangle(cornerRadius: 11, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 11, style: .continuous)
                    .stroke(Theme.border, lineWidth: 1)
            )
    }
}
