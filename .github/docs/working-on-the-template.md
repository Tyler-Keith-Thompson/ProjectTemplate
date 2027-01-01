# Working on the template


The template is itself a working library project under the placeholder name `ProjectName`: the
root `README.md`, `AGENTS.md` and the rest are what every new project starts with. The template's
own README (`.github/README.md`, which GitHub shows in place of the root one), these pages
(`.github/docs/`), `bootstrap.sh`, `template.py`
and `templates/` stay behind.

## Optional pieces

Every optional piece (`benchmarks`, `mutation`, `fuzz`, `differential`, `compilation`, `architecture`, `wasm`, `explore`, `views`, `examples`, `ios`, `watchos`, `tvos`, `visionos`, `android`, `windows`, `apple_simulator`, `apple_docs`, `macos_docs`, `performance`, `library`, `server`, `embedded`, `mcp`, `app`, `blank`, `fly`, `database`, `litestream`, `swiftui`, `simulator`, `wasi`, `ci`, `trunk`, `swiftpm`) keeps
or drops the sections marked for it, in any text file. `litestream` is on with `fly` and `database`
together, `swiftui` with `app` or `views` (the lint stack and view-test packages they share), `simulator`
with `app`, `ios` or the `--simulator` option (the test host, `.bazelrc`'s simulator settings and `tools/ios.bzl`), `apple_docs` with a library
that has `simulator` or `apple_simulator` (each module documented on those platforms too), `macos_docs` with `views` or
`apple_docs` (the DocC workflow on macOS), and
`wasi` with `wasm` or `explore`: what any build for wasm32-wasi needs, `NON_WASI_PACKAGES` and its
manifest condition, so a render without either names neither WASI nor wasm. `swiftpm` is on unless
`--no-swiftpm` (app and mcp only): it marks the root `Package.swift` and everything that builds,
checks or describes it, and `!swiftpm` the Bazel-only rewordings. `template` is never on
in a render: it marks what only the template's checkout needs, such as `.bazelignore`'s `templates`.

- `# feature:begin` / `# feature:end` blocks (`//` in Swift and JavaScript, `<!-- -->` in
  Markdown); blocks nest, and `!feature:begin` / `!feature:end` marks a block kept when the
  feature is off;
- single lines ending in `# feature:line` or holding `<!-- feature:line -->` (table rows carry it
  inside their last cell, so the table still renders); a line may carry several, and is kept
  when all of them hold (`<!-- explore:line --><!-- !ci:line -->`);
- dormant lines, `#| code` or `//| code`, inside a block or on a marked line: comments in the
  template, uncommented when kept. They are how `scripts/modules.py`, `MODULE.bazel` and the
  release workflow's deploy job carry server and Fly.io content without the template building or
  running it in place.

The markers are removed either way. Whole files that belong to one piece are listed in
`bootstrap.sh` (`remove_unless`). When adding anything optional to the template, mark it the same
way. Keep a numbered-list item that gets marked last in its list, so removing it leaves the
numbering intact.

## Where things are

| Piece | Where | Notes |
|---|---|---|
| One module table | `scripts/modules.py` | Writes `Package.swift`, every `BUILD.bazel`, the umbrella, `swift/Package.swift`; `//:package_swift_test` keeps them honest (targets, dependencies, resources, library products) |
| Swift version | `SWIFT`, `SWIFT_TOOLCHAIN` in `scripts/modules.py` | Generated into the manifests and replaced in `SWIFT_SITES` from the record in `tools/swift_version.bzl`; `template.py` renders with the project's versions |
| Warnings as errors | `tools/swift_rules.bzl` | First-party only; dependencies build quietly (`.bazelrc`) |
| Swift 6 mode, one package name | `tools/swift_rules.bzl` | So `package` access and retroactive conformances agree with SwiftPM |
| Debug default, release config | `.bazelrc`, `justfile` | Release uses its own output base; `debug-only` tags keep ordinary tests out of release |
| Analysis-cache guardrail | `.bazelrc` | `--noallow_analysis_cache_discard` |
| Remote cache | `tools/bazel`, `tools/buildbuddy.bazelrc`, `tools/buildbuddy-credentials`, CI | BuildBuddy, on when the login Keychain holds the key: Bazelisk runs `tools/bazel`, which adds the BuildBuddy rc file, and a credential helper hands Bazel the key per request. Large outputs move in content-defined chunks (`--experimental_remote_cache_chunking`). CI writes the same flags from the `BUILDBUDDY_API_KEY` secret (`just ci-secrets`). `user.bazelrc.example` is the manual setup for a machine without a Keychain. |
| CI image | `ci-image/`, CI | `ghcr.io/tyler-keith-thompson/swift-bazel:<swift>-<bazel>`: the `swift` image with Bazelisk and the Bazel in `.bazelversion` already downloaded, so CI's Bazel jobs install nothing. The package is private: each project's repository gets Read under Manage Actions access in its settings, and the jobs pull with their `GITHUB_TOKEN` (`packages: read`). `ci-image/build.sh --push [<swift>...]` builds it for arm64 and amd64 and pushes it (gh needs `write:packages`): `SWIFT` and `SWIFT_TOOLCHAIN` (`scripts/modules.py`) for the template's workflows by default, and the higher versions in its `swift_versions` list for projects that raise their floor (add one there first); run it after changing `.bazelversion` or the template's Swift version. `just modules` writes the tags into the workflows. Bootstrap leaves the directory out of projects. Bazel's downloads persist between runs in `actions/cache` (`~/.cache/bazel-repository`, keyed on `MODULE.bazel.lock` and `swift/Package.resolved`). |
| Xcode project from the graph | `just generate` | rules_xcodeproj, into `xcode/`; schemes derived from `Tests/*` |
| DocC site | `tools/docc.bzl`, `just docs`, `docc.yml` | One archive per module, merged; published to gh-pages. A library with other Apple platforms (`apple_docs`) adds each one's symbol graph (`docc_symbol_graph`, `DOCS_PLATFORMS`), dormant (`#|`) in the template's checkout, so a change there is checked in a `--library --simulator --watchos` render (`bazel test //tools/docc_platforms:docc_platforms_test`, `just docs`) |
| Benchmarks (opt-in) | `Benchmarks/`, `tools/benchmarks.bzl`, `scripts/bench_simulated.py` | Separate package, ordo-one/benchmark, generated from `BENCHMARKS` in `scripts/modules.py`; `BASELINE` entries, committed `main` and `simulated` baselines. Simulated counts are cached Bazel outputs, one `no-sandbox` action per target, so only targets whose inputs changed are measured |
| Mutation testing (opt-in) | `scripts/mutate.py`, `scripts/mutants/` | Mutant schemata over a scratch SwiftPM copy outside the repository (`~/Library/Caches/<project>-mutation`); `<PROJECT>_MUTANT` picks the live mutant. A spec's simulator test targets run through Bazel in a second copy there, the whole checkout with the schemata applied: one build, then a `bazel test` per mutant the Mac tests let through, the variable passed on through an `env_inherit` the copy adds to each `ios_unit_test`; the copy's Bazel server is shut down at the end |
| Fuzzing (opt-in) | `Fuzz/`, `scripts/fuzz.py` | libFuzzer through `LLVMFuzzerRunDriver` (each target's `@main` calls `runFuzzer`); swiftly's toolchain, `<PROJECT>_FUZZ_SWIFT` picks its version; corpus in `Fuzz/Corpus/`, crashes in `Fuzz/Crashes/` |
| Compile-time tests (opt-in) | `templates/compilation/`, `scripts/modules.py` (`COMPILATION_TESTING`) | pointfreeco/swift-compilation-testing. Its rows (the package, `GreetingsCompilationTests`, the WASI and Windows opt-outs) are dormant in the template. A test target that depends on the product gets `<Target>Modules` (`tools/compilation_testing.bzl`): links to the swiftmodules and plugins its deps reach, and copies of their C module maps that name each header by its execution-root path, linked beside them, all beside the test binary (on macOS under bazel-out, on Linux in the runfiles), where the package searches as it does SwiftPM's build directory. Its `swift_test` is `no-sandbox` for the compiler's plugin sandbox. `just spm-test` sets `SWIFT_EXEC`. `tools/compile_failure_test.bzl` stays for simulator fixtures |
| Architecture tests (opt-in) | `templates/architecture/`, `scripts/modules.py` | StandardByLaws over `Sources/**` and `Tests/**`, with `DependencyInjectionBylaws` in the app type. Its rows (the package, `ArchitectureTests`, its `SOURCE_READING_TESTS` entry, the WASI and Windows opt-outs) are dormant in the template; the opt-out tables have a line for each combination with `compilation`. swift-bylaws pins swift-concurrency-extras exactly, so the app's minimum for it is lower with the option. A project without SwiftPM takes it too: `MODULE.bazel` marks the root |
| Differential testing (opt-in) | `Differential/`, `scripts/differential*.py` | `DIFFERENTIAL_DEPENDENCIES` in `scripts/modules.py` writes the package's BUILD.bazel and Package.swift; areas are discovered by file name |
| WebAssembly tests (opt-in) | `scripts/wasi_test.py`, `scripts/modules.py` | The generated `Package.swift` reads `<PROJECT>_WASI_TESTS` (marked `wasm` in the generator); builds in `.build/wasm`. `NON_WASI_PACKAGES` (marked `wasi`: with `--wasm` or `--explore`, any type that takes them) links a package's products on every platform but WASI |
| Browser explorer (opt-in) | `Explore/`, `docc.yml` | ElementaryUI and JavaScriptKit (PackageToJS); the workflow job is dormant (`#|`) in the template, so only `--explore` projects run it |
| Mocks (off until needed) | `scripts/modules.py` (`MOCKING`), `tools/BUILD.bazel` | Mockable row commented out in `PACKAGES`; a module depending on it gets `MOCKING` in debug only, in both build systems |
| CI | `templates/ci/.github/workflows` (copied into projects with CI; the template repository runs no workflows) | Linux arm64 Bazel tests on branches and PRs; tag-and-release on main |
| Test support | `Tests/ProjectNameTestSupport` | Tags and shared fixtures; data only |
| Executables | `EXECUTABLES` in `scripts/modules.py` | `.executableTarget` in SwiftPM, `swift_binary` in Bazel, a run scheme in Xcode; left out of the umbrella and the docs |
| Example modules | `EXAMPLE_MODULES` in `scripts/modules.py` | Targets in both build systems with no library product, umbrella import or DocC archive; `tools/examples.bzl` (generated) tells the root BUILD which packages to leave out of the docs; only executables, tests and other examples may depend on one |
| Modules outside the umbrella | `NON_UMBRELLA_MODULES` in `scripts/modules.py` | A library product and DocC archive like any module, but no `@_exported import` in the generated umbrella, for a module adopters import on purpose (a test-support back end); `//:package_swift_test` also checks the manifest's library products against the Bazel graph |
| Test-only umbrella | `PROJECT` in `TESTING_MODULES` in `scripts/modules.py` | Off until a project lists its own name there. The generated umbrella then imports the modules in `TESTING_MODULES` and takes `always_include_developer_search_paths` like them, for a package adopters import from test targets alone. Without it `check()` still refuses a Testing module the umbrella would import. Checked on a scratch render, as below |
| Modules that import Testing | `TESTING_MODULES` in `scripts/modules.py`, `tools/docc.bzl` | Empty until a project adds one. A shipped test helper (a `Trait`, an assertion recording an `Issue`) gets `always_include_developer_search_paths` on its `swift_library` and its `docc_archive`, since rules_swift puts Testing on the developer search paths of testonly targets alone. `check()` refuses a name not in `MODULES`, an iOS or firmware module, one the umbrella imports, a module depending on one without being listed, and an executable depending on one. Checked on a scratch render with a sample row, since the template ships none |
| Apple-only modules | `APPLE_ONLY_MODULES` and `MACOS_MODULES` in `scripts/modules.py` | Empty until a project adds one. A listed module's `swift_library` gets `target_compatible_with`, and Bazel skips its dependents with it, `//:package_swift_test` included. `apple_oses` follows the dependencies for everything else: the umbrella takes such modules in a `select` and imports them under `#if`, Package.swift leaves them and their dependents out on a host that isn't a Mac (`appleOnlyTargets`), and a `MACOS_MODULES` one gets no other platform's symbol graph. Check a change there in a `--library` render with a module that imports CryptoKit and one that imports CoreServices: `just test`, `just spm-test` and `just docs` on the Mac, then `bazel build //...`, `bazel test //...` and `swift test` in the CI image |
| Package traits | `PACKAGE_TRAITS` in `scripts/modules.py` | Empty until a project adds one. `package_declaration` writes `traits: [...]` in Package.swift and `swift/Package.swift` alike; a package not listed is declared as before. rules_swift_package_manager resolves and reads packages through SwiftPM, so it honors them. `check()` refuses an unknown package, a value that isn't a list and a repeated trait |
| Source-reading tests | `SOURCE_READING_TESTS` in `scripts/modules.py` | Empty until a project adds one or `--architecture` does. A listed test target's `swift_test` gets as `data` the file that marks the root (`//:Package.swift`, or `//:MODULE.bazel` without `swiftpm`), a `srcs` filegroup (Swift files and DocC pages) of every directory under `Sources/`, and one (Swift files) of every test target's and the test-support module's directory under `Tests/`; the filegroups are written only while the table names a target. Bazel makes `#filePath` relative to the root of the runfiles, where the test runs, so the same lookup works under SwiftPM. The target's Xcode bundle links `//tools:run_from_workspace`, a C constructor that changes directory to the `BUILD_WORKSPACE_DIRECTORY` rules_xcodeproj's schemes set, as Xcode starts tests elsewhere; `bazel test` never runs it, so check a change there with `just generate --no-open` and `xcodebuild test` on the scheme. `check()` refuses an unknown or repeated name and a simulator-only target |
| Module resources | `RESOURCES` in `scripts/modules.py`, `tools/resources.bzl`, `tools/ResourceBundleInfo.plist` | Empty until a project adds one. A module's `(rule, path)` entries, the rule `"process"` or `"copy"`, become `resources:` in Package.swift and, in Bazel, `module_resources`: `<Project>_<Module>.bundle` laid out as SwiftPM lays it out, in the runfiles of whatever links the module (macOS and Linux), an `apple_resource_bundle` of the same name and contents that rules_apple nests in an app or test bundle, and a generated `Bundle.module` that looks in both. The runfiles target offers no files of its own, since rules_apple would copy a `swift_library`'s `data` files into the bundle's root, and the macro exports the resource files for checks that compare a bundle with its sources. `check()` refuses an unknown module, a firmware module, a path that doesn't exist or leaves the module, a path listed twice or inside another, and a module holding a `PrivacyInfo.xcprivacy` that it doesn't list. `//:package_swift_test` compares each target's `resources:` entries, rule and path, with those of the `module_resources` target in the module's `data`, so a manifest that lost one fails there rather than in `Bundle.module` at run time. The benchmarks' staging copies a module's resources with its sources; `just wasi-test` maps the checkout at its own path, where SwiftPM's `Bundle.module` looks. Checked on scratch renders with sample rows, since the template ships none |
| Simulator tests beside the Mac's | `SIMULATOR_TESTS` in `scripts/modules.py` | Empty until a project adds one. A listed test target keeps its Package.swift target, swift_test and Xcode bundle, and gains `<Target>Simulator`, an `ios_unit_test` hosted by `tools/test_host` (tagged `manual`, so Linux never builds it), incompatible off macOS, of `<Target>SimulatorLibrary`: the same sources built for iOS alone, with Apple-only products listed plainly and without the Mac library's `data`, which rules_apple would flatten into the bundle as resources. `check()` refuses an unknown target, one that runs in the simulator alone already (an iOS module or a `//` label among its dependencies), and any simulator test (listed, or of an iOS module) without `tools/test_host` and `.bazelrc`'s `--local_resources=simulator`, which only the app type and `--ios` ship; without them it refuses `IOS_MODULES` too, as the root BUILD then has no `tools/ios.bzl`. The Mac half must run at least one test (rules_swift's runner fails a run of none). Checked on scratch app and `--views` renders with a sample row, since the template ships none |
| Live tests | `LIVE_TESTS`, `LIVE_TEST_TAGS` in `scripts/modules.py`, `tools/live_tests.bzl`, `just live-test` | Empty until a project adds one. A listed test target reaches a real service with a credential from `TEST_ENVIRONMENT`: its `swift_test` alone carries `LIVE_TEST_TAGS` (`manual`, `requires-network`, `external`, `no-remote`, `no-cache`), so `bazel test //...` never runs it and no cache keeps its result, while `bazel build //...` still builds its library. Package.swift leaves it out (so `swift test`, `just wasi-test` and the Windows job never run it), and `tools/live_tests.bzl` (generated) tells the root BUILD to leave it out of `//:package_swift_test` and the "All tests" scheme. `check()` refuses an unknown name, one listed twice, and a live test in `PERFORMANCE_TESTS` or any simulator table, or one that runs in the simulator alone. Checked on scratch renders with a sample row (`template_test.py`), since the template ships none |
| Macros | `MACROS` in `scripts/modules.py`, `tools/swift_rules.bzl`, `tools/compile_failure_test.bzl` | Empty until a project adds one. A row is a compiler plugin: a `.macro` target in Package.swift and a `swift_compiler_plugin` in Bazel, in the `plugins` of each module that lists it; a test target that lists it links `<Plugin>Library`, its sources compiled as a library in the test's package with the entry point renamed. No product, docs or umbrella import (`tools/macros.bzl`, generated, tells the root BUILD). `//:package_swift_test`, the benchmarks' source aspect and `scripts/mutate.py` follow plugins as dependencies. `swift_compile_failure_test` type-checks a fixture in `Tests/CompileFailures` (left out of the test bundles by name) with the plugins of its deps' transitive modules loaded, once each and sorted, as `swift_library` loads them and passes when the expected errors appear. Checked on a scratch render with a sample row, since the template ships none |
| Command plugins | `PLUGINS` in `scripts/modules.py`, `Plugins/<name>/` | Empty until a project adds one. A row (name, verb, description, reason) is a `.plugin` target and product in Package.swift, run with `swift package <verb>`; a reason asks for `.writeToPackageDirectory`, `None` for no permissions. Bazel builds none of it: no BUILD.bazel in `Plugins/`, and `//:package_swift_test` and `//:docs` read only `Sources/` and `Tests/`. `check()` refuses a duplicate name or verb, a name taken by a module, macro, executable or test target, and a plugin with no Swift sources. `scripts/mutate.py` leaves plugins out of its pruned manifest, the benchmarks stage a placeholder source for each, and the server image's context lets `Plugins/` in. Checked on a scratch render with a sample row, since the template ships none |
| Server type | `templates/server/` | Vapor, Docker, a k6 load test, optionally Fly.io, SQLite and Litestream |
| Blank type | `BLANK_FILES` in `bootstrap.sh`, `blank` and `!blank` sections | A project in any language: the root's agent setup alone (`AGENTS.md`, `CLAUDE.md`, `README.md`, `.claude/settings.json` without the Bazel permissions, `scripts/building_blocks.py`, `tools/load-gate`, `LICENSE`, `.gitignore`, the justfile's `template-update`). Text no language needs stays shared; Swift's is marked `!blank`, and a neutral rewording of it `blank`. It takes no options, and `retype` refuses it |
| MCP type | `templates/mcp/` | `Tools` (`ToolServer`, `ToolHandler`), the stdio executable, `just install` |
| App type | `templates/app/`, `IOS_MODULES` in `scripts/modules.py` | iOS modules get `target_compatible_with` iOS and no docs; Package.swift declares only the packages its own targets use; a test target depending on one becomes an `ios_unit_test` hosted by `tools/test_host` (a logic test can't give a window a scene) on `tools/test_host:runner` (`tools/apple_simulator`'s rule with `platform = "ios"`, which drives `xcodebuild test-without-building` and filters Swift Testing by the module in `env` `PRODUCT_MODULE_NAME`), with a `Snapshots` resource bundle; `tools/ios.bzl` (generated) tells the root BUILD which packages to leave out of the docs and `//:package_swift_test`. Lint is an aspect (`tools/lint.bzl`) over `swift_library` targets with no external workspace |
| Views option | `templates/views/`, `APPLE_ONLY_PACKAGES` and `APPLE_ONLY_TESTS` in `scripts/modules.py` | A library's SwiftUI modules: `#if canImport(SwiftUI)` sources, tests on the Mac under `#if os(macOS)`; a test target on SnapshotTesting gets `__Snapshots__` as `data` (Bazel) and excluded (SwiftPM). Lint (`tools/lint.bzl`, `third_party/`, `.swiftlint*.yml`) is shared with the app type, marked `swiftui` |
| Embedded type | `templates/embedded/`, `FIRMWARE_MODULES` in `scripts/modules.py` | `embedded_swift_module` per firmware module and `embedded_swift_firmware` (`tools/embedded.bzl`); the ESP-IDF build runs Bazel before compiling the app, checks the modules' architecture against the chip's, and keeps the GOT that Swift's position-independent code needs (`Firmware/main/swift.lf`) |
| Example module | `Sources/Greetings`, `Tests/GreetingsTests` | The house style: composable value type, a plain spelling that throws (trap and `checked:` spellings with exit tests under `performance`, dormant `//|` lines here, so the template's own build tests the throwing one), hand-worked, edge and property tests |
| Agent instructions | `AGENTS.md` (`CLAUDE.md` includes it), `docs/agents/` | AGENTS.md, which every agent session loads: layout, commands, building blocks, feature checklist, house rules, API conventions, each a short rule. The step-by-step how-tos for one kind of change (each `scripts/modules.py` table, resources, generated sources, macros, command plugins, the Swift floor and CI image, WASI, the simulated benchmark baseline) are files in `docs/agents/` that AGENTS.md points to, so a session reads one only for that change. Put a new how-to there, not in AGENTS.md; a file only an option renders goes in that option's `remove_unless` in bootstrap.sh (`wasm.md`, `benchmarks.md`) |
| Size of `AGENTS.md` | `tools/agents_md_test.py` | `BUDGET`, in characters, for the file every session loads; `//tools:agents_md_test` fails over it. In this repository it reads the unrendered file, every option's text together. `--blank` has nothing to run it with, so it gets the rule alone |
| Claude permissions | `.claude/settings.json` | `just`, `bazel build/test/query`, read-only git, `tools/load-gate --wait` (the line the load gate puts before a background command) |


## Checking a change

The template repository runs no CI, so these local checks are all that stands behind a push.

1. Validate the template in place: `just modules && just test && just spm-test && just docs`.
2. After touching a marked section, bootstrap each variant it affects into a scratch directory
   with `--yes` and test it:
   - `--library`, alone and with each of `--benchmarks`, `--mutation`, `--fuzz`, `--differential`,
     `--wasm` and `--explore`;
   - `--server` alone, with `--database`, and with `--fly --database`;
   - `--embedded` alone and with `--wasm`;
   - `--mcp`;
   - `--app --no-swiftpm` and `--mcp --no-swiftpm`, after touching anything marked `swiftpm`: no
     `Package.swift`, and no `just spm`, `spm-test`, `verify` or `package_swift_test` left in it;
   - `--blank`, after touching `AGENTS.md`, `README.md`, `.gitignore`, the justfile or a file in
     `BLANK_FILES`: no marker left, and no Swift, Bazel or SwiftPM rule in its `AGENTS.md`;
   - `--app` alone and with `--benchmarks --mutation`;
   - `--library --views`, `--library --ios`, `--server --ios` and `--library --simulator`;
   - after touching `tools/apple_simulator`, a `tools/<platform>` runner, the watchOS, tvOS or
     visionOS tables or the simulator code in `scripts/mutate.py`, `--library --watchos --tvos
     --visionos` and `--library --watchos --simulator --mutation`;
   - after touching `templates/watch_app`, `templates/watchos` or anything marked `watchos` in the
     app type's files, `--app --watchos`, then `just test` (the watch simulator and device runs and
     the hosted launch test) and `just run-watch` there;
   - after touching `templates/android` or the lowercase path renaming in bootstrap.sh,
     `--library --android`, then `just android-test` there;
   - after touching `templates/windows` or the Windows tables in `scripts/modules.py`,
     `--library --windows`, then `just windows` there from a repository on GitHub;
   - after touching anything marked `performance` (the Greetings example and every sample that
     calls it), `--library --performance` and `--server --performance`, with
     `--benchmarks --mutation --fuzz --differential --explore` on the library.
3. Run what the change touches in the bootstrapped project:

| Change | Also run |
|---|---|
| Server | `just spm`, `just load` |
| Fuzzing | `just fuzz -t 30`, `just fuzz-regress` |
| Differential | `just diff` |
| Compile-time tests | `just spm-test` and `just test`, on the Mac and in the CI image (`bazel test //...` and `swift test` there); after a change to `tools/compilation_testing.bzl`, add a `MACROS` row and DependencyInjection (a C module) to `GreetingsCompilationTests`, with a snippet using each |
| Architecture tests, or any example's Swift code | In a render of each type with `--architecture` (the app also with `--no-swiftpm`; a library also with `--wasm --windows --compilation`), `just resolve`, `just test` and, with SwiftPM, `just spm-test`; then a planted violation in `Sources/` and one in `Tests/`, each of which must fail `bazel test //Tests/ArchitectureTests` |
| WebAssembly | `just wasi-test` |
| Explorer | `just explore` |
| Embedded | `just firmware` |
| MCP | `INSTALL_DIR=<scratch> just install`, then pipe an `initialize`, `tools/list` and `tools/call` into the installed binary |
| App | `just lint`, `just smoke`, and after a change to how a screen looks, `just record-snapshots` with the images reviewed |
| Views | `just spm-test`, and after a change to how a view looks, `just record-snapshots` with the images reviewed, then the references copied back into `templates/views` |
| How macros build (`MACROS`, `tools/compile_failure_test.bzl`, what follows `plugins`) | In a `--library --benchmarks --mutation` render, add a `MACROS` row with swift-syntax, a module and test targets that list it, and a `Tests/CompileFailures` fixture; then `just test`, `just spm-test`, the benchmarks' release build, `just mutate <Plugin>`, and `bazel test //...` in the CI image |
| How command plugins build (`PLUGINS`) | In a `--library --benchmarks --mutation` render, add a row and a `Plugins/<name>` that writes a file; then `just modules`, `just spm`, `swift package --allow-writing-to-package-directory <verb>`, `just test`, the benchmarks' release build and `just mutate Greetings` |
| How modules that import Testing build (`TESTING_MODULES`, the docs' developer search paths) | In a `--library` render, add one with a public `#expect` helper, listed in `NON_UMBRELLA_MODULES` too, and a test target using it; then `just test`, `just docs`, `just spm` and `just spm-test` |
| How resources build (`RESOURCES`, `tools/resources.bzl`) | In a `--library --benchmarks --mutation` render, give `Greetings` a `Data/greetings.json` (`process`), a `PrivacyInfo.xcprivacy` and a `Fixtures/` directory (`copy`), and tests that read each through `Bundle.module` (through a `package` function of the module); then `just test`, `just spm-test`, `just docs`, `bazel test //Tests/GreetingsTests:GreetingsTestsBundle` (its `.xctest` must hold `Contents/Resources/<Name>_Greetings.bundle`), the benchmarks' release build, `just mutate Greetings` and `bazel test //...` in the CI image. Then the same in an `--app` render with a resource in an iOS module and a simulator test reading both: `just test`, and `bazel build //Apps/<Name>` (the `.ipa` holds both bundles) |
| How simulator tests build or mutate (`SIMULATOR_TESTS`, `simulator_test`, `run_simulated`) | In an `--app --mutation` render, add a module with code under `#if canImport(UIKit)`, its test target in `SIMULATOR_TESTS`, and a spec with a mutant only the simulator catches; then `just test`, `just spm-test` and `just mutate <Module> --all` |
| How view tests run in the simulators (`HOSTED_SIMULATOR_TESTS` on watchOS, `SIMULATOR_TEST_MINIMUMS`, `simulator_deps`, `docs_platforms`) | In a `--library --views --simulator --watchos --tvos --visionos` render, list `GreetingsUITests` in every simulator table and `HOSTED_SIMULATOR_TESTS`, give it `{"visionos": "26.0"}` in `SIMULATOR_TEST_MINIMUMS`, guard its view tests with `#if canImport(ViewInspector)` and give `GreetingsUI` a `viewinspector/ViewInspector` dependency; then `bazel test //Tests/GreetingsUITests/...` (each simulator log shows the view tests ran) and `just docs` |

After a change to `template.py` (or to what `add` and `remove` merge), run
`python3 template_test.py`. It commits a copy of this checkout, working tree included, to a scratch
repository, then checks that `add` and `remove` turn a stamped project into a fresh render with or
without an option plus the project's own edits, that they refuse what they should, and that a render
leaves out what git ignores. Like `template.py`,
bootstrap leaves it out of projects.

Write each commit so it stands alone: projects receive template commits through
`just template-update`, and a commit is what they review.
