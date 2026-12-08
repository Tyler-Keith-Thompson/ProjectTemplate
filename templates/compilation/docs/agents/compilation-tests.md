# Compile-time tests

A compile-time test checks what the compiler says about a snippet of Swift: that code using the
package compiles, or that misuse fails with the diagnostics you meant it to (an unavailable
overload, a typed `throws`, a macro's error). They use
[swift-compilation-testing](https://github.com/pointfreeco/swift-compilation-testing)'s
`assertCompilation`, which type-checks the snippet with the host's `swiftc` and pins every
diagnostic inline in the test, as an inline snapshot. `Tests/GreetingsCompilationTests` is the
example.

## Adding one

1. Put the test in a test target that depends on `swift-compilation-testing/CompilationTesting`
   (`COMPILATION_TESTING` in `scripts/modules.py`), beside the modules its snippets import. Use
   `GreetingsCompilationTests`'s row as the model; a new target needs `just modules`.
2. Write the test with no `diagnostics` closure:

   ```swift
   @Test func `Greeting(name:) throws EmptyName and nothing else`() async {
       await assertCompilation {
           """
           import Greetings
           ...
           """
       }
   }
   ```

3. Record it under SwiftPM: `just spm-test --filter <Suite>` writes the diagnostics into the test
   as a `diagnostics:` closure, an empty one when the snippet compiles cleanly, and fails that run.
   Read what it wrote: the closure is the rule the test pins.
4. `just spm-test --filter <Suite>` again, then `just test`. Both must pass.

A snippet can import every module the test target depends on, with their dependencies, and expand
their macros. `.compilation(flags:)` on the suite or `assertCompilation(flags:)` sets compiler
flags: `.languageMode(.v6)`, `.defaultIsolation(MainActor.self)`,
`.enableUpcomingFeature("InferIsolatedConformances")`, `.custom(...)`. `mode: .main` compiles the
snippet as `main.swift`, where top-level statements are allowed.

## How it runs

SwiftPM finds the modules and macro plugins in its build directory. `just spm-test` sets
`SWIFT_EXEC` to the `swiftc` of Xcode's default toolchain, which built them. A bare `swift test`
uses the first `swiftc` on `PATH`, and if that is swiftly's, it may be another Swift version whose
compiler can't load the modules.

Bazel builds `<Target>Modules` (`tools/compilation_testing.bzl`) into the test's `data`. It puts
links to the swiftmodules and plugin executables, and copies of C targets' module maps with links
to their headers, in the directory that holds the test binary, where the package looks. The `swift_test` is tagged
`no-sandbox` because on macOS the compiler runs a macro's plugin in a sandbox of its own, which
can't start inside Bazel's.

Only SwiftPM records snapshots. Bazel can't write to the source, so a missing or different
snapshot fails there. Both build systems run the tests on macOS and on Linux (CI's image) against
the same snapshots.

## Limits

A new Swift version can change the compiler's wording, and the snapshots pin it word for word.
After raising the Swift floor (`docs/agents/swift-version.md`), run `just spm-test`, re-record what
changed (`.compilation(record: .failed)` on the suite for one run, then remove it), and review the
diffs.

Snippets compile for the machine running the tests, so code under `#if canImport(UIKit)` isn't
there. A fixture that must type-check for the iOS simulator is a `swift_compile_failure_test` with
`ios_simulator_minimum_os` (`tools/compile_failure_test.bzl`).

A simulator or WASI can't start the host's `swiftc`, so `check()` refuses a compile-time test target
in a simulator table and, with `--wasm`, one missing from `NON_WASI_TARGETS`. Windows leaves
`GreetingsCompilationTests` out (`NON_WINDOWS_TARGETS`) because nobody has run the package there yet.
Take it out of that table once `just windows` passes with it.

The package imports whatever modules it finds in the directory. Under Bazel, a module the test
target no longer depends on stays there, and importable, until `bazel clean`; SwiftPM's `.build`
behaves the same way. CI starts clean, so a snippet that relies on a stale module fails there.
