import Foundation

/// User-tunable motion settings, persisted as JSON in `UserDefaults`.
struct AppSettings: Codable, Equatable {
    var sensitivity: Double = 1.0
    var deadzone: Double = 0.035
    var invertX: Bool = false
    var invertY: Bool = false
    var haptics: Bool = true

    func sanitized() -> AppSettings {
        var copy = self
        copy.sensitivity = min(max(sensitivity, 0.2), 4.0)
        copy.deadzone = min(max(deadzone, 0.0), 0.3)
        return copy
    }
}

enum Store {
    private static let settingsKey = "slidex.settings"
    private static let hostKey = "slidex.host"

    static func loadSettings() -> AppSettings {
        guard let data = UserDefaults.standard.data(forKey: settingsKey),
              let decoded = try? JSONDecoder().decode(AppSettings.self, from: data) else {
            return AppSettings()
        }
        return decoded.sanitized()
    }

    static func save(_ settings: AppSettings) {
        guard let data = try? JSONEncoder().encode(settings.sanitized()) else { return }
        UserDefaults.standard.set(data, forKey: settingsKey)
    }

    static func loadHost() -> PairingURI? {
        guard let data = UserDefaults.standard.data(forKey: hostKey),
              let decoded = try? JSONDecoder().decode(PairingURI.self, from: data),
              Wire.isValidIPv4(decoded.host),
              Wire.isValidToken(decoded.token),
              decoded.tcpPort != decoded.udpPort else {
            return nil
        }
        return decoded
    }

    static func save(_ host: PairingURI?) {
        guard let host, let data = try? JSONEncoder().encode(host) else {
            UserDefaults.standard.removeObject(forKey: hostKey)
            return
        }
        UserDefaults.standard.set(data, forKey: hostKey)
    }
}
