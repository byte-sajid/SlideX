import SwiftUI
import UIKit

struct RootView: View {
    @EnvironmentObject private var session: RemoteSession

    var body: some View {
        Group {
            if let host = session.host {
                RemoteView(host: host, client: session.client)
            } else {
                PairingView()
            }
        }
        .preferredColorScheme(.dark)
        .onReceive(NotificationCenter.default.publisher(for: UIApplication.willResignActiveNotification)) { _ in
            // iOS suspends networking with the app; release the dot instead of
            // leaving the desktop waiting for packets that will never arrive.
            session.appDidEnterBackground()
        }
    }
}

#Preview {
    RootView().environmentObject(RemoteSession())
}
