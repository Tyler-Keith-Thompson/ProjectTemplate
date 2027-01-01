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
Sources/<Module>/                One directory per module
Sources/ProjectName/             Umbrella module (@_exported imports) and the landing DocC catalog
Plugins/<Plugin>/                SwiftPM command plugins <!-- swiftpm:line -->
Tests/<Module>Tests/             One test target per module; Performance/ holds speed-reliant tests
Sources/App/                     The Vapor application: configure(_:), routes, models <!-- server:line -->
Sources/ProjectNameServer/       The executable (@main): builds an Application, configures, serves <!-- server:line -->
Sources/Tools/                   The MCP server: a ToolHandler per tool <!-- mcp:line -->
Sources/ProjectNameMCP/          The executable (@main), projectname-mcp: serves the tools over stdio <!-- mcp:line -->
Sources/GreetingService/         The service the screen asks <!-- app:line -->
Sources/DesignSystem/            Color and font tokens (iOS) <!-- app:line -->
Sources/GreetingFeature/         The greeting screen, GreetingView (iOS) <!-- app:line -->
Apps/ProjectName/                The iOS app: the composition root and the debug drawer's trigger <!-- app:line -->
Apps/ProjectNameSmokeTests/      The one XCUITest, against the built app (`just smoke`) <!-- app:line -->
Apps/ProjectNameWatch/           The Apple Watch app the iOS app embeds <!-- app:line --><!-- watchos:line -->
tools/snapshots/                 assertBazelSnapshot <!-- app:line -->
Apps/ProjectName/                The iOS app (`manual`) <!-- ios:line -->
tools/test_host/                 The app iOS simulator tests run inside, and their runner <!-- simulator:line -->
tools/ui_test/                   The runner every UI test takes <!-- simulator:line -->
tools/watchos/                   The watchOS simulator tests' runner and host app <!-- watchos:line -->
tools/tvos/                      The tvOS simulator tests' runner and host app <!-- tvos:line -->
tools/visionos/                  The visionOS simulator tests' runner and host app <!-- visionos:line -->
tools/apple_simulator/           The rules those share <!-- apple_simulator:line -->
tools/docc_platforms/            The DocC rules' test <!-- apple_docs:line -->
tools/iphone/                    The `just phone-*` scripts and their test <!-- app:line -->
Sources/GreetingsUI/             GreetingCard, a SwiftUI view of a Greeting for macOS and iOS <!-- views:line -->
Tests/GreetingsUITests/          Its view and snapshot tests <!-- views:line -->
tools/lint.bzl                   `just lint`: SwiftLint and a11y-check <!-- swiftui:line -->
Tests/ProjectNameTests/          The README examples, verbatim <!-- library:line -->
Tests/ProjectNameTestSupport/    Shared test fixtures (data only)
scripts/modules.py               The module graph
scripts/mutants/<Module>.py      Planted bugs for `just mutate <Module>` <!-- mutation:line -->
Fuzz/Sources/Fuzz<Module>/       A libFuzzer target per module, in a package of their own <!-- fuzz:line -->
Differential/                    `just diff`; scripts/differential_<area>.py the references <!-- differential:line -->
Tests/GreetingsCompilationTests/ Compile-time tests <!-- compilation:line -->
Tests/GreetingsIOSCompilationTests/ The same for the iOS simulator <!-- compilation:line -->
tools/compilation_testing.bzl    Lays out the modules those snippets import <!-- compilation:line -->
Tests/ArchitectureTests/         Architecture tests: StandardByLaws' rules over Sources/ and Tests/ <!-- architecture:line -->
Explore/                         The browser explorer (`just explore`) <!-- explore:line -->
Examples/                        The example apps, a SwiftPM package of their own <!-- examples:line -->
Android/                         The Android app; Swift/ the library's JNI side <!-- android:line -->
Firmware/                        The ESP-IDF project; main/ is the app <!-- embedded:line -->
tools/                           Bazel rules and wrappers
docs/agents/                     The rules in full and how-tos, each read when its change comes up
tools/embedded.bzl               Modules compiled as Embedded Swift <!-- embedded:line -->
Dockerfile                       The production image, built with SwiftPM <!-- server:line -->
LoadTests/load.js                The k6 load test (`just load`) <!-- server:line -->
fly.toml                         The Fly.io app <!-- fly:line -->
.github/workflows/Windows.yml    SwiftPM's tests on Windows (`just windows`) <!-- windows:line -->
.github/workflows/WASI.yml       SwiftPM's tests on wasm32-wasi <!-- wasm:line --><!-- ci:line -->
.trunk/trunk.yaml                The checks Trunk's merge queue waits for <!-- trunk:line -->
litestream.yml                   SQLite replication to B2 <!-- litestream:line -->
```

<!-- benchmarks:begin -->
`Benchmarks/` is a SwiftPM package of its own, generated from `BENCHMARKS` in `scripts/modules.py`.
<!-- benchmarks:end -->
<!-- fuzz:begin -->
`Fuzz/` is a SwiftPM package of its own, built with swiftly's toolchain (`Fuzz/README.md`).
<!-- fuzz:end -->
<!-- examples:begin -->
`Examples/`'s `Package.swift` and `BUILD.bazel` files are hand-written; `just test` builds none of it.
<!-- examples:end -->
<!-- android:begin -->
`just test` builds none of `Android/`; read `docs/agents/android.md` before changing it.
<!-- android:end -->
<!-- windows:begin -->
`just test` checks nothing under `#if os(Windows)`; only `just windows` does
(`docs/agents/windows.md`).
<!-- windows:end -->

### Module graph

`scripts/modules.py` is the source of truth for modules, their dependencies, test targets, external
packages and platforms. `just modules` generates `Package.swift`, every `BUILD.bazel`, the umbrella <!-- swiftpm:line -->
packages and platforms. `just modules` generates every `BUILD.bazel`, the umbrella <!-- !swiftpm:line -->
module and `swift/Package.swift` from it. Never edit those by hand.

- A module name takes a `Module` suffix only when it would otherwise equal its main type's name
  (`GreetingModule` holds `Greeting`). No catch-all modules ("Core", "Utilities").

Before a change to the graph, read its how-to in `docs/agents/`:

- `module-graph.md`: modules, test targets, executables, external packages, mocks.
- `resources.md`: a module's resources, a test target's fixtures.
- `generated-sources.md`: Swift sources generated at build time.
- `macros.md`: macros and their compiler plugins.
- `plugins.md`: SwiftPM command plugins. <!-- swiftpm:line -->
- `compilation-tests.md`: compile-time tests. <!-- compilation:line -->
- `architecture-tests.md`: architecture tests, and how to leave a rule out. <!-- architecture:line -->
- `swift-version.md`: raising the Swift floor.
<!-- !blank:end -->

## Commands

Every shell command gets a timeout. macOS has no `timeout`; use
`perl -e 'alarm 1800; exec @ARGV' <command>`.
<!-- blank:begin -->

`just template-update` merges the project template's changes since `.template.json`'s commit;
resolve conflicts, then run the project's checks.

<!-- blank:end -->
<!-- !blank:begin -->

| Command | Does |
|---|---|
| `just build`, `just test` | Build, or test, everything (debug) |
| `bazel test //Tests/XTests` | One test target |
| `just filter <pattern>` | Tests whose name matches |
| `just test-release` | The `XPerformanceTests` targets, optimized |
| `just spm-test` | The tests under SwiftPM <!-- swiftpm:line --> |
| `just modules` | Regenerate the build files |
| `just lint` | SwiftLint and a11y-check; `just test` runs it first <!-- swiftui:line --> |
| `just docs` | The DocC site, into `.build/docs` |
| `just run` | The server on port 8080 <!-- server:line --> |
| `just run` | The server over stdio <!-- mcp:line --> |
| `just run` | The app in the simulator <!-- app:line --> |
| `just firmware` | The firmware image <!-- embedded:line --> |
| `bazel query 'rdeps(//Tests/..., //Sources/X)'` | The test targets a change to X affects |

`just --list` has the rest. Read `docs/agents/commands.md` for a recipe's options, or before changing
how something builds, runs in CI or targets another platform.

- Every test target but the `XPerformanceTests` ones is tagged `debug-only`, which `--config=release`
  filters out. A test that bounds wall-clock time, or runs a large input under `.timeLimit`, goes
  in `Tests/X/Performance/`.
- Don't create Bazel output bases or copies of the repo, and shut down any extra Bazel server you
  start.
<!-- !blank:end -->
- `tools/load-gate` (a Claude Code hook) holds a build or test while the machine is busy; a
  `run_in_background` one waits in its own job. `LOAD_GATE=off` turns it off.
- A subagent runs only the build and tests its change touches, and leaves any run of more than a few
  minutes to the main session: its prompt cache lasts 5 minutes.
<!-- !blank:begin -->
- Run suites through Bazel, not `swift test --filter`. <!-- swiftpm:line -->
- Warnings are errors, DocC's too. Fix the warning, never suppress it.
- Exit tests (`#expect(processExitsWith:)`) go in files of their own.
- `Int` is 32 bits on watchOS's arm64_32 and wasm32. Read `docs/agents/wasm.md` before changing what <!-- wasm:line -->
  runs on WASI, or when a test fails only there. <!-- wasm:line -->

<!-- server:begin -->
## Server

Read `docs/agents/server.md` before changing a route, configuration, the image or the load test.

- `App` is a library, so tests reach it; the executable only calls `configure(_:)` and serves.
- Configuration comes from the environment, never from files in the image. Production refuses to
  start when something it needs is missing.
- A new route gets a request and a `check` in `LoadTests/load.js`.
<!-- database:begin -->
- A schema change is a new migration, after the existing ones. Never edit one that has shipped.
- `just load` writes to the database it reaches: point `BASE_URL` at a deployed server only on
  purpose.
<!-- database:end -->
<!-- fly:begin -->
- Every push to `main` deploys to Fly.io once CI passes. Run `just docker` before pushing a change to <!-- ci:line -->
  the image, its entry point or `fly.toml`. <!-- ci:line -->
- `just deploy` deploys this checkout to Fly.io. Run `just docker` first after a change to the <!-- !ci:line -->
  image, its entry point or `fly.toml`. <!-- !ci:line -->
<!-- database:begin -->
- SQLite lives on one machine's volume: never scale the app past one machine.
<!-- database:end -->
<!-- litestream:begin -->
- Litestream's replica is the only backup: a migration that drops data drops it there too.
<!-- litestream:end -->
<!-- fly:end -->

<!-- server:end -->
<!-- embedded:begin -->
## Firmware

Read `docs/agents/firmware.md` before changing a firmware module, `Firmware/` or the chip.

- **Anything that burns eFuses (secure boot, flash encryption, `idf.py efuse-*`) cannot be undone on
  that board. Never run it without the owner's go-ahead for that board.**
- The logic lives in `FIRMWARE_MODULES` (`scripts/modules.py`), which stay valid Embedded Swift (no
  Foundation, `any` or reflection) and depend only on each other.
- Hardware sits behind protocols taken as generic parameters; tests simulate the device. Only
  `Firmware/main`, kept thin, calls ESP-IDF.
- Logic takes time and readings as inputs, never a clock or a delay of its own.
- `Int` is 32 bits on the chip: guard arithmetic that could overflow.

<!-- embedded:end -->
<!-- mcp:begin -->
## MCP server

Read `docs/agents/mcp.md` before adding or changing a tool, or how the server starts.

- Standard output carries only MCP messages, and any other byte drops the server: never `print`.
  Diagnostics go to standard error.
- A tool's annotations are promises the client acts on. `readOnlyHint` and `destructiveHint: false`
  only when they hold; a test pins each.
- Text a tool didn't write itself is untrusted, and the calling model has a shell. Return typed
  values instead, and test that injected text never reaches the output. Errors never echo the request.
- Secrets come from the Keychain or the environment, never arguments, files in the repo or results.

<!-- mcp:end -->
<!-- app:begin -->
## App

Read `docs/agents/app.md` before changing a screen, its tests, the watch app or how the app installs. <!-- watchos:line -->
Read `docs/agents/app.md` before changing a screen, its tests or how the app installs. <!-- !watchos:line -->

- `Apps/ProjectName` is the composition root and nothing else. Screens are feature modules in
  `IOS_MODULES`, built on services, which hold no UI and are tested on the Mac.
- A view is a function of one `ViewState` enum, set in one place from what the service returned.
- View tests (ViewInspector) and snapshot tests prove screens; the smoke test is the one XCUITest.
  Look at every recorded snapshot before committing it.
- Debug-only tools are DebugDrawer plugins under `#if DEBUG`, never a screen of their own.
- Every control has an `accessibilityLabel`; colors and fonts come from `DesignSystem`.
- Commit no team ID, certificate or profile.

<!-- app:end -->
<!-- views:begin -->
## Views

Read `docs/agents/views.md` before changing a view or its tests.

- A view module's sources sit under `#if canImport(SwiftUI)` and its tests under `#if os(macOS)`:
  Linux builds them empty.
- A view is a function of its input and holds no services.
- Look at every recorded snapshot before committing it.
- Every control has an `accessibilityLabel`, and fonts are text styles.

<!-- views:end -->
## Building blocks

Each session starts with a list of the owner's own libraries (`scripts/building_blocks.py`). Check it
before writing anything general (a data structure, a client, a state store, an analytics or flag
layer): they come before hand-written code and third-party packages. `docs/agents/building-blocks.md`
says how to depend on one.
<!-- !blank:end -->
<!-- blank:begin -->

## Building blocks

Each session starts with a list of the owner's own libraries (`scripts/building_blocks.py`). One that
fits comes before hand-written code or a third-party package.
<!-- blank:end -->

## Workflow
<!-- !blank:begin -->

### Adding a feature

Read `docs/agents/features.md` before adding or changing a feature: what a finished one has, and what
to run for each kind of change. In short, a feature has:

1. The code, with doc comments. A new module gets a row in `scripts/modules.py`, the README's table
   and the umbrella DocC catalog.
2. Tests in `Tests/<Module>Tests`: hand-worked cases, edge cases, every error, a property test against <!-- !performance:line -->
   a naive reference. <!-- !performance:line -->
2. Tests in `Tests/<Module>Tests`: hand-worked cases, edge cases, `checked:` errors, an exit test for <!-- performance:line -->
   every trap, a property test against a naive reference. <!-- performance:line -->
   Planted bugs too (`just mutate <Module>`), run by the main session, never a subagent. <!-- mutation:line -->
   A fuzz target too (`just fuzz Fuzz<Module>`). <!-- fuzz:line -->
   A differential area too, where an independent implementation exists. <!-- differential:line -->
   An explorer page too, where a reader would want to try it. <!-- explore:line -->
3. A README example, tested in `Tests/ProjectNameTests`, if it changes how the package is introduced.
4. A benchmark where speed matters, judged by `just bench-simulated-compare`. <!-- benchmarks:line -->
   Read `docs/agents/benchmarks.md` before re-recording its baseline. <!-- benchmarks:line -->

Before committing library code, run `bazel test` on every target its `rdeps` query names but the live
tests, then `just test-release`.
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

<!-- !blank:begin -->
These are the rules in short. Read `docs/agents/code.md` before designing an API, a service or anything
that reaches past the process, and `docs/agents/tests.md` before writing tests: they hold the
reasons, the exceptions and the spellings to use.

<!-- !blank:end -->
### Code (*default*)

- **Declarative and composable.** Describe what a value is, not the steps that build it: small types
  and functions that compose, over flags, configuration objects and long imperative bodies.
- **Don't reinvent the wheel.** Use the owner's libraries, then the standard library, then <!-- blank:line -->
  well-maintained packages. Write it yourself only when nothing fits, and say which package was <!-- blank:line -->
- **Don't reinvent the wheel.** Use the owner's libraries, then Apple's, then well-maintained <!-- !blank:line -->
  packages. Write it yourself only when nothing fits, and say which package was <!-- !blank:line -->
  rejected and why in the commit message.
- Names come from established libraries or the literature. Never invent names. One name per concept,
  spelled out.
- Delete unused API. Small files, one main type each. No hooks added only for tests.
<!-- !blank:begin -->
- Public types are value types unless callers need identity, shared state or a lifetime. No shared
  mutable state reached through globals, and no hand-rolled atomics.
- No Apple private API. Underscored Swift features are fine where they help.
- No force unwrap or trap without a comment proving it can't fire. A literal URL is `#URL("…")`.

### Seams and composition (*default*)

For code that reaches a network, disk, clock or other service:

- Each layer has one job and depends only on those below it. An adapter translates between two
  modules' models.
- Anything a test must replace is a `@Mockable` protocol, with an internal conformer (`_SearchService`)
  and a `Factory` on `Container` that returns the protocol. Callers inject it, never name the
  conformer.
- The executable is the composition root: modules ship working defaults, and it registers what
  production swaps in.
- Async work is an Afluent pipeline (`DeferredTask`). Time is an injected clock, never an inline
  `Task.sleep`.
- State is one enum with a case per thing that can be true, not optionals and flags.
- Mutable state sits in an actor, or a `Mutex`, with a comment saying why that one.
- A type that logs has one `private static let logger`. User data stays private.
<!-- !blank:end -->

### Tests (*default*)

- Swift Testing, never XCTest. <!-- !blank:line -->
- Each test is self-contained: no assertion or setup helpers, not DRY. Shared fixture data is
  tolerated; shared assertions are not.
- Test names state the rule they pin ("An empty name is refused").
- **Sociable.** Run the real code and its real collaborators; replace only the seams that reach out
  (network, disk, clock) or that the test must steer.
- Arrange, act, assert, with a blank line between. Name the values `expected…` and `actual`.
- Never sleep to let something happen: order concurrent work with gates the test opens, and advance
  a test clock.
- Every failure a seam can produce has a test of what the caller sees.
- Randomized tests are seeded, so a failure reproduces from its seed alone.
<!-- !blank:begin -->
- Test doubles are Mockable's, never hand-written, and exist only in debug builds. Property tests use
  swift-property-based, and seeds SwiftPRNG.
- Never use `withMainSerialExecutor` in a target `swift test` runs: it swaps a process-wide hook. <!-- swiftpm:line -->
- A suite that awaits carries `.timeLimit(.minutes(1))`.
<!-- architecture:begin -->
- `Tests/ArchitectureTests` checks these rules. When one fails, fix the code; read
  `docs/agents/architecture-tests.md` before accepting a violation.
<!-- architecture:end -->
<!-- !blank:end -->

### Docs (*default*)

- Describe the current API. No history ("previously", "renamed"), design debates, comparisons with
  other libraries or benchmark numbers in doc comments or READMEs. Complexity bounds are fine.
- Doc comments: a one-line summary, then parameters, return value, complexity, and what traps or
  throws.
- Other comments say why, where a reader would question a choice: the data structure, deliberate
  duplication, the package rejected and when it would become the right one. Delete one that
  restates the code.
- The README is the front page: what the project is, how to install or run it, one short example and
  links. A section that grows past a screen moves to the DocC catalogs. Its examples are tests. <!-- !blank:line -->
  links. A section that grows past a screen moves to the project's docs. <!-- blank:line -->
- Every session loads this file, so keep it to rules: Layout gives a module one line, and detail
  goes in `docs/agents/` or DocC. `//tools:agents_md_test` fails when the file is over its budget. <!-- !blank:line -->
  goes in the project's docs. <!-- blank:line -->
- Run prose docs (READMEs, doc comments, this file, `docs/agents/`) through the `humanizer` skill <!-- !blank:line -->
- Run prose docs (READMEs, doc comments and this file) through the `humanizer` skill <!-- blank:line -->
  (`/humanizer`) before committing them; not code, comments, commit messages or backlog items.

### Git (*default*)

- Commit message style: `[main] - <summary>`.
- One commit per finished feature or fix, after its suites pass.
- Never file bugs with third-party projects; record them locally.
<!-- !blank:begin -->

## API conventions (*default*)

<!-- !performance:begin -->
- **Everything that can fail throws** a typed, payload-free error from its one spelling
  (`Greeting(name:)` throws `EmptyName`): no second throwing spelling, no nil-returning variant, no
  trap that can fire at run time.
<!-- !performance:end -->
<!-- performance:begin -->
- **Plain spellings trap** on a precondition failure, like an `Array` subscript.
- **`checked:` spellings throw** a typed, payload-free error (`Greeting(checkedName:)` throws
  `EmptyName`). There are no nil-returning variants.
- Read `docs/agents/code.md` (Performance patterns) before writing code a caller's hot loop runs.
<!-- performance:end -->
- Invariant-breaking mutations throw on the plain spelling and change nothing. Queries whose
  failure is the answer return a witness (`findCycle() -> Cycle?`).
- Results are dedicated types, not tuples. Lazy views end in `View`.
<!-- !blank:end -->
