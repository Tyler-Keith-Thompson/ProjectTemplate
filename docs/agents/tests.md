# Tests

The house rules for tests in full, with how each is done. `AGENTS.md` has each in a line.

- Swift Testing (`import Testing`, `@Suite`, `@Test`, `#expect`, `#require`). Never XCTest.
- Each test is self-contained and portable: no assertion or setup helpers, not DRY; a test
  copied to another file still works. Shared fixture data in `ProjectNameTestSupport` is tolerated;
  shared assertions are not.
- Test names state the rule they pin ("An empty name throws EmptyName"). <!-- !performance:line -->
- Test names state the rule they pin ("The checked spelling throws EmptyName for an empty name"). <!-- performance:line -->
- **Sociable.** A test runs the real code under test and its real collaborators wherever they are
  fast and deterministic, and mocks only the seams that reach out (network, disk, clock) or that
  it must steer. Inside `withTestContainer { }`, `Container.x.useProduction()` resolves the real
  subject; its seams get mocks.
- **Shape.** Arrange; then act on `sut`; then assert, with a blank line between. Name the values
  `expected…` and `actual`. Where the call itself is the rule, `verify(mock)` pins it:
  `.called(.once)`, or `.called(.never)` for one that must not happen.
- **Deterministic concurrency.** Never sleep to let something happen. Order concurrent work with
  gates the test opens (a stub that awaits a `SingleValueSubject` the test sends) and advance a
  `TestClock`. When the order of nonisolated work matters, give each test its own serial executor
  (Afluent): `let executor: QueueExecutor = .queue(label: "<test>")`, run the body under
  `withTaskExecutorPreference(executor) { … }`, and start each reader with
  `Task(executorPreference: executor) { … }`. That holds the order only while the suite, the test
  and the reader closures are nonisolated (an actor, `@MainActor` included, beats the preference)
  and nothing suspends between a reader's gate and its read. `QueueExecutor` needs Dispatch, so
  such tests sit under `#if canImport(Dispatch)`. Don't use swift-concurrency-extras' <!-- swiftpm:line -->
  `withMainSerialExecutor` in a target `swift test` runs: it swaps a process-wide hook, and since <!-- swiftpm:line -->
  `swift test` runs every target in one process, suites swap it under each other. <!-- swiftpm:line -->
  such tests sit under `#if canImport(Dispatch)`. <!-- !swiftpm:line -->
  A suite that awaits carries `.timeLimit(.minutes(1))`, so a hang fails rather than stalls.
- **Unhappy paths.** Every failure a seam can produce (a timeout, no network, a malformed
  response, a missing resource) has a test of what the caller sees.
- Tests may call underscored and `package` API.
- Test doubles come from [Mockable](https://github.com/Kolos65/Mockable): mark the protocol at the
  seam `@Mockable` and use the generated `Mock<Protocol>` (`given`, `when`, `verify`), registered
  in the test's `withTestContainer { }`, never a hand-written double. Mocks exist only in debug
  builds, so a `PerformanceTests` target never uses one.
- Property tests use swift-property-based (`import PropertyBased`, `propertyCheck`).
- Randomized tests are seeded so a failure reproduces from its seed alone: a SwiftPRNG generator
  drawn through its platform-stable `uniform(in:)`, `integer(in:)` and `bernoulli(_:)`, never the
  standard library's `random(in:using:)`, whose answers may change between Swift releases.
<!-- architecture:begin -->
- **Architecture tests.** `Tests/ArchitectureTests` checks the sources and tests against the rules in
  `AGENTS.md` and `docs/agents/` that StandardByLaws can check, called bylaws: injected clocks and dependencies, hidden
  implementations, state in one value, labelled flags, modules named for what they hold, Swift
  Testing, no real sleeps.
  For DependencyInjection it also checks that factories return protocols and that types hold <!-- app:line -->
  dependencies with an injection macro. <!-- app:line -->
  When a bylaw fails, fix the code. Where it doesn't fit, accept that violation in a baseline, report
  the bylaw as a warning (`.advisory(.labelledFlags)`) or leave it out (`.without(.labelledFlags)`),
  with a comment saying why (`docs/agents/architecture-tests.md`).
<!-- architecture:end -->
