import Afluent
import DependencyInjection
import GreetingService
import Greetings
import SwiftUI

// It lives in the app rather than a feature module because scripts/modules.py builds feature
// modules for iOS alone (IOS_MODULES); move it into a module once the watch has more than one screen.

/// The watch's one screen: the greeting the service gives for a fixed name.
struct WatchGreetingView: View {
    enum ViewState: Equatable {
        case loading
        case greeting(String)
        case failed
    }

    @ConstructorInjected(Container.greetingService) private var service: GreetingService
    @State private var state = ViewState.loading

    var body: some View {
        content
            .task {
                let outcome: ViewState
                do {
                    outcome = .greeting(try await service.greeting(for: "World").execute().text)
                } catch {
                    outcome = .failed
                }
                if !Task.isCancelled { state = outcome }
            }
    }

    @ViewBuilder private var content: some View {
        switch state {
        case .loading:
            ProgressView()
                .accessibilityLabel("Loading the greeting")
        case .greeting(let text):
            Text(text)
        case .failed:
            Text("No greeting")
        }
    }
}
