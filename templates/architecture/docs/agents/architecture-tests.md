# Architecture tests

`Tests/ArchitectureTests` checks this project's code against the conventions in `AGENTS.md` that a
program can check. The rules, called bylaws, come from
[StandardByLaws](https://github.com/Tyler-Keith-Thompson/StandardByLaws). Each bylaw is a test case,
and each violation fails it at the line that broke it, with the fix. The bylaws read the source as
text: nothing they check is built or run by this test.

| Codebase | Bylaws | What they cover |
|---|---|---|
| `Sources/**` | `[Bylaw].generic` | Clocks and dependencies injected rather than made in place or shared, implementations hidden behind their protocol, state in one value, labelled flags in public API, modules named for what they hold |
| `Sources/**` | `[Bylaw].dependencyInjection` | Factories that return the protocol, dependencies held with an injection macro <!-- app:line --> |
| `Tests/**` | `[Bylaw].tests` | Swift Testing rather than XCTest, no sleeping in real time |

Two more tests pin that each codebase holds files, because every bylaw passes on an empty one. They
name the Greetings example: name one of your own modules and its tests once those replace it.

StandardByLaws' [documentation](https://tyler-keith-thompson.github.io/StandardByLaws/documentation/)
has a page for each bylaw, with the code it reports and the code it leaves alone.

## When a bylaw fails

Fix the code. If the code is right and the bylaw doesn't fit it, take the narrowest of these, with a
comment saying why:

1. **Accept the violation in a baseline** (below): the bylaw still checks everything else.
2. **Leave the files out**, for code the project doesn't write: `"Sources/Vendor/**"` in the
   `Codebase`'s `excluding:`.
3. **Report it as a warning**, which doesn't fail the run: `advisory`.
4. **Leave the bylaw out**: `without`.

`advisory` and `without` take one bylaw and return the group, so they chain. Both throw
`BylawNotInGroup` when the group doesn't hold the bylaw, so the test's arguments need a `try`:

```swift
@Test("The sources follow the bylaws", arguments: try [Bylaw].generic
    .advisory(.labelledFlags)
    // Why this project shares an instance.
    .without(.noSharedSingletons)
    .rules(for: sources))
```

## Baselines

A baseline lists the violations the project accepts. They show in the results as warnings, and a new
violation still fails.

1. Declare an empty one in a file of its own, `Tests/ArchitectureTests/ArchitectureBaseline.swift`:

   ```swift
   import StandardByLaws

   extension Baseline {
       static let architecture = Baseline("architecture", entries: [])
   }
   ```

<!-- swiftpm:begin -->
2. Add `.baseline(.architecture, mode: .record)` to the suite and run all of it once under SwiftPM:
   `just spm-test --filter ArchitectureTests`. The run rewrites that file with the violations it found,
   and fails, so recording can't be left on by mistake. Bazel can't record: its tests
   run from their runfiles, not the checkout.
3. Change the trait to `.baseline(.architecture)`, then `just test`.
<!-- swiftpm:end -->
<!-- !swiftpm:begin -->
2. Write an entry for each violation by hand, from what the failure reports: the bylaw's
   identifier, the declaration and the file. Nothing records them here, since recording runs under `swift test` and
   Bazel's tests run from their runfiles, not the checkout.
3. Add `.baseline(.architecture)` to the suite, then `just test`.
<!-- !swiftpm:end -->

An entry reads:

```swift
Entry(rule: "no-shared-singletons", declaration: "shared", file: "Sources/App/Client.swift"),
```

It has no line number, so it survives edits elsewhere in the file. Once its violation is fixed, the
entry fails the run until you remove it.

## Adding a group

A bylaw that looks for one library's symbols is in a product of its own, outside `[Bylaw].generic`.
`DependencyInjectionBylaws`, for code that uses DependencyInjection, is one. To add one:

1. Add the product to `ArchitectureTests`'s row in `TEST_TARGETS` (`scripts/modules.py`), such as
   `"standardbylaws/DependencyInjectionBylaws"`, then `just modules`.
2. Import it in `ArchitectureTests.swift` and add its group:
   `([Bylaw].generic + [Bylaw].dependencyInjection).rules(for: sources)`.

This project has that one already. <!-- app:line -->
A bylaw of the project's own goes in by the same `+`:
[Writing a bylaw](https://tyler-keith-thompson.github.io/StandardByLaws/documentation/bylawdefinitions/writingabylaw)
says how to define it.

## Updating StandardByLaws

An update can add a bylaw to a group the tests already run, and code that passed can then fail. After
raising its version in `PACKAGES` or running `just resolve`, run `bazel test //Tests/ArchitectureTests`
and fix or accept what it reports in the same commit.

StandardByLaws' swift-bylaws pins exact versions of swift-concurrency-extras, swift-crypto,
swift-system and swift-subprocess. When `just resolve` finds no version of one of them, the message
names the package: lower this project's minimum for it in `PACKAGES` to admit the pinned version.

## How it runs

The target is in `SOURCE_READING_TESTS` (`scripts/modules.py`), so Bazel puts the Swift files of every
module, executable, test target and the test-support module in its runfiles, and an edit to any of them
reruns it. A new module or test target is checked from its first `just modules`. `Apps/` isn't checked. <!-- app:line -->
reruns it. A new module or test target is checked from its first `just modules`. <!-- !app:line -->
`Codebase(root: .automatic())` finds the root by going up from the test's own file to `Package.swift`. <!-- swiftpm:line -->
`Codebase(root: .automatic())` finds the root by going up from the test's own file to `MODULE.bazel`. <!-- !swiftpm:line -->
The sources' codebase leaves out the Swift files in DocC catalogs (a tutorial's listings), which no
target compiles, and the tests' codebase leaves out `Tests/CompileFailures`, whose fixtures must not
compile.
`NON_WASI_TARGETS` leaves it out of the WebAssembly run: the sources it checks are the same there. <!-- wasm:line -->
`NON_WINDOWS_TARGETS` leaves it out of the Windows job: the sources it checks are the same there. <!-- windows:line -->
