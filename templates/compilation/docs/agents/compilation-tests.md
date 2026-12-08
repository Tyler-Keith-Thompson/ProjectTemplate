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

## For the iOS simulator

Snippets in an ordinary target compile for the machine running the tests, so code under
`#if canImport(UIKit)` isn't there and UIKit can't be imported. A target listed in
`IOS_COMPILATION_TESTS` (`scripts/modules.py`) compiles its snippets for the arm64 iOS simulator at
`IOS_MINIMUM` instead. `GreetingsIOSCompilationTests` is the example.

- Its `<Target>Modules` sets `ios_simulator_minimum_os`, which builds the modules the snippets import
  for the simulator. It can depend on the iOS modules (`IOS_MODULES`) too.
- Its swift_test sets `IOS_SIMULATOR_TARGET` (`arm64-apple-ios<IOS_MINIMUM>-simulator`). The suite
  passes it on with the simulator's SDK, as the example's `.iOSSimulator` flag does:
  `.custom("-sdk", <DEVELOPER_DIR>/Platforms/iPhoneSimulator.platform/Developer/SDKs/iPhoneSimulator.sdk, "-target", <that target>)`.
  `DEVELOPER_DIR` is the Xcode Bazel builds with, which it sets for every test. `SDKROOT` can't
  carry the SDK: Bazel sets it to the Mac's for every test and fails the run on a second value.
- Its test library depends on CompilationTesting alone, since the snippets' modules come from
  `<Target>Modules`.
- A target compiles for the host or for the simulator, never both: the links share the test
  binary's directory, and a Mac module there would shadow the simulator's (`cannot load module ...
  built with SDK 'macosx…' when using SDK 'iphonesimulator…'`). Put host snippets in another target.

SwiftPM can't build modules for the simulator, so such a target is Bazel's alone, on macOS alone:
Package.swift leaves it out (`//:package_swift_test` skips it through
`tools/compilation_tests.bzl`), Linux skips it, and `check()` refuses it in the other tables
(`NON_WASI_TARGETS`, `NON_WINDOWS_TARGETS`, `LIVE_TESTS`, `PERFORMANCE_TESTS` and the rest).
Nothing records its snapshots, so write each `diagnostics` closure by hand: an empty one for a
snippet that must compile, else your best guess at the errors. `bazel test` the target, then copy
what the failure says the compiler reported into the closure, and read it.

## Snippets importing a module that imports Testing

A module in `TESTING_MODULES` (a test helper library) imports Swift Testing, and so loads its macro
plugin. A snippet importing it fails with `plugin for module 'TestingMacros' not found` unless the
flags name the plugin's directory: `-plugin-path <toolchain>/usr/lib/swift/host/plugins/testing`,
under both build systems. Under Bazel the snippet also needs the platform's frameworks,
`-F <platform>/Developer/Library/Frameworks -I <platform>/Developer/usr/lib`, or it fails with
`missing required module 'Testing'`; SwiftPM passes those through `DYLD_FRAMEWORK_PATH`. Work the
paths out from `xcrun` in a flag of the suite's own:

```swift
extension SwiftFlag {
    /// The paths a snippet importing a module that imports Testing needs.
    fileprivate static var swiftTesting: Self {
        let toolchain = URL(fileURLWithPath: xcrun("--find", "swiftc")).deletingLastPathComponent().deletingLastPathComponent()
        let platform = xcrun("--show-sdk-platform-path")
        return .custom(
            "-plugin-path", toolchain.appendingPathComponent("lib/swift/host/plugins/testing").path,
            "-F", platform + "/Developer/Library/Frameworks",
            "-I", platform + "/Developer/usr/lib"
        )
    }
}
```

where `xcrun` runs `/usr/bin/xcrun` with `Process` and returns its trimmed output. For the
simulator, `--sdk iphonesimulator` goes before the other arguments.

## Package access

A snippet that uses `package` declarations passes `.custom("-package-name", "projectname")`. Bazel
compiles every first-party module with that name (`_PACKAGE_NAME` in `tools/swift_rules.bzl`), but
SwiftPM names the package after the directory holding `Package.swift`, lowercased. In a worktree
or a checkout under another name (`.claude/worktrees/...`), SwiftPM's modules carry that name, the
snippet's no longer matches, and every `package` symbol is out of reach. Record and run such
snippets under SwiftPM from a checkout whose directory has the project's name, or keep them to
`public` API.

## Limits

A new Swift version can change the compiler's wording, and the snapshots pin it word for word.
After raising the Swift floor (`docs/agents/swift-version.md`), run `just spm-test`, re-record what
changed (`.compilation(record: .failed)` on the suite for one run, then remove it), and review the
diffs.

The iOS simulator is the one platform other than the host that snippets compile for. watchOS,
tvOS and visionOS have no such mode. `swift_compile_failure_test` (`tools/compile_failure_test.bzl`)
holds the fixtures written before this package was added; a new one goes here.

A simulator or WASI can't start the host's `swiftc`, so `check()` refuses a compile-time test target
in a simulator table (`SIMULATOR_TESTS` and the others; `IOS_COMPILATION_TESTS` compiles for the
simulator but runs on the Mac) and, with `--wasm`, a host one missing from `NON_WASI_TARGETS`. Windows leaves
`GreetingsCompilationTests` out (`NON_WINDOWS_TARGETS`) because nobody has run the package there yet.
Take it out of that table once `just windows` passes with it.

The package imports whatever modules it finds in the directory. Under Bazel, a module the test
target no longer depends on stays there, and importable, until `bazel clean`; SwiftPM's `.build`
behaves the same way. CI starts clean, so a snippet that relies on a stale module fails there.
