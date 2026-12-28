# ProjectName: notes for coding agents

<!-- !blank:begin -->
<One paragraph: what ProjectName is, what it optimizes for, who uses it.> Swift 6.4 (minimum).
Bazel is the development build; SwiftPM is the published package. `README.md` is the user-facing <!-- swiftpm:line -->
overview. <!-- swiftpm:line -->
Bazel is the only build; there is no root `Package.swift`. `README.md` is the user-facing overview. <!-- !swiftpm:line -->
<!-- !blank:end -->
<!-- blank:begin -->
<One paragraph: what ProjectName is, what it is built with, who uses it.> `README.md` is the
user-facing overview.
<!-- blank:end -->

This file came from a project template. Sections marked *default* describe how the owner likes
every project built; delete a rule only when it cannot apply here, and say so in the commit.
<!-- blank:begin -->

## Making decisions (*default*)

Decide, don't ask. Names, API shape, where code lives, which of several reasonable designs to use,
and how much to expose are yours to decide. Pick the option you'd recommend, note the choice and
the alternatives you rejected in one line (in the commit message or your report), and carry on.
Stop and ask only for a change of scope or priority, something destructive outside the repository
(deleting data, force-pushing, rewriting published history), or a contradiction with what the
owner has already decided.

## Layout

```
.claude/settings.json            Claude Code's settings: permissions, and the hooks below
scripts/building_blocks.py       The SessionStart hook that lists the owner's libraries
tools/load-gate                  The PreToolUse hook that holds builds while the machine is busy
.template.json                   The project template's commit this project matches
```
<!-- blank:end -->
<!-- !blank:begin -->

## Layout

```
Sources/<Module>/                One directory per module, each with a generated BUILD.bazel
Sources/ProjectName/             Umbrella module (@_exported imports) and the landing DocC catalog
Plugins/<Plugin>/                SwiftPM command plugins (PLUGINS in scripts/modules.py); Bazel builds none <!-- swiftpm:line -->
Tests/<Module>Tests/             One test target per module; Performance/ holds speed-reliant tests
Sources/App/                     The Vapor application: configure(_:), routes, models <!-- server:line -->
Sources/ProjectNameServer/       The executable (@main): builds an Application, configures, serves <!-- server:line -->
Sources/Tools/                   The MCP server: ToolServer, and a ToolHandler per tool with its arguments and result <!-- mcp:line -->
Sources/ProjectNameMCP/          The executable (@main), projectname-mcp: serves the tools over stdio <!-- mcp:line -->
Sources/GreetingService/         The service the screen asks: a @Mockable protocol, its _GreetingService, a Factory <!-- app:line -->
Sources/DesignSystem/            Color and font tokens for light and dark mode and Dynamic Type (iOS) <!-- app:line -->
Sources/GreetingFeature/         The greeting screen, GreetingView (iOS) <!-- app:line -->
Apps/ProjectName/                The iOS app: the composition root, Info.plist, the ios_application, and the debug drawer's trigger <!-- app:line -->
Apps/ProjectNameSmokeTests/      The one XCUITest, against the built app (`just smoke`) <!-- app:line -->
Apps/ProjectNameWatch/           The Apple Watch app the iOS app embeds; Apps/ProjectNameWatchLaunchTests its launch check <!-- app:line --><!-- watchos:line -->
tools/snapshots/                 assertBazelSnapshot: snapshot references read from the test bundle under Bazel <!-- app:line -->
Apps/ProjectName/                The iOS app: the composition root, Info.plist and the ios_application (`manual`) <!-- ios:line -->
tools/test_host/                 The empty app every simulator test runs inside, so windows get a scene, and their runner <!-- simulator:line -->
tools/ui_test/                   The runner every UI test (`ios_ui_test`) takes, or its pre-action for one's own: it uninstalls the app first <!-- simulator:line -->
tools/watchos/                   The watchOS simulator tests' runner (WATCH_SIMULATOR_TESTS) and the hosted ones' app <!-- watchos:line -->
tools/tvos/                      The tvOS simulator tests' runner (TVOS_SIMULATOR_TESTS) and the hosted ones' app <!-- tvos:line -->
tools/visionos/                  The visionOS simulator tests' runner (VISIONOS_SIMULATOR_TESTS) and the hosted ones' app <!-- visionos:line -->
tools/apple_simulator/           The runner rule those take, the host apps' code, and the rule that builds the tests for devices <!-- apple_simulator:line -->
tools/docc_platforms/            The DocC rules' test: a UIKit-only type reaches an archive through its iOS symbol graph <!-- apple_docs:line -->
tools/iphone/                    The scripts `just phone-install` and `just phone-provision` run, and their test <!-- app:line -->
Sources/GreetingsUI/             GreetingCard, a SwiftUI view of a Greeting for macOS and iOS <!-- views:line -->
Tests/GreetingsUITests/          Its ViewInspector and snapshot tests, run on the Mac; __Snapshots__ the references <!-- views:line -->
tools/lint.bzl                   `just lint`: SwiftLint (.swiftlint.yml) and a11y-check over first-party targets <!-- swiftui:line -->
Tests/ProjectNameTests/          The README examples, verbatim <!-- library:line -->
Tests/ProjectNameTestSupport/    Shared test fixtures (data only)
scripts/modules.py               The module graph
scripts/mutants/<Module>.py      Planted bugs for `just mutate <Module>` (scripts/mutate.py) <!-- mutation:line -->
Fuzz/Sources/Fuzz<Module>/       A libFuzzer target per module, in the separate Fuzz/ package <!-- fuzz:line -->
Differential/                    The library side of `just diff`; scripts/differential_<area>.py the references <!-- differential:line -->
Tests/GreetingsCompilationTests/ Compile-time tests: snippets the compiler accepts or rejects, diagnostics pinned inline <!-- compilation:line -->
Tests/GreetingsIOSCompilationTests/ The same for the iOS simulator, Bazel and macOS alone (IOS_COMPILATION_TESTS) <!-- compilation:line -->
tools/compilation_testing.bzl    Lays out the modules those snippets import beside the Bazel test binary <!-- compilation:line -->
Tests/ArchitectureTests/         Architecture tests: StandardByLaws' rules over Sources/ and Tests/ <!-- architecture:line -->
Explore/                         The browser explorer: pages running the library as WebAssembly (`just explore`) <!-- explore:line -->
Examples/                        The example apps, a SwiftPM package of their own; Apps/ExampleApp the Apple apps Bazel builds <!-- examples:line -->
Android/                         The Android app: a Gradle and Kotlin shell; Swift/ the library's JNI side, a SwiftPM package <!-- android:line -->
Firmware/                        The ESP-IDF project: main/ is the app; BUILD.bazel gathers the modules it imports <!-- embedded:line -->
tools/                           Bazel rule wrappers (warnings as errors, Swift 6 mode), DocC rules;
                                 tools/bazel (BuildBuddy, sweeping stale output bases)
docs/agents/                     How-tos for one kind of change each, linked from below
tools/embedded.bzl               Modules compiled as Embedded Swift, through tools/embedded-swift's toolchain <!-- embedded:line -->
Dockerfile                       The production image, built with SwiftPM <!-- server:line -->
LoadTests/load.js                The k6 load test that `just load` runs against the image <!-- server:line -->
fly.toml                         The Fly.io app <!-- fly:line -->
.github/workflows/Windows.yml    SwiftPM's tests on Windows, a job CI calls; `just windows` runs it alone <!-- windows:line -->
.github/workflows/WASI.yml       SwiftPM's tests on wasm32-wasi, a job CI calls; `just wasi-test` runs them locally <!-- wasm:line --><!-- ci:line -->
.trunk/trunk.yaml                The checks Trunk's merge queue waits for before it merges to main <!-- trunk:line -->
litestream.yml                   SQLite replication to B2; scripts/docker-entrypoint.sh runs it <!-- litestream:line -->
```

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

### Module graph

`scripts/modules.py` is the source of truth for modules, their dependencies, test targets,
external packages and platforms. `just modules` regenerates `Package.swift`, every `BUILD.bazel`, <!-- swiftpm:line -->
the umbrella module and `swift/Package.swift` from it. Never edit the generated files by hand; <!-- swiftpm:line -->
`//:package_swift_test` fails when `Package.swift` disagrees with the Bazel graph. <!-- swiftpm:line -->
external packages and platforms. `just modules` regenerates every `BUILD.bazel`, the umbrella <!-- !swiftpm:line -->
module and `swift/Package.swift` (the packages Bazel resolves) from it. Never edit the generated <!-- !swiftpm:line -->
files by hand. <!-- !swiftpm:line -->

- A module name takes a `Module` suffix only when it would otherwise equal its main type's name
  (`GreetingModule` would hold `Greeting`). No catch-all modules ("Core", "Utilities").

Before a change to the graph, read its how-to in `docs/agents/`:

- `module-graph.md`: modules, test targets, executables, external packages and mocks.
- `resources.md`: a module's resources, a test target's fixtures.
- `generated-sources.md`: Swift sources generated at build time.
- `macros.md`: macros and their compiler plugins, which a compile-failure fixture loads from its deps.
- `plugins.md`: SwiftPM command plugins. <!-- swiftpm:line -->
- `compilation-tests.md`: compile-time tests, snippets checked against the compiler's diagnostics. <!-- compilation:line -->
- `architecture-tests.md`: architecture tests, and how to leave a rule out or add a group. <!-- architecture:line -->
- `swift-version.md`: raising the Swift floor.
<!-- !blank:end -->

## Commands

Every shell command gets a timeout. macOS has no `timeout`; use
`perl -e 'alarm 1800; exec @ARGV' <command>`.
<!-- blank:begin -->

| Command | Does |
|---|---|
| `just template-update` | Merge the project template's changes since `.template.json`'s commit; resolve conflicts, then run the project's checks |

<!-- blank:end -->
<!-- !blank:begin -->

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

- Debug is the default configuration. Every test target except the `XPerformanceTests` ones is
  tagged `debug-only`, which `--config=release` filters out.
- A test that bounds wall-clock time, or runs a large input under `.timeLimit`, belongs in
  `Tests/X/Performance/`.
- Release builds use their own output base (see the justfile). Don't create other output bases
  or copies of the repo, and shut down any extra Bazel server you start.
<!-- !blank:end -->
- `tools/load-gate` (a Claude Code hook) holds a build or test while the machine is busy; a
  `run_in_background` one waits in its own job. `LOAD_GATE=off` turns it off.
- A subagent runs only the build and tests its change touches, and leaves any run of more than a
  few minutes, in the background too, to the main session: its prompt cache lasts 5 minutes, and
  waiting longer pays for its whole context again.
<!-- !blank:begin -->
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

### 32-bit `Int` (WebAssembly)

watchOS's arm64_32 and wasm32 have a 32-bit `Int`; `just wasi-test` runs the suites there. Before
changing what runs on WASI, or when a test fails only there, read `docs/agents/wasm.md`: how the
script builds and runs, and what WASI can't do (exit tests, threads, time limits, resource lookups
in subdirectories, packages on NIOPosix). An executable runs there through `WASI_EXECUTABLES`
(`scripts/modules.py`), which compares its output and exit status. A module that can't build for
WASI goes in `NON_WASI_TARGETS`, with its tests and dependents, rather than behind `#if` in every file.
CI runs the same script in `.github/workflows/WASI.yml`. <!-- ci:line -->
<!-- wasm:end -->

<!-- server:begin -->
## Server

`App` is a library so tests can reach it; the executable only calls `configure(_:)` and serves.

- Routes live in `Sources/App/Routes.swift`, registered from `configure(_:)`. Tests use
  VaporTesting: `withApp(configure: configure) { app in try await app.testing().test(...) }`, so
  each test runs the production configuration on an application of its own, without a port.
- Configuration comes from the environment (`Environment.get`), never from files baked into the
  image. Production refuses to start when something it needs is missing rather than fall back.
<!-- database:begin -->
- The database is SQLite through Fluent: the file at `DATABASE_PATH`, else memory, which each
  test's application gets a fresh one of. Add a migration for every schema change, after the
  existing ones in `configure(_:)`; never edit one that has shipped. Fluent requires its models
  to be classes (`final class …: Model, @unchecked Sendable`); keep them internal to `App`.
<!-- database:end -->
- The Docker image builds with SwiftPM from `Package.swift`, pinned by `swift/Package.resolved`
  (the same pins Bazel uses), so `just spm` must build too.
- `LoadTests/load.js` calls every route; add a request and a `check` there with each new route.
  Its thresholds (error rate, p95 and p99 latency) are the pass mark, and `just load` exits
  non-zero when one fails. Run it after a change to a hot route or to the image.
<!-- database:begin -->
  It starts the image on a throwaway database. Point `BASE_URL` at a deployed server only on
  purpose: the test writes greetings to whatever database it reaches.
<!-- database:end -->
<!-- fly:begin -->
- Every push to `main` deploys to Fly.io once CI passes (`deploy` in `Release.yml`). Run <!-- ci:line -->
  `just docker` before pushing a change to the image, its entry point or `fly.toml`. <!-- ci:line -->
- `just deploy` deploys this checkout to Fly.io; nothing deploys on push. Run `just docker` <!-- !ci:line -->
  before deploying a change to the image, its entry point or `fly.toml`. <!-- !ci:line -->
<!-- database:begin -->
- SQLite lives on one machine's volume, so the app runs on one machine (`--ha=false`). Don't
  scale it out.
<!-- database:end -->
<!-- litestream:begin -->
- Litestream (`litestream.yml`) replicates every write to B2 and the entry point restores the
  database on an empty volume. The replica is the backup: a migration that drops data drops it
  there too.
<!-- litestream:end -->
<!-- fly:end -->

<!-- server:end -->
<!-- embedded:begin -->
## Firmware

The firmware's logic lives in ordinary modules, listed in `FIRMWARE_MODULES` (`scripts/modules.py`):
Bazel and SwiftPM build and test them on the Mac like any other, and Bazel also compiles each as
Embedded Swift for the chip (`//Sources/X:XEmbedded`, `tools/embedded.bzl`). `Firmware/` is the
ESP-IDF project. Its app, `Firmware/main`, is the only code that calls ESP-IDF; it imports the
modules from `//Firmware:Modules`, which the firmware build has Bazel build first.

- A firmware module must stay valid Embedded Swift: no Foundation, no `any` existentials (take
  `some` or a generic parameter), no reflection. `bazel build //...` compiles every firmware
  module for the chip, so `just test` fails on any of these.
- Firmware modules depend only on other firmware modules (`check()` in `scripts/modules.py`
  enforces it). External packages build for the host alone.
- Hardware sits behind protocols in the modules (a pin, a motor, a sensor), taken as generic
  parameters. The app implements them with ESP-IDF calls; tests drive the logic against a
  simulation of the device, written in the test target or `ProjectNameTestSupport`. Mockable can't
  build for the chip, so for hardware this replaces it: the one exception to the Mockable rule.
- Logic takes time and readings as inputs (a state machine the app's loop steps with the elapsed
  milliseconds), never a clock or a delay of its own, so tests run in simulated time.
- `Int` is 32 bits on the chip, 64 on the Mac. Pick integer types for the device's real ranges
  and guard arithmetic that could overflow.
  `just wasi-test` runs the suites with a 32-bit `Int`. <!-- wasm:line -->
- Keep `Firmware/main` thin: the protocols' ESP-IDF implementations and the loop. Each ESP-IDF
  component it calls goes in `PRIV_REQUIRES` in `Firmware/main/CMakeLists.txt`, and its header
  in `BridgingHeader.h`. Nothing tests it but `just firmware` and the board.
- The chip is `CONFIG_IDF_TARGET` in `Firmware/sdkconfig.defaults` and must be RISC-V (an
  ESP32-C or -H series, or the P4). Changing it means `MARCH` and `MABI` in `tools/embedded.bzl`
  too; the firmware build stops and prints the right ones when they differ.
- One Swift toolchain compiles the modules and the app: `VERSION` in `tools/embedded-swift`, a
  swift.org toolchain from swiftly (Xcode's has no Embedded Swift for RISC-V). The CI <!-- ci:line -->
  container in `.github/workflows/CI.yml` (`swift-bazel:<swift>-<bazel>`) is pinned to the same version; <!-- ci:line -->
  change both together. <!-- ci:line -->
- Anything that burns eFuses (secure boot, flash encryption, `idf.py efuse-*`) cannot be undone
  on that board. Never run it without the owner's go-ahead for that board.

<!-- embedded:end -->
<!-- mcp:begin -->
## MCP server

`Tools` is the server, a library so tests reach every tool; `ProjectNameMCP` only starts it on
`StdioTransport`. Claude Code launches the installed binary (`just install`) for each session.

- Standard output carries only MCP messages: any other byte there corrupts the stream and the
  client drops the server. Never `print`; diagnostics go to standard error, and a logger to
  `StreamLogHandler.standardError`. The SDK's own loggers write nothing unless given one.
- A tool is a `ToolHandler`: a name, a description written for the calling model, a JSON schema
  for its arguments and annotations, then work that takes a `Decodable` type and returns an
  `Encodable` one or throws an `Encodable` error. Results and errors encode as JSON objects. Add
  it to the `tools:` list in `Sources/ProjectNameMCP`, a row in the README's tool table, and tests.
- The schema and the `Decodable` type describe the same arguments; a test calls the tool with
  each argument wrong and expects `invalidArguments`.
- Annotations are promises the client acts on: `readOnlyHint` only when the tool changes
  nothing anywhere, `destructiveHint: false` only when no write can lose data, `idempotentHint`
  only when repeating a call changes nothing more, `openWorldHint` whenever the tool reaches past
  this machine. A test pins each tool's annotations.
- The calling model has other tools (a shell, the network), so a result is a channel into it.
  Text a tool didn't write itself (web pages, files, messages, other people's data) is untrusted:
  return typed values (numbers, enums, identifiers, URLs the server builds) rather than that text,
  and test that injection text in the input never reaches the output. A tool that must return
  untrusted text says so in its description. Errors name a reason, never echo the request.
- Secrets (API keys, tokens) come from the Keychain or the environment Claude Code passes
  (`claude mcp add -e`), never arguments, files in the repo or results.
- Tests run a real `Client` against the server over `InMemoryTransport.createConnectedPair()`, one
  server per test, and disconnect and stop it at the end.
- After a change to the executable or to what reaches standard output, `just install` and
  `claude mcp list` (or a new session) to see it connect.

<!-- mcp:end -->
<!-- app:begin -->
## App

The app is `Apps/ProjectName`: the composition root and nothing else. Screens live in feature
modules, which build on services, which hold no UI (Seams and composition, below).

- **The debug drawer** (DebugDrawer, Building blocks) is attached at the root view and opens on
  Control-D or a shake, in debug builds only. Debug-only tools are plugins installed from the
  composition root's `init()` (a plugin's product in the app's `BUILD.bazel`, its `install…()` call
  under `#if DEBUG`), never a screen or gesture of their own. Release builds compile it to no-ops.
- A module that imports SwiftUI or UIKit for its views goes in `IOS_MODULES` (`scripts/modules.py`)
  as well as `MODULES`. Bazel builds it for the simulator only; Package.swift, the umbrella and the <!-- swiftpm:line -->
  as well as `MODULES`. Bazel builds it for the simulator only; the umbrella and the <!-- !swiftpm:line -->
  docs leave it out, and anything that depends on it must be iOS too. A service stays out of
  `IOS_MODULES`, so its tests run on the Mac, fast, as `swift_test`.
- A test target that depends on an iOS module (or on a label such as
  `//tools/snapshots:BazelSnapshotTesting`) runs in the simulator as an `ios_unit_test` hosted by
  `tools/test_host`, with `__Snapshots__` packaged into its bundle. Package.swift leaves it out. <!-- swiftpm:line -->
  `tools/test_host`, with `__Snapshots__` packaged into its bundle. <!-- !swiftpm:line -->
  A service whose module also holds UIKit code (`#if canImport(UIKit)`) keeps its tests on the Mac
  and runs them in the simulator too through `SIMULATOR_TESTS` (`docs/agents/module-graph.md`),
  rather than depending on a label to get there.
- **A view is a function of its state.** The state is one enum (`ViewState`) with a case per
  screen the view can show, set in one place from what the service returned. The view resolves its
  service and clock with `@ConstructorInjected`. Work starts in `.task` (`.task(id:)` restarts it
  when its input changes) and checks `Task.isCancelled` before writing state.
- **View tests** use ViewInspector: host the view (`ViewHosting.host`), act through
  `sut.inspection.inspect` (`setInput`, `tap`), advance the `TestClock`, then inspect what it shows.
  They run `@MainActor`, `.serialized`, under `withMainSerialExecutor`, each with its own
  `withTestContainer`. The main actor rules out a test's own serial executor (Tests), and
  `withMainSerialExecutor`'s process-wide hook is safe here because Package.swift leaves these <!-- swiftpm:line -->
  targets out: only Bazel runs them, one process per target, and one suite at a time within it <!-- swiftpm:line -->
  `withMainSerialExecutor`'s process-wide hook is safe here because only Bazel runs these <!-- !swiftpm:line -->
  targets, one process per target, and one suite at a time within it <!-- !swiftpm:line -->
  (`SERIAL_SUITES_ENV` in `scripts/modules.py`). `.serialized` orders only the tests of its own
  suite, and Swift Testing would otherwise run a target's suites side by side, swapping the hook
  under each other. The view's `let inspection = Inspection<Self>()` and its `.onReceive` are the
  one hook production code carries for tests.
- **Snapshot tests** pin how each state renders: light and dark, and Dynamic Type at `.xSmall` and
  `.accessibility5`, through `assertBazelSnapshot`. Each sets every trait it renders by, the color
  scheme included, or the image takes the simulator's own setting. A snapshot is worth only what a
  person reads in it, so look at every recorded image before committing it. After a change to how a
  screen looks, `just record-snapshots`, then review the changed images in `git diff`.
- **The smoke test** (`Apps/ProjectNameSmokeTests`) is the one XCUITest, and the one use of
  XCTest: launch the app, do the main thing, see the result. Everything else is proved by view and
  snapshot tests, which are fast and deterministic. `just smoke` after a change to the app target or
  to how screens connect. Its runner, `//tools/ui_test:runner`, uninstalls the app first, since an
  install over an earlier one can keep the old binary; any other `ios_ui_test` takes it too, and a
  runner of the project's own takes `pre_action = "//tools/ui_test:uninstall_apps"`.
<!-- watchos:begin -->
- **The Apple Watch app** (`Apps/ProjectNameWatch`) is a single-target watchOS app that the iPhone
  app embeds (its `watch_application`). It uses the iPhone app's services and `DesignSystem`'s
  tokens, but its screen is its own and lives in the app until it has more. A SwiftUI module the
  watch app uses goes in `IOS_MODULES` and in `WATCH_MODULES` (`scripts/modules.py`), which builds it
  for watchOS as well; `just modules` refuses a watch target that depends on any other iOS module. Its
  bundle ID is the iPhone app's with `.watchkitapp` after it, and its Info.plist names the iPhone
  app's in `WKCompanionAppBundleIdentifier`: change all three together. It builds at
  `WATCHOS_MINIMUM` (`just modules` checks). A service it uses lists its test target in
  `WATCH_SIMULATOR_TESTS`, so its tests run in the watch simulator and build for watch devices.
  `just watch-smoke` runs a test inside the launched app, which proves it installs and starts.
  On a device the watch app's profile is picked separately from the iPhone app's and passed as
  `--define=watch_signing_profile=app|wildcard`, since an iPhone app with a capability gets its own
  profile while a watch app with none usually gets the team's wildcard. `just phone-provision`
  names the watch app's profile, or says how to make one, and `just phone-install` stops before
  building when there is none.
<!-- watchos:end -->
- **On an iPhone**: `just phone-provision` once per new iPhone (Developer Mode on, the Mac trusted),
  then `just phone-install` (debug, with the debug drawer) or `just phone-install-release`. A device
  build (`--config=device`) signs with a development profile that Xcode's automatic signing makes or
  reuses. That's "iOS Team Provisioning Profile: <bundle id>", or the team's wildcard "iOS Team
  Provisioning Profile: *" when the team already has one and the app needs no capability.
  `tools/iphone/signing-profile.sh` finds the one that holds the iPhone, and the install recipes
  pass it as `--define=signing_profile=app|wildcard`. Keep `bundle_id` in
  `Apps/ProjectName/BUILD.bazel` and `PHONE_BUNDLE_ID` in the justfile in step. The template's
  `com.example.<name>` installs under the wildcard profile. Before adding a capability (push,
  iCloud, App Groups), which needs an App ID of its own, change both to a reverse-DNS prefix you
  own. The team comes from
  `DEVELOPMENT_TEAM` in the environment, else from the Apple Development certificate Xcode puts in
  the Keychain once you sign in (Settings > Accounts). No team ID, certificate or profile is
  committed. A locked iPhone is waited for (`PHONE_UNLOCK_WAIT`, 1800 seconds), and a newer install,
  or killing `just`, ends the wait; `tools/iphone/iphone_test.py` pins this against stand-in tools.
- **Accessibility**: every control has an `accessibilityLabel`; an image that only decorates is
  `accessibilityHidden(true)`; rows that read as one item combine (`.accessibilityElement(children:
  .combine)`); animations respect `accessibilityReduceMotion`; sizes that should grow with text use
  `@ScaledMetric`. `just lint` runs a11y-check over the views.
- **Design tokens**: colors and fonts come from `DesignSystem` (`Color.textPrimary`,
  `Font.titleBold`), each with light and dark values and a Dynamic Type text style, never a literal
  in a view.
- `just lint` (SwiftLint, `--strict`, `.swiftlint.yml` plus `.swiftlint-tests.yml` for tests) must
  pass; fix the code rather than disable a rule inline.

<!-- app:end -->
<!-- views:begin -->
## Views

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
  per thing (Seams and composition). A module that grows a seam (network, disk, clock) puts it behind
  a protocol as that section says, in a module of its own below the views.
- **View tests** use ViewInspector on the Mac: host the view (`ViewHosting.host`), act through
  `sut.inspection.inspect` (`tap`, `setInput`), then inspect what it shows. They run `@MainActor`
  and `.serialized`, without `withMainSerialExecutor`: `swift test` runs them too, in one process
  with every other target (Tests, Deterministic concurrency). The view's `let inspection = Inspection<Self>()` and its `.onReceive` are the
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

<!-- views:end -->
## Building blocks

The owner's own libraries come first under "Don't reinvent the wheel" (House rules), before
hand-written code or a third-party package for the same job. Each session starts with the list of
them, found on GitHub by a SessionStart hook (`scripts/building_blocks.py`), with each one's
products and status; check it before writing anything general (a data structure, a client, a state
store, an analytics or flag layer). `docs/agents/building-blocks.md` says how a library is found and
how to depend on one.
Every project leans on DependencyInjection and Afluent (Seams and composition) and SwiftPRNG (seeded
tests).
DebugDrawer holds an app's debug-only tools, as plugins. <!-- swiftui:line -->

Their conventions carry over: value types, typed errors, `checked:` spellings that throw where <!-- performance:line -->
the plain spelling traps, tests with Swift Testing. <!-- performance:line -->
Their conventions carry over: value types, typed errors, tests with Swift Testing. <!-- !performance:line -->
<!-- !blank:end -->
<!-- blank:begin -->

## Building blocks

Each session starts with the owner's own libraries, found on GitHub by a SessionStart hook
(`scripts/building_blocks.py`). Where this project can use one, it comes before hand-written code
or a third-party package for the same job.
<!-- blank:end -->

## Workflow
<!-- !blank:begin -->

### Adding a feature

A feature is done when it has all of these. Copy what its sibling features in the module already
have.

1. **Code and docs.** The implementation, with doc comments per "Docs" below. A new module gets a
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

### What to run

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
<!-- !blank:end -->

### Pushing

<!-- !trunk:begin -->
Push finished work to `main` yourself; don't wait to be asked, and never end a task with
<!-- !trunk:end -->
<!-- ci:begin -->
<!-- !trunk:begin -->
finished commits unpushed. Every push to `main` releases a patch version, and CI minutes are
scarce, so push once per batch rather than once per commit: when the work the owner gave you is
done (the whole request, or Ready is empty when working the backlog), push everything it
produced together.
<!-- fly:begin -->
Every push also deploys to Fly.io.
<!-- fly:end -->

1. Verify the committed state in a clean worktree: `bazel test //...` in debug, then
   `--config=release`.
2. Push, then watch the Release and DocC workflows to green, and fix anything that breaks.
3. Don't add CI steps that rebuild without the owner's approval.
<!-- !trunk:end -->
<!-- trunk:begin -->
Ship finished work yourself; don't wait to be asked, and never end a task with finished work
unmerged. `main` takes changes only through Trunk's merge queue, and every merge releases a patch
version, so ship once per batch: when the work the owner gave you is done (the whole request, or
Ready is empty when working the backlog), put everything it produced on one branch.
<!-- fly:begin -->
Every merge also deploys to Fly.io.
<!-- fly:end -->

1. Verify the committed state in a clean worktree: `bazel test //...` in debug, then
   `--config=release`.
2. Push the branch, open a pull request (`gh pr create`) and queue it with a `/trunk merge`
   comment (`gh pr comment --body "/trunk merge"`). Trunk tests it on a `trunk-merge/` branch
   against the current `main` and merges it once the checks `.trunk/trunk.yaml` names pass.
3. Watch it merge (`gh pr view --json state`), then the Release and DocC workflows to green, and
   fix anything that breaks in a new pull request.
4. Don't add CI steps that rebuild without the owner's approval. A job that must pass before a
   merge goes in `.trunk/trunk.yaml`'s `required_statuses` by its name, and in branch
   protection's required checks.
<!-- trunk:end -->
<!-- ci:end -->
<!-- !ci:begin -->
finished commits unpushed. Push once per batch: when the work the owner gave you is done (the
whole request, or Ready is empty when working the backlog), push everything it produced together.
There is no CI, so nothing checks a push but you: verify the committed state in a clean worktree
first, `bazel test //...` in debug, then `--config=release`. <!-- !blank:line -->
first, with the project's own build and tests. <!-- blank:line -->
<!-- !ci:end -->

## House rules

### Code (*default*)
<!-- blank:begin -->

- **Declarative and composable.** Describe what a value is, not the steps that build it. Prefer
  small types and functions that compose over flags, configuration objects and long imperative
  bodies. A caller should be able to read an expression top to bottom and know the result.
- **Don't reinvent the wheel.** If the language's ecosystem already has it, use it: the owner's
  libraries (Building blocks above) where they fit, then the standard library, then
  well-maintained packages. Write it yourself only when nothing fits, and say which package was
  rejected and why in the commit message.
- Names come from established libraries or the literature, familiar programmer terms first.
  Never invent names. One name per concept. Spell names out.
- Delete unused API rather than keeping it.
- Small files, one main type each.
- No hooks added only for tests.
<!-- blank:end -->
<!-- !blank:begin -->

- **Declarative and composable.** Describe what a value is, not the steps that build it. Prefer
  small types and functions that compose (modifiers returning a new value, result builders,
  protocol extensions) over flags, configuration objects and long imperative bodies. A caller
  should be able to read an expression top to bottom and know the result.
- **Don't reinvent the wheel.** If the Swift ecosystem already has it, use it. Before writing a
  data structure, algorithm, parser, concurrency primitive or test tool, look in this order:
  1. The owner's libraries (Building blocks above).
  2. Apple: the standard library and Foundation, then Apple's open-source packages
     (swift-collections, swift-algorithms, swift-async-algorithms, swift-log, swift-nio, …), then
     the platform frameworks where every target, Linux CI included, has them. <!-- ci:line -->
     the platform frameworks where every target, Linux included, has them. <!-- !ci:line -->
  3. Well-maintained community packages (Mockable and swift-property-based are already the
     picks for mocks and property tests).

  Write it yourself only when nothing fits: the package can't support the platforms, can't meet
  a measured performance need, or would pull in far more than the job needs. Say which package
  was rejected and why in the commit message.
- Public types are value types by default. Use a reference type (a class or an actor) where callers
  need reference semantics: identity, state they share, or a lifetime to manage (a subscription
  that cancels when released). Mutation returns a new value or is a clearly named `mutating`
  method; no shared mutable state reached through globals.
- Use the standard library's `Atomic`/`Mutex` or swift-atomics for shared state. No hand-rolled
  atomics.
- Names come from established libraries or the literature, familiar programmer terms first.
  Never invent names. No synonym typealiases; one name per concept. Spell names out.
- Delete unused API rather than keeping it.
- Small files, one main type each. Vocabulary a body needs goes in a `fileprivate` extension on
  the type it describes (`extension User { fileprivate func matches(_ term: String) -> Bool }`),
  so the body reads as a sentence.
- No hooks or SPI added only for tests.
- Underscored Swift features (`@_spi`, `_modify`, `@_effects`, `@_exported`) are fine where they
  help. Apple private API is not (undocumented symbols, private selectors or frameworks, anything
  App Review rejects).

### Seams and composition (*default*)

How code that reaches past the process is split: networks, disks, clocks, other services. A pure
library with none of that can skip this section.

- **Layers with one job each.** A transport (HTTP, a file) knows nothing of the domain. A service
  built on it speaks one API. Persistence and features build on services. A module depends only
  on layers below it. Where two modules' models meet, an adapter in the module that imports both
  translates between them, rather than one importing the other. A few lines duplicated across
  modules cost less than coupling them; say so in a comment where it happens.
- **A protocol at every seam.** Anything a test must replace is a protocol marked `@Mockable`.
  Its production conformer is internal and takes the protocol's name with a leading underscore
  (`_SearchService`), so autocomplete offers the protocol. Beside it, a `Factory` on `Container`
  (DependencyInjection) returns it as the protocol, scoped on purpose: `.cached` for one instance
  that holds state, `.shared` for one instance while anyone holds it, unique otherwise. Callers
  resolve it with `@Injected`, `@LazyInjected` or `@ConstructorInjected`, never by naming the
  conformer.
- **The executable is the composition root.** Modules ship working defaults (an in-memory store);
  the executable registers what production swaps in (the store on disk) at startup.
- **Async work is a pipeline of values.** With Afluent, a call returns a lazy unit of work
  (`DeferredTask`) built from operators (`flatMap`, `tryMap`, `decode`, `handleEvents`,
  `tryCatch`, and `shareFromCache` so identical simultaneous requests make one call). Nothing runs
  until `execute()`, so callers compose, retry and cancel it freely.
- **Time is a dependency.** Code that waits, debounces or times out takes a clock registered on
  `Container` (`AnyClock<Duration>`), never an inline `Task.sleep` or `ContinuousClock()`. Tests
  register a `TestClock` (swift-clocks) and advance it.
- **State is an enum of what can be true.** A screen, a response or a load is an enum with a case
  per state (`prompt`, `loading`, `results([User])`, `noResults(String)`, `failed`), mapped once
  from the outcome, not optionals and flags that can disagree.
- **Isolation states its reason.** Mutable state reached from async callers lives in an actor, or
  behind `Mutex` where the hops would cost too much; a comment says which and when to switch.
- **Literals checked at compile time.** A literal URL is `#URL("…")` (the URL macro), not
  `URL(string:)!`. A force unwrap or trap that remains has a comment proving it can't fire and
  why a crash beats a thrown error no caller could handle.
- **Logging.** A type that logs has one `private static let logger`: swift-log's
  `Logger(label: "<module>.<Type>")`, or `os.Logger(subsystem:category:)` in Apple-only code,
  keeping user data private. Levels: `debug` a path taken, `info` a notable event, `notice` a
  degraded result (cached data served), `error` a failure; cancellation is not a failure. Tests
  don't pin logs.
<!-- !blank:end -->

### Tests (*default*)
<!-- blank:begin -->

- Each test is self-contained and portable: no assertion or setup helpers, not DRY; a test
  copied to another file still works. Shared fixture data is tolerated; shared assertions are not.
- Test names state the rule they pin ("An empty name is refused").
- **Sociable.** A test runs the real code under test and its real collaborators wherever they are
  fast and deterministic, and replaces only the seams that reach out (network, disk, clock) or
  that it must steer.
- **Shape.** Arrange; then act; then assert, with a blank line between. Name the values
  `expected…` and `actual`.
- **Deterministic.** Never sleep to let something happen: order concurrent work with gates the
  test opens, and advance a test clock.
- **Unhappy paths.** Every failure a seam can produce (a timeout, no network, a malformed
  response, a missing resource) has a test of what the caller sees.
- Randomized tests are seeded so a failure reproduces from its seed alone.
<!-- blank:end -->
<!-- !blank:begin -->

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
  this file that StandardByLaws can check, called bylaws: injected clocks and dependencies, hidden
  implementations, state in one value, labelled flags, modules named for what they hold, Swift
  Testing, no real sleeps.
  For DependencyInjection it also checks that factories return protocols and that types hold <!-- app:line -->
  dependencies with an injection macro. <!-- app:line -->
  When a bylaw fails, fix the code. Where it doesn't fit, accept that violation in a baseline, report
  the bylaw as a warning (`.advisory(.labelledFlags)`) or leave it out (`.without(.labelledFlags)`),
  with a comment saying why (`docs/agents/architecture-tests.md`).
<!-- architecture:end -->
<!-- !blank:end -->

### Docs (*default*)

- Describe the current API. No history ("previously", "renamed"), design debates, comparisons
  with other libraries, or benchmark numbers in doc comments or READMEs. Complexity bounds are
  fine.
- Doc comments: a one-line summary, then parameters, return value, complexity, and what traps or
  throws.
<!-- !blank:begin -->
- `//` comments say why, where the code makes a choice a reader would question: the data
  structure, an actor over a `Mutex`, deliberate duplication, a force unwrap, the package rejected
  and when it would become the right one. Doc comments describe the API; these record decisions. A
  comment that restates the code is deleted.
- The README's examples are tests (`Tests/ProjectNameTests`).
- The README is the front page: what the project is, how to install or run it, one short example,
  and links. Everything else (guides, every option, reference) goes in the DocC catalogs, which
  the README links to. A section that grows past a screen moves out there.
- Every session loads this file, so keep it to rules: Layout gives a module one line, and detail
  goes in `docs/agents/` or DocC. `//tools:agents_md_test` fails when the file is over its budget.
- Run prose docs (READMEs, DocC articles, doc comments, this file and `docs/agents/`) through the
  `humanizer` skill (`/humanizer`) before committing them; not code, `//` comments, commit
  messages or backlog items.
<!-- !blank:end -->
<!-- blank:begin -->
- Comments say why, where the code makes a choice a reader would question: the data structure,
  deliberate duplication, the package rejected and when it would become the right one. Doc
  comments describe the API; these record decisions. A comment that restates the code is deleted.
- The README is the front page: what the project is, how to install or run it, one short example,
  and links. Everything else (guides, every option, reference) goes in the project's docs, which
  the README links to. A section that grows past a screen moves out there.
- Every session loads this file, so keep it to rules: Layout gives a module one line, and detail
  goes in `docs/agents/` or the project's docs.
- Run prose docs (READMEs, doc comments and this file) through the `humanizer` skill
  (`/humanizer`) before committing them; not code, comments, commit messages or backlog items.
<!-- blank:end -->

### Git (*default*)

- Commit message style: `[main] - <summary>`.
- One commit per finished feature or fix, after its suites pass.
- Never file bugs with third-party projects; record them locally.
<!-- !blank:begin -->

## API conventions (*default*)

### Errors

<!-- !performance:begin -->
- **Everything that can fail throws** a typed, payload-free error from its one spelling
  (`Greeting(name:)` throws `EmptyName`). There are no second throwing spellings, no nil-returning
  variants and no traps that can fire at run time; `try?` gives `nil`. Spellings that trap, each
  with a throwing twin, suit only a benchmarked library whose API runs in its callers' hot loops
  (graphs, collections, numeric kernels), which the project template renders with
  `--performance`; its README says when that fits. Anywhere else, and wherever input comes from
  users, the network or files, keep throwing: a caller can ignore an error, but not a crash.
<!-- !performance:end -->
<!-- performance:begin -->
- **Plain spellings trap** on a precondition failure, like an `Array` subscript. They are the
  fast path.
- **`checked:` spellings throw** a typed, payload-free error (`Greeting(checkedName:)` throws
  `EmptyName`). There are no nil-returning variants; `try?` gives `nil`.
<!-- performance:end -->
- **Invariant-breaking mutations throw on the plain spelling** and change nothing, with one typed
  error per invariant whose cases make a single `catch` exhaustive.
- **Queries whose failure is the answer return a witness** (`findCycle() -> Cycle?`), not an
  error.

### Shapes

- Results are dedicated types, not tuples.
- Lazy views end in `View`; the materialized form drops the suffix.
- Materializing operations are static factories on a target the caller picks.

<!-- performance:begin -->
### Performance patterns

- Public value types are copy-on-write structs, `@frozen`, with `@usableFromInline` internals.
  Hot generic code is `@inlinable`; parameters are `some` generics, never `any`.
- Copy-on-write: the uniqueness check is inlined and the reallocation slow path is
  `@inline(never)`. Bulk mutations check uniqueness once, outside the loop.
- Traps measured in past projects: nested functions capturing mutable locals (boxed, retained
  per step); generic iterators stored in arrays (use integer cursors); reading a struct out of a
  class property (copies and retains); lazy maps capturing `self`.
- Write overflow guards as comparisons (`x <= Int.max / 4`), not a discarded
  `multipliedReportingOverflow` result.
<!-- performance:end -->
<!-- !blank:end -->
