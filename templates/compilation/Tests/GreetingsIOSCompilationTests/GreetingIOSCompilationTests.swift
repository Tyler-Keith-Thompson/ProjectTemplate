import CompilationTesting
import Foundation
import Testing

// Each snippet is type-checked for the arm64 iOS simulator, against Greetings built for it
// (IOS_COMPILATION_TESTS in scripts/modules.py), so it can import UIKit. Only Bazel runs these, on a
// Mac, and nothing records them: write each `diagnostics` closure by hand, run
// `bazel test //Tests/GreetingsIOSCompilationTests`, and copy what a failure reports it got.
@Suite(.compilation(flags: [.languageMode(.v6), .iOSSimulator]))
struct GreetingIOSCompilationTests {
    @Test func `A greeting's text fills a UILabel`() async {
        await assertCompilation {
            """
            import Greetings
            import UIKit

            @MainActor func show(_ greeting: Greeting, in label: UILabel) {
                label.text = greeting.text
            }
            """
        } diagnostics: {
            """

            """
        }
    }

    @Test func `A UILabel takes a greeting's text, not the greeting`() async {
        await assertCompilation {
            """
            import Greetings
            import UIKit

            @MainActor func show(_ greeting: Greeting, in label: UILabel) {
                label.text = greeting
            }
            """
        } diagnostics: {
            """
            import Greetings
            import UIKit

            @MainActor func show(_ greeting: Greeting, in label: UILabel) {
                label.text = greeting
                             ˄
                             ╰─ error: cannot assign value of type 'Greeting' to type 'String'
            }
            """
        }
    }
}

extension SwiftFlag {
    /// Compiles for the target the swift_test names in IOS_SIMULATOR_TARGET, against the iOS
    /// simulator's SDK in the Xcode that Bazel names in DEVELOPER_DIR, the one that built the modules.
    fileprivate static var iOSSimulator: Self {
        let environment = ProcessInfo.processInfo.environment
        // Bazel sets both for every test on a Mac (DEVELOPER_DIR) or for this target alone
        // (IOS_SIMULATOR_TARGET, scripts/modules.py). Without one, every snippet fails on a path or
        // target the compiler rejects, which names what's missing, rather than compiling for the Mac.
        let developer = environment["DEVELOPER_DIR"] ?? "DEVELOPER_DIR-unset"
        return .custom(
            "-sdk", developer + "/Platforms/iPhoneSimulator.platform/Developer/SDKs/iPhoneSimulator.sdk",
            "-target", environment["IOS_SIMULATOR_TARGET"] ?? "IOS_SIMULATOR_TARGET-unset"
        )
    }
}
