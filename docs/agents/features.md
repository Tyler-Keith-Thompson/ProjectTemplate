# Adding or changing a feature

## Adding a feature

A feature is done when it has all of these. Copy what its sibling features in the module already
have.

1. **Code and docs.** The implementation, with doc comments per "Docs" in `AGENTS.md`. A new module gets a
   row in `scripts/modules.py`, then `just modules`, the README's module table and the umbrella
   DocC catalog's topic list (``` ``/Module`` ```: a link to another module needs the slash).
2. **Tests** in `Tests/<Module>Tests`:
   - hand-worked cases;
   - edge cases: empty input, one element, the boundaries of every range;
   - every error the code throws, each from the input that causes it; <!-- !performance:line -->
   - `checked:` spellings and their errors; <!-- performance:line -->
   - exit tests for every trap; <!-- performance:line -->
   - a property test against a naive reference (`swift-property-based`).
<!-- mutation:begin -->
   - planted bugs in `scripts/mutants/<Module>.py` for the new code, then `just mutate <Module>`:
     every mutant caught, or a note in the spec on why a survivor is equivalent. A new module
     gets a spec of its own, copied from `Greetings.py`. Each mutant is a Bazel test that runs
     the spec's `TESTS`, simulator targets included, so a mutant in code under
     `#if canImport(UIKit)` is caught there. Commit `scripts/mutants/<Module>.pins.json`, the
     tests that caught each mutant: a later run reruns a mutant only when what its tests are
     built from changed, and then only those tests. A subagent never runs `just mutate` or a suite
     of more than a few minutes: it writes the spec and hands back, and the main session runs them.
<!-- mutation:end -->
<!-- fuzz:begin -->
   - a fuzz target in `Fuzz/Sources/Fuzz<Module>` checking the new code against a model after
     every operation (see `Fuzz/README.md`), then `just fuzz Fuzz<Module>`. A crash becomes a
     test in the module's suite, then its file is deleted.
<!-- fuzz:end -->
<!-- differential:begin -->
   - a differential area where an independent implementation answers the same question
     (`Differential/README.md`, "Adding an area"), then `just diff --module <Module>`. A failure
     becomes a test, then its file is deleted.
<!-- differential:end -->
<!-- explore:begin -->
   - an explorer page (`Explore/README.md`, "Adding a page") where the feature is something a
     reader would want to try, then `just explore` and the page checked from `Explore/dist`.
<!-- explore:end -->
3. **A README example**, if the feature changes how the package is introduced, copied verbatim
   into `Tests/ProjectNameTests`.
<!-- benchmarks:begin -->
4. **A benchmark** in `Benchmarks/Benchmarks/<Module>Benchmarks` (a row in `BENCHMARKS`, then
   `just modules`) where speed matters, starting with a `BASELINE` entry: the hand-written form the code must keep pace with. Measure in
   release, and add a ratio test in `Tests/<Module>Tests/Performance/` where siblings have one.
   Use small inputs in debug builds, because the timing only runs in release.
   Judge a speed change by `just bench-simulated-compare --target <Module>Benchmarks`, and
   re-record the `simulated` baseline it touches (`docs/agents/benchmarks.md`).
<!-- benchmarks:end -->

Watch for these:

- A closure inside `#expect` nested in another closure can run the wrong body, or crash the
  Linux compiler. Put the body in a nested `func`.
- Hoist literals to typed `let`s rather than writing them inline in `#expect`.
- Iterate dictionary keys sorted wherever order is visible.

## What to run

| Change | Run |
|---|---|
| Any library code | `bazel test` for every target in `bazel query 'rdeps(//Tests/..., //Sources/X)'` but the live tests (`LIVE_TESTS`), then `just test-release`; `just live-test` when a live test's code changed |
| `scripts/modules.py` | `just modules`, `just test` (which runs `//:package_swift_test`), `just spm` <!-- swiftpm:line --> |
| `scripts/modules.py` | `just modules`, `just test` <!-- !swiftpm:line --> |
| A fuzzed module | `just fuzz-regress` <!-- fuzz:line --> |
| A module in `DIFFERENTIAL_DEPENDENCIES` | `just diff --module <Module>` <!-- differential:line --> |
| Public API a compile-time test's snippets use, or the Swift version | `just spm-test`, then `just test`; re-record a changed diagnostic and review it (`docs/agents/compilation-tests.md`) <!-- compilation:line --> |
| Any Swift file under `Sources/` or `Tests/`, or StandardByLaws' version | `bazel test //Tests/ArchitectureTests` <!-- architecture:line --> |
| A module in `FIRMWARE_MODULES`, or `Firmware/` | `just firmware` (needs ESP-IDF; say so when it isn't installed) <!-- embedded:line --> |
| `Sources/ProjectNameMCP`, or anything that writes to standard output | `just install`, then `claude mcp list` shows it connected <!-- mcp:line --> |
| A view, or anything a view draws with | `just test` (lint, view and snapshot tests); `just record-snapshots` if it should look different, then review the images <!-- app:line --> |
| `tools/iphone/`, signing, or the phone recipes | `bazel test //tools/iphone:iphone_test`, then `just phone-install` on a connected iPhone <!-- app:line --> |
| `Apps/`, or how screens connect | `just smoke` <!-- app:line -->
| `Apps/ProjectNameWatch`, or a service it uses | `just watch-smoke`, and `bazel test` the service's `<Target>WatchSimulator` and `<Target>WatchDevice` <!-- app:line --><!-- watchos:line --> |
| A view module, or anything a view draws with | `just test` (lint, view and snapshot tests); `just record-snapshots` if it should look different, then review the images; `just spm-test` <!-- views:line --> |
| Integer arithmetic that could overflow, or anything platform-conditional | `just wasi-test -c release --targets XTests` (a 32-bit `Int`) <!-- wasm:line --> |
| Code under `#if os(watchOS)`, `os(tvOS)` or `os(visionOS)`, or `tools/apple_simulator` | `bazel test` the target's `<Target><Stem>Simulator` and `<Target><Stem>Device` (`WATCH_SIMULATOR_TESTS`, `TVOS_SIMULATOR_TESTS`, `VISIONOS_SIMULATOR_TESTS`) <!-- apple_simulator:line --> |
| Public API under `#if` for a platform, `DOCS_PLATFORMS`, or `tools/docc.bzl` | `just docs` on a Mac, which builds every platform's symbol graph <!-- apple_docs:line --> |
| `Benchmarks/`, or an API the benchmarks call | `cd Benchmarks && env -u TOOLCHAINS xcrun --toolchain default swift build -c release` <!-- benchmarks:line --> |
| `Examples/`, or an API the examples call | `just examples-test`, then each `just example-*` the change touches (`just examples` for all) <!-- examples:line --> |
| `Android/`, `scripts/android.py`, or an API the app calls | `just android-test` (needs the Android SDK and an emulator; say so when they aren't installed) <!-- android:line --> |
| Code under `#if os(Windows)`, `NON_WINDOWS_PACKAGES`, `NON_WINDOWS_TARGETS` or `.github/workflows/Windows.yml` | `just windows`, after committing <!-- windows:line --> |
| A change meant to be faster | `just bench-simulated-compare --target <Module>Benchmarks`, not `just bench-compare` <!-- benchmarks:line --> |
