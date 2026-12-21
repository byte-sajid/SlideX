import SwiftUI

enum Theme {
    static let background = Color(red: 0.043, green: 0.051, blue: 0.063)
    static let panel = Color(red: 0.078, green: 0.094, blue: 0.114)
    static let panelAlt = Color(red: 0.106, green: 0.129, blue: 0.161)
    static let border = Color(red: 0.141, green: 0.173, blue: 0.208)
    static let text = Color(red: 0.910, green: 0.929, blue: 0.949)
    static let muted = Color(red: 0.561, green: 0.627, blue: 0.682)
    static let accent = Color(red: 1.0, green: 0.231, blue: 0.188)
    static let ok = Color(red: 0.208, green: 0.780, blue: 0.349)
    static let warn = Color(red: 1.0, green: 0.690, blue: 0.125)
}

struct CardBackground: ViewModifier {
    func body(content: Content) -> some View {
        content
            .padding(16)
            .background(Theme.panel)
            .clipShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 16, style: .continuous)
                    .stroke(Theme.border, lineWidth: 1)
            )
    }
}

extension View {
    func card() -> some View { modifier(CardBackground()) }
}
