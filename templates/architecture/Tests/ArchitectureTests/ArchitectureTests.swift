import DependencyInjectionBylaws // app:line
import StandardByLaws
import Testing

// Checks this project's code against the owner's conventions, one test case per bylaw. A failure
// names the line and the fix. docs/agents/architecture-tests.md says how to leave a bylaw out.
@Suite("Architecture", .timeLimit(.minutes(1)))
struct ArchitectureTests {
    // The language mode is given because it can't be read from a Package.swift that computes its targets.
    // A tutorial's listings in a DocC catalog aren't compiled, and Bazel doesn't hand them to this test.
    static let sources = Codebase(
        root: .automatic(), including: ["Sources/**"], excluding: ["Sources/**/*.docc/**"], swiftLanguageMode: .v6
    )
    // Compile-failure fixtures break rules on purpose, and Bazel doesn't hand them to this test.
    static let tests = Codebase(
        root: .automatic(), including: ["Tests/**"], excluding: ["Tests/CompileFailures/**"], swiftLanguageMode: .v6
    )

    @Test("The sources follow the bylaws", arguments: [Bylaw].generic.rules(for: sources)) // !app:line
    @Test("The sources follow the bylaws", arguments: ([Bylaw].generic + [Bylaw].dependencyInjection).rules(for: sources)) // app:line
    func sourcesFollow(_ bylaw: Rule) async throws {
        try await bylaw.report()
    }

    @Test("The tests follow the bylaws", arguments: [Bylaw].tests.rules(for: tests))
    func testsFollow(_ bylaw: Rule) async throws {
        try await bylaw.report()
    }

    // Every bylaw passes on a codebase with no files, so these two pin that each one was read. Name a
    // module of your own, and its tests, once they replace the Greetings example.

    @Test("The sources checked are this project's modules")
    func readsTheSources() async throws {
        let expected = ["/Sources/Greetings/Greeting.swift", "/Sources/ProjectName/ProjectName.swift"]

        let actual = try await Self.sources.files.map(\.path)

        for file in expected {
            #expect(actual.contains { $0.hasSuffix(file) }, "\(file) is missing from \(actual)")
        }
    }

    @Test("The tests checked are this project's test targets")
    func readsTheTests() async throws {
        let expected = ["/Tests/ArchitectureTests/ArchitectureTests.swift", "/Tests/GreetingsTests/GreetingTests.swift"]

        let actual = try await Self.tests.files.map(\.path)

        for file in expected {
            #expect(actual.contains { $0.hasSuffix(file) }, "\(file) is missing from \(actual)")
        }
    }
}
