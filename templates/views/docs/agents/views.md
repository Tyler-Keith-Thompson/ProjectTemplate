# Views

Some modules hold SwiftUI views. The template's example is `GreetingsUI` (`GreetingCard`, a view
of a `Greeting`), to be replaced by the project's first real view module. View modules are ordinary
library modules: in `MODULES` and Package.swift, and in the umbrella module when the package has
one, built for macOS by Bazel and for every platform by SwiftPM.

- **Linux builds them empty.** SwiftUI is on Apple platforms alone, and CI builds on Linux, as can <!-- ci:line -->
  anyone who depends on the package, so a view module's sources sit under <!-- ci:line -->
- **Linux builds them empty.** SwiftUI is on Apple platforms alone, and anyone who depends on the <!-- !ci:line -->
  package can build it on Linux, so a view module's sources sit under <!-- !ci:line -->
  `#if canImport(SwiftUI)` and its tests under `#if os(macOS)`. The view-test packages
  (ViewInspector, SnapshotTesting, IssueReporting) are in `APPLE_ONLY_PACKAGES`, so Package.swift
  declares them on an Apple host alone and Linux builds none of them, and a test target of views alone is in `APPLE_ONLY_TESTS`, so Bazel skips it off
  macOS rather than fail a run of no tests.
  The DocC workflow runs on macOS, so the published site documents the views; the rest of CI <!-- ci:line -->
  stays on Linux. <!-- ci:line -->
- **A view is a function of its input.** It takes values (`GreetingCard(greeting:)`), keeps what
  it changes itself in `@State`, and holds no services: a view that needs one takes a closure or a
  value from the caller. When a screen can show several things, its state is one enum with a case
  per thing (`docs/agents/code.md`, Seams and composition). A module that grows a seam (network, disk, clock) puts it behind
  a protocol as that section says, in a module of its own below the views.
- **View tests** use ViewInspector on the Mac: host the view (`ViewHosting.host`), act through
  `sut.inspection.inspect` (`tap`, `setInput`), then inspect what it shows. They run `@MainActor`
  and `.serialized`, without `withMainSerialExecutor`: `swift test` runs them too, in one process
  with every other target (`docs/agents/tests.md`, Deterministic concurrency). The view's `let inspection = Inspection<Self>()` and its `.onReceive` are the
  one hook production code carries for tests; the test target makes `Inspection` an
  `InspectionEmissary`. To run them in the simulators as well, guard them with
  `#if canImport(ViewInspector)` and list the target in `SIMULATOR_TESTS` for iOS, and for watchOS,
  tvOS and visionOS in their tables and `HOSTED_SIMULATOR_TESTS` (`docs/agents/module-graph.md`).
  The snapshot tests stay the Mac's, and the simulator builds leave SnapshotTesting out. A
  presentation macOS lacks (a full-screen cover) is tested under `#if !os(macOS)`.
- **Snapshot tests** pin how each state renders, in light and dark: `ImageRenderer` draws the view
  in the color scheme the test sets, and `assertSnapshot` compares it with the reference in
  `__Snapshots__` beside the test (Bazel puts them in the test's runfiles). macOS doesn't scale
  text with Dynamic Type, so the Mac pins no Dynamic Type sizes. `ImageRenderer` draws SwiftUI's
  own views; one that wraps AppKit (`NSViewRepresentable`) renders as a placeholder, so host that
  one in an `NSWindow` and snapshot the `NSHostingView`. A snapshot is worth only what a person
  reads in it, so look at every recorded image before committing it. After a change to how a view
  looks, `just record-snapshots`, then review the changed images in `git diff`.
- **Accessibility**: every control has an `accessibilityLabel`; an image that only decorates is
  `accessibilityHidden(true)`; rows that read as one item combine (`.accessibilityElement(children:
  .combine)`); animations respect `accessibilityReduceMotion`; sizes that should grow with text use
  `@ScaledMetric`, and fonts are text styles (`.title`), never fixed sizes. `just lint` runs
  a11y-check over the views.
- `just lint` (SwiftLint, `--strict`, `.swiftlint.yml` plus `.swiftlint-tests.yml` for tests) must
  pass; fix the code rather than disable a rule inline.
