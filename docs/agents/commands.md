# Commands and builds

Every recipe and its options, then how the builds behave. `just --list` prints the recipes too.

## Recipes

| Command | Does |
|---|---|
| `just build` / `just test` | Build / test everything (debug) |
| `bazel test //Tests/XTests` | One test target (`just test-one //Tests/XTests`) |
| `just filter <pattern>` | Tests whose name matches |
| `<VARIABLE>=… just live-test [bazel flags]` | The live tests (`LIVE_TESTS`), which reach real services with a credential from the environment; `just test` never runs them |
| `just mutate <Module> [--all]` | Mutation testing through Bazel: every planted bug in `scripts/mutants/<Module>.py` must be caught; caught ones stay cached, pinned to their tests in `<Module>.pins.json` <!-- mutation:line --> |
| `just fuzz [Fuzz<Module>] [-t secs]` | libFuzzer, time-boxed (60 s per target); `just fuzz-regress` replays the seeds and corpus, `just fuzz-repro <target> <file>` a crash <!-- fuzz:line --> |
| `just diff [--module X] [--cases N] [--seed S]` | Differential tests against pinned reference implementations (through `uv`) <!-- differential:line --> |
| `just spm-test --filter <Suite>` | Records a new compile-time test's diagnostics into its source; Bazel never records, and an iOS simulator one (`IOS_COMPILATION_TESTS`) is written by hand (`docs/agents/compilation-tests.md`) <!-- compilation:line --> |
| `just wasi-test [-c release] [--targets X,Y \| --executables [A,B]]` | SwiftPM tests on wasm32-wasi under wasmtime: a 32-bit `Int`; `--executables` runs `WASI_EXECUTABLES` alone <!-- wasm:line --> |
| `just explore` | Build the browser explorer into `Explore/dist` (serve it to try a page); the DocC workflow publishes it at `<pages>/explore/` <!-- explore:line --><!-- ci:line --> |
| `just explore` | Build the browser explorer into `Explore/dist`; serve it to try a page <!-- explore:line --><!-- !ci:line --> |
| `just examples-test`, `just example-ios` / `-mac` / `-visionos` / `-watchos`, `just examples` | The examples' tests (SwiftPM, in `Examples/`); build one Apple example app; every app, then the tests <!-- examples:line --> |
| `just android`, `just android-test [--avd X]` | The Android app's debug APK; its instrumented tests on the one device `adb` lists, else on an emulator booted without a window <!-- android:line --> |
| `just windows` | The Windows CI job on the committed HEAD, through a `windows-check/` branch it deletes afterwards; its log when it fails <!-- windows:line --> |
| `just test-release` | `--config=release`: builds and runs only the `XPerformanceTests` targets |
| `just spm-test`, `just verify` | SwiftPM tests; both build systems <!-- swiftpm:line --> |
| `just modules` | Regenerate build files from `scripts/modules.py` |
| `just sources` | Rewrite the checked-in copies of generated sources (`GENERATED_SOURCES`) that SwiftPM compiles <!-- swiftpm:line --> |
| `just sources` | Rewrite the checked-in copies of generated sources (`GENERATED_SOURCES`), which each `<Name>_test` checks <!-- !swiftpm:line --> |
| `just resolve` | Re-resolve Bazel's SwiftPM dependencies after editing `PACKAGES` |
| `just bench [--target X]` | Benchmarks; `just bench-compare` against the `main` baseline <!-- benchmarks:line --> |
| `just bench-simulated-compare [--target X]` | Simulated counts (Callgrind in a Linux VM, from `~/workspace/BenchmarkHarness`) against the committed `simulated` baseline; `just bench-simulated [--target X]` re-records it. Both measure only targets whose code changed <!-- benchmarks:line --> |
| `just docs` | Combined DocC site into `.build/docs` |
| `just generate` | Xcode project from the Bazel graph, in `xcode/` |
| `just buildbuddy-key`, `just ci-secrets` | Store the BuildBuddy key in the Keychain (once per Mac; builds then use the remote cache); set it as this repository's Actions secret with `gh` <!-- ci:line --> |
| `just buildbuddy-key` | Store the BuildBuddy key in the Keychain (once per Mac; builds then use the remote cache) <!-- !ci:line --> |
| `just template-update` | Merge the project template's changes since `.template.json`'s commit; resolve conflicts, then `just modules`, `just test` |
| `just run [args]` | The server on port 8080 (`bazel run //Sources/ProjectNameServer -- serve`) <!-- server:line --> |
| `just docker` | Build the production image and run it on port 8080 <!-- server:line --> |
| `just load [k6 args]` | Load-test a fresh production image with k6; `BASE_URL=… just load` for a running server <!-- server:line --> |
| `just deploy` | Deploy this checkout to Fly.io <!-- fly:line --> |
| `just firmware` | Build the firmware image: Bazel compiles the modules, ESP-IDF the app and the image <!-- embedded:line --> |
| `just flash [port]`, `just monitor [port]` | Flash the board on USB and show its log; the log alone (Ctrl-] quits either) <!-- embedded:line --> |
| `just menuconfig`, `just firmware-size` | Change ESP-IDF settings (saved to `Firmware/sdkconfig.defaults`); the image's size by component <!-- embedded:line --> |
| `just install` | Build the server optimized and install it as `~/.local/bin/projectname-mcp`, the binary `claude mcp add` registers <!-- mcp:line --> |
| `just run [args]` | The server over stdio (`bazel run //Sources/ProjectNameMCP`), waiting for a client <!-- mcp:line --> |
| `just run` | The app in the simulator (`bazel run //Apps/ProjectName`; .bazelrc names the device) <!-- app:line --> |
| `just run` | The iOS app in the simulator (`bazel run //Apps/ProjectName`; .bazelrc names the device) <!-- ios:line --><!-- library:line --> |
| `just run-app` | The iOS app in the simulator (`bazel run //Apps/ProjectName`; .bazelrc names the device) <!-- ios:line --><!-- server:line --> |
| `just lint` | SwiftLint and a11y-check over every first-party target; `just test` runs it first <!-- swiftui:line --> |
| `just smoke` | The XCUITest smoke test, launching the built app in the simulator <!-- app:line --> |
| `just run-watch`, `just watch-smoke` | The Apple Watch app in the watch simulator, without the iPhone app; its launch check, a test hosted in it <!-- app:line --><!-- watchos:line --> |
| `just phone-provision [udid]` | Once per new iPhone: Xcode's automatic signing registers it and makes the app's provisioning profile <!-- app:line --> |
| `just phone-install [udid]`, `just phone-install-release [udid]` | Install and launch a debug (or optimized) build on the connected iPhone, waiting up to `PHONE_UNLOCK_WAIT` seconds for it to be unlocked <!-- app:line --> |
| `just record-snapshots` | Re-record every snapshot reference after a change to how a screen looks <!-- app:line --> |
| `just record-snapshots` | Re-record every snapshot reference (through SwiftPM) after a change to how a view looks <!-- views:line --> |
| `bazel query 'rdeps(//Tests/..., //Sources/X)'` | Test targets affected by a change to X |

<!-- benchmarks:begin -->
`Benchmarks/` is a separate SwiftPM package (ordo-one/benchmark), generated from `BENCHMARKS` in
`scripts/modules.py`. Bazel builds none of it; `Benchmarks/BUILD.bazel` only caches each target's
simulated counts (`tools/benchmarks.bzl`). See `Benchmarks/README.md`.
<!-- benchmarks:end -->
<!-- fuzz:begin -->
`Fuzz/` is a separate SwiftPM package of libFuzzer targets that Bazel ignores, built with a
swift.org toolchain through swiftly (`swiftly install 6.4.3`); see `Fuzz/README.md`.
<!-- fuzz:end -->
<!-- examples:begin -->
`Examples/` is a separate SwiftPM package of example apps that depends on the library by path, so
the published package never depends on what the examples use. Its `Package.swift` and its few
`BUILD.bazel` files are hand-written, not generated: SwiftPM builds and tests it
(`just examples-test`), and Bazel builds only the Apple apps (`Examples/Apps/ExampleApp`: iPhone and
iPad, Mac, visionOS, watchOS), every target `manual`, so `just test` never builds them, on a Mac
or on Linux. The root BUILD.bazel lists them in `APP_TARGETS`, so `just generate` gives each an
Xcode scheme. rules_apple has no Mac Catalyst rule: the Mac app stands in for it, and a
Catalyst build would have to come from SwiftPM (`--triple arm64-apple-ios18.0-macabi`) outside
Bazel. See `Examples/README.md`.
<!-- examples:end -->
<!-- android:begin -->
`Android/` is the Android app, which Bazel ignores. `Android/Swift` is a hand-written SwiftPM
package that depends on the library by path and exports it to Kotlin through JNI (`@_cdecl`
functions named `Java_<package>_<class>_<method>`). The app's Gradle build has
`scripts/android.py swift` build that package with the Swift SDK for Android and copy the library,
the Swift runtime it loads and the NDK's libc++_shared.so into the APK. `just android` builds the
APK; `just android-test` runs the instrumented tests (`Android/app/src/androidTest`) on an
emulator. Neither runs under `just test`. `docs/agents/android.md` says how to install the SDKs and
make the emulator.
CI builds the Swift half alone (`.github/workflows/Android.yml`), on every branch but main; no <!-- ci:line -->
emulator runs there, so the instrumented tests stay local. <!-- ci:line -->
<!-- android:end -->
<!-- windows:begin -->
Windows builds and tests the package with SwiftPM alone, in `.github/workflows/Windows.yml`, a job
CI runs on every branch but main and Release runs before it releases. Bazel never builds for
Windows, since rules_swift's Windows support doesn't cover what the Bazel graph uses (the DocC
rules, the mocks' build settings, the test runners), so `just test` checks nothing under
`#if os(Windows)`. `just windows` runs the job on the committed HEAD from a Mac or Linux and waits
for it. `NON_WINDOWS_PACKAGES` and `NON_WINDOWS_TARGETS` (`scripts/modules.py`) leave out what
can't build there. `docs/agents/windows.md` has the rest.
<!-- windows:end -->

## How the builds behave

- Debug is the default configuration. Every test target except the `XPerformanceTests` ones is
  tagged `debug-only`, which `--config=release` filters out.
- A test that bounds wall-clock time, or runs a large input under `.timeLimit`, belongs in
  `Tests/X/Performance/`.
- Release builds use their own output base (see the justfile). Don't create other output bases
  or copies of the repo, and shut down any extra Bazel server you start.
- `tools/load-gate` (a Claude Code hook) holds a build or test while the machine is busy; a
  `run_in_background` one waits in its own job. `LOAD_GATE=off` turns it off.
- A subagent runs only the build and tests its change touches, and leaves any run of more than a
  few minutes, in the background too, to the main session: its prompt cache lasts 5 minutes, and
  waiting longer pays for its whole context again.
- Run suites through Bazel, not `swift test --filter`. <!-- swiftpm:line -->
- First-party warnings are errors (`tools/swift_rules.bzl`); dependencies build quietly. Fix the
  warning, never suppress it. DocC's are too: `just docs` fails on a link that doesn't resolve.
- On a Mac, each module's DocC archive also takes its symbol graph for every platform in <!-- apple_docs:line -->
  `DOCS_PLATFORMS` (`scripts/modules.py`), built for that platform's devices, so code under <!-- apple_docs:line -->
  `#if canImport(UIKit)` or `#if os(watchOS)` gets a page and links to it resolve. Linux documents <!-- apple_docs:line -->
  the host's API alone. <!-- apple_docs:line -->
  That's why the DocC workflow runs on macOS. <!-- apple_docs:line --><!-- ci:line -->
- CI's Bazel jobs run in the project template's `swift-bazel` image: a new `.bazelversion` or <!-- ci:line -->
  Swift needs a new tag of it (`docs/agents/swift-version.md`). <!-- ci:line -->
- Exit tests (`#expect(processExitsWith:)`) go in files of their own, apart from the other tests: <!-- wasm:line -->
  builds for platforms that cannot start a child process leave those files out. <!-- wasm:line -->
- Exit tests (`#expect(processExitsWith:)`) go in files of their own, apart from the other tests. <!-- !wasm:line -->
- A test target in `WATCH_SIMULATOR_TESTS`, `TVOS_SIMULATOR_TESTS` or `VISIONOS_SIMULATOR_TESTS` <!-- apple_simulator:line -->
  (`scripts/modules.py`) runs in that simulator (`<Target>WatchSimulator`, `TVSimulator`, <!-- apple_simulator:line -->
  `VisionSimulator`) and is built and linked for its devices (`<Target>WatchDevice`, ...), under <!-- apple_simulator:line -->
  `just test` on a Mac with the runtime of Xcode's SDK for it installed; Linux skips both. Its exit <!-- apple_simulator:line -->
  tests sit under `#if !os(iOS) && !os(watchOS) && !os(tvOS) && !os(visionOS)`. A test of code <!-- apple_simulator:line -->
  that needs a running app or a scene, or of views ViewInspector hosts, goes in <!-- apple_simulator:line -->
  `HOSTED_SIMULATOR_TESTS` too, and runs inside `tools/<platform>:test_host`. <!-- apple_simulator:line -->
  `docs/agents/module-graph.md` has the rest. <!-- apple_simulator:line -->

<!-- wasm:begin -->
## 32-bit `Int` (WebAssembly)

watchOS's arm64_32 and wasm32 have a 32-bit `Int`; `just wasi-test` runs the suites there. Before
changing what runs on WASI, or when a test fails only there, read `docs/agents/wasm.md`: how the
script builds and runs, and what WASI can't do (exit tests, threads, time limits, resource lookups
in subdirectories, packages on NIOPosix). An executable runs there through `WASI_EXECUTABLES`
(`scripts/modules.py`), which compares its output and exit status. A module that can't build for
WASI goes in `NON_WASI_TARGETS`, with its tests and dependents, rather than behind `#if` in every file.
CI runs the same script in `.github/workflows/WASI.yml`. <!-- ci:line -->

<!-- wasm:end -->
