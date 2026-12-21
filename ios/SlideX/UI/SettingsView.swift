import SwiftUI

struct SettingsView: View {
    let host: PairingURI

    @EnvironmentObject private var session: RemoteSession
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section("Motion") {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Sensitivity \(session.settings.sensitivity, specifier: "%.2f")")
                            .font(.footnote)
                        Slider(value: binding(\.sensitivity), in: 0.2...4.0)
                            .tint(Theme.accent)
                    }
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Deadzone \(session.settings.deadzone, specifier: "%.3f")")
                            .font(.footnote)
                        Slider(value: binding(\.deadzone), in: 0.0...0.2)
                            .tint(Theme.accent)
                    }
                    Toggle("Invert horizontal", isOn: binding(\.invertX))
                    Toggle("Invert vertical", isOn: binding(\.invertY))
                    Toggle("Haptics", isOn: binding(\.haptics))
                }

                Section("About") {
                    LabeledContent("Desktop", value: host.addressLabel)
                    LabeledContent("App version", value: appVersion)
                    if !session.motionAvailable {
                        Text("This device reports no gyroscope, so the laser cannot move. Buttons still work.")
                            .font(.footnote)
                            .foregroundStyle(Theme.warn)
                    }
                    Text("iOS suspends SlideX when it leaves the screen, so the remote works while it is visible.")
                        .font(.footnote)
                        .foregroundStyle(Theme.muted)
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.background)
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
    }

    private var appVersion: String {
        Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0.2"
    }

    private func binding<T>(_ keyPath: WritableKeyPath<AppSettings, T>) -> Binding<T> {
        Binding(
            get: { session.settings[keyPath: keyPath] },
            set: { value in
                var copy = session.settings
                copy[keyPath: keyPath] = value
                session.update(settings: copy)
            }
        )
    }
}
