# Windows

SwiftPM builds and tests the package on Windows in CI: `.github/workflows/Windows.yml`, a job CI
runs on every branch but main and Release runs before it releases. It installs swift.org's Windows
toolchain of `SWIFT` (`scripts/modules.py`) and runs `swift test`. Bazel never builds for
Windows: rules_swift's Windows support doesn't cover what the Bazel graph uses (the DocC rules,
the mocks' build settings, the test runners), so the published package's SwiftPM build is the
only check Windows gets.

## From a Mac or Linux

Code under `#if os(Windows)` compiles nowhere else, so run the job before landing it:

```sh
just windows
```

It pushes the committed HEAD to a `windows-check/<commit>` branch, which runs the Windows job
alone, waits for it, prints the failed steps' log if it fails, and deletes the branch. It refuses
uncommitted changes, since only the commit is tested. It needs `gh` signed in. A pass there and
`just test` here together cover both sides of a `#if os(Windows)`.

## Leaving something out

Two tables in `scripts/modules.py` say what Windows doesn't build. `just modules` writes them
into `Package.swift`; neither changes a `BUILD.bazel`.

- `NON_WINDOWS_PACKAGES`: packages, by identity, whose products every platform but Windows links
  (`.when(platforms:)`). The code that uses one goes under `#if canImport(<Module>)`.
- `NON_WINDOWS_TARGETS`: modules, executables and test targets, by name, that the manifest leaves
  out when it's evaluated on Windows, with their products and performance tests. The umbrella
  imports a listed module under `#if !os(Windows)`. Anything that depends on a listed target must
  be listed too, and `just modules` refuses a name Package.swift doesn't declare.

Leave something out only when it can't work on Windows (it wraps an Apple framework, or a package
it uses doesn't build there), and say why in a comment beside the row.
