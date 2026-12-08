import CompilationTesting
import Testing

// Each snippet is type-checked by the host's swiftc against the modules this target depends on, and
// the diagnostics it reports are pinned inline. A test with no `diagnostics` closure records them on
// its first run under SwiftPM (`just spm-test --filter GreetingCompilationTests`); review them, then
// commit. Bazel never records: a missing or different snapshot fails.
@Suite(.compilation(flags: [.languageMode(.v6)]))
struct GreetingCompilationTests {
    @Test func `A greeting's name can't change through a let`() async {
        await assertCompilation {
            """
            import Greetings

            func rename(_ greeting: Greeting) {
                greeting.name = "Grace"
            }
            """
        } diagnostics: {
            """
            import Greetings

            func rename(_ greeting: Greeting) {
                greeting.name = "Grace"
                         ˄
                         ╰─ error: cannot assign to property: 'greeting' is a 'let' constant
            }
            """
        }
    }

    @Test func `Greeting(name:) throws EmptyName and nothing else`() async {
        await assertCompilation {
            """
            import Greetings

            func greet(_ name: String) -> String {
                do {
                    return try Greeting(name: name).text
                } catch {
                    let _: EmptyName = error
                    return ""
                }
            }
            """
        } diagnostics: {
            """

            """
        }
    }
}
