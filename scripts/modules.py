#!/usr/bin/env python3
"""The module graph, written once.

Package.swift, swift/Package.swift, every Sources/*/BUILD.bazel and Tests/*/BUILD.bazel, the  # swiftpm:line
#| swift/Package.swift (the packages Bazel resolves), every Sources/*/BUILD.bazel and Tests/*/BUILD.bazel, the  # !swiftpm:line
umbrella module, tools/performance_tests.bzl, tools/executables.bzl, tools/examples.bzl,
#| tools/ios.bzl (the iOS modules and simulator tests),  # simulator:line
#| tools/compilation_tests.bzl (the compile-time tests for the iOS simulator),  # compilation:line
tools/live_tests.bzl, tools/macros.bzl and tools/swift_version.bzl are generated from the tables
below, so SwiftPM and Bazel cannot drift. Run `just modules` after editing them.  # swiftpm:line
`//:package_swift_test` fails when Package.swift disagrees with the Bazel graph.  # swiftpm:line
#| below. Run `just modules` after editing them.  # !swiftpm:line

Modules are named after the concept they hold, with a `Module` suffix only where the module
would otherwise share a name with its main type (`GreetingModule` would hold `Greeting`). No
catch-all modules ("Core", "Utilities").
"""

import ast
import collections
import glob
import os
import re
import sys

# The package, umbrella module and test-support module take the project's name. A package whose
# main module takes the project's name (`import ProjectName` is that module, not an umbrella) lists
# it in MODULES like any other, and then has no umbrella.
PROJECT = "ProjectName"
TEST_SUPPORT = f"{PROJECT}TestSupport"

# External packages: (identity, url, minimum version). A dependency written "identity/Product"
# in the tables below refers to a product of one of these. A version written "exact:1.2.3" pins
# that release, for a package whose later releases resolve differently on different toolchains
# (Bazel resolves on each machine with its own swift). One written "minor:0.1.3" takes patch
# releases only, for a 0.x package whose minor releases break its API; check() refuses a bare 0.x
# version, which would take them. One written
# "range:603.0.0..<605.0.0" admits every release from the first version up to, not including, the
# second, for a package whose next major releases still work (swift-syntax for a macro, beside a
# package capped below its newest major). After adding one:
# `just modules`, add `swiftpkg_<identity>` (hyphens as underscores) to use_repo in MODULE.bazel,
# `just resolve`.
PACKAGES = [
    # Tests only: property checks with shrinking, for Swift Testing.
    ("swift-property-based", "https://github.com/x-sheep/swift-property-based", "2.0.1"),
    # Tests only: seeded generators and draws that reproduce on every platform.
    ("swiftprng", "https://github.com/Tyler-Keith-Thompson/SwiftPRNG", "minor:0.0.1"),
    # Mocks generated from protocols (`@Mockable`). Uncomment when a module first needs one; see
    # MOCKING below.
    # ("mockable", "https://github.com/Kolos65/Mockable", "minor:0.6.4"),
    # server:begin
    #| # The HTTP server, and VaporTesting for its tests.
    #| ("vapor", "https://github.com/vapor/vapor", "4.122.3"),
    # database:begin
    #| # The ORM and its SQLite driver.
    #| ("fluent", "https://github.com/vapor/fluent", "4.13.0"),
    #| ("fluent-sqlite-driver", "https://github.com/vapor/fluent-sqlite-driver", "4.9.0"),
    # database:end
    # server:end
    # mcp:begin
    #| # The Model Context Protocol: servers, transports and, for tests, an in-memory client.
    #| ("swift-sdk", "https://github.com/modelcontextprotocol/swift-sdk", "minor:0.12.1"),
    #| # The executable's command line.
    #| ("swift-argument-parser", "https://github.com/apple/swift-argument-parser", "1.8.2"),
    # mcp:end
    # app:begin
    #| # Seams: protocols resolved through `Container`, with `withTestContainer` for tests.
    #| ("dependencyinjection", "https://github.com/Tyler-Keith-Thompson/DependencyInjection", "1.0.16"),
    #| # Async work as composable units (`DeferredTask`) and Combine-style operators.
    #| ("afluent", "https://github.com/Tyler-Keith-Thompson/Afluent", "1.1.26"),
    #| ("mockable", "https://github.com/Kolos65/Mockable", "minor:0.6.4"),
    #| # `debounce` for the search field.
    #| ("swift-async-algorithms", "https://github.com/apple/swift-async-algorithms", "1.1.7"),
    #| # Clocks a test advances by hand (`TestClock`); pinned, as later releases resolve differently.
    #| ("swift-clocks", "https://github.com/pointfreeco/swift-clocks", "exact:1.1.0"),
    #| # The simulator tests only: main-actor work on one serial executor.
    # !architecture:begin
    #| ("swift-concurrency-extras", "https://github.com/pointfreeco/swift-concurrency-extras", "1.4.3"),
    # !architecture:end
    # architecture:begin
    #| # StandardByLaws' swift-bylaws 0.7.0 pins exactly 1.4.1, so a higher minimum resolves to nothing.
    #| ("swift-concurrency-extras", "https://github.com/pointfreeco/swift-concurrency-extras", "1.4.1"),
    # architecture:end
    #| # The debug drawer the app opens in debug builds; release builds get its no-op stand-ins.
    #| # Patch releases only: its 0.x minor releases change the install API.
    #| ("debugdrawer", "https://github.com/Tyler-Keith-Thompson/DebugDrawer", "minor:0.1.3"),
    # app:end
    # compilation:begin
    #| # Tests only: snippets the compiler must accept, or reject with the diagnostics a test pins
    #| # (COMPILATION_TESTING below). Patch releases only: its 0.x minor releases may change the API.
    #| ("swift-compilation-testing", "https://github.com/pointfreeco/swift-compilation-testing", "minor:0.1.0"),
    # compilation:end
    # architecture:begin
    #| # Tests only: the rules Tests/ArchitectureTests checks the sources and tests against
    #| # (docs/agents/architecture-tests.md). Patch releases only, and one may add a rule.
    #| ("standardbylaws", "https://github.com/Tyler-Keith-Thompson/StandardByLaws", "minor:0.0.9"),
    # architecture:end
    # swiftui:begin
    #| # View tests only: view inspection, snapshots, and the issue reporting snapshot failures go
    #| # through (IssueReportingTestSupport routes it to Swift Testing).
    #| ("viewinspector", "https://github.com/nalexn/ViewInspector", "minor:0.10.5"),
    #| ("swift-snapshot-testing", "https://github.com/pointfreeco/swift-snapshot-testing", "1.19.7"),
    #| ("swift-custom-dump", "https://github.com/pointfreeco/swift-custom-dump", "exact:1.7.0"),
    #| ("xctest-dynamic-overlay", "https://github.com/pointfreeco/xctest-dynamic-overlay", "1.9.0"),
    # swiftui:end
]

# The traits a package is built with, by identity from PACKAGES: {"<identity>": ["<Trait>", ...]}.
# Both manifests get `traits: [...]`, which replaces the package's default traits, so an empty list
# turns them all off. A package not listed keeps its defaults, and so does one whose list holds
# "default" (SwiftPM's own `.defaults`), beside the others named. {"swift-example": []}
PACKAGE_TRAITS = {}

# Packages that only Apple platforms build (Objective-C, or wrappers of Apple frameworks), by
# identity. Package.swift declares them only on an Apple host (`#if canImport(Darwin)`), since
# SwiftPM builds every package's plugins and theirs may not build elsewhere, and links their
# products for Apple platforms only, which also covers a Mac cross-compiling for Linux. Bazel links them on macOS only (a
# `select`). So the same targets still build on Linux, where the code using them is left out by
# `#if canImport`. //:package_swift_test leaves their products out of its comparison.
APPLE_ONLY_PACKAGES = []  # !views:line
# views:begin
#| # The view tests' packages, which need SwiftUI: Linux builds the view tests without them (empty, as
#| # their sources sit under `#if os(macOS)`).
#| APPLE_ONLY_PACKAGES = ["viewinspector", "swift-snapshot-testing", "xctest-dynamic-overlay"]
# views:end

# wasi:begin
# Packages that build everywhere but WebAssembly (those on NIOPosix, such as Hummingbird or Vapor), by
# identity. SwiftPM links their products on every other platform (`.when(platforms:)`), so the
# package still builds for wasm32-wasi, where the code using them is left out by `#if canImport`.
# Bazel never builds for WASI, so it links them everywhere, and //:package_swift_test leaves their
# products out of its comparison.
NON_WASI_PACKAGES = []

# wasi:end
# wasm:begin
# Modules, executables and test targets the WebAssembly test run (`just wasi-test`) doesn't build, by
# name: with <PROJECT>_WASI_TESTS set, Package.swift leaves them out with their products and
# performance tests, the umbrella doesn't import them on WASI, and scripts/wasi_test.py runs none of
# their tests. Anything that depends on one must be listed too. Bazel never builds for WASI, so this
# changes no BUILD.bazel.
# !architecture:begin
NON_WASI_TARGETS = []  # !compilation:line
#| NON_WASI_TARGETS = ["GreetingsCompilationTests"]  # compilation:line
# !architecture:end
# architecture:begin
#| NON_WASI_TARGETS = ["ArchitectureTests"]  # !compilation:line
#| NON_WASI_TARGETS = ["GreetingsCompilationTests", "ArchitectureTests"]  # compilation:line
# architecture:end

# wasm:end
# windows:begin
# What the Windows job (.github/workflows/Windows.yml) leaves out. SwiftPM builds and tests the
# package there; Bazel never builds for Windows, so neither table changes a BUILD.bazel.
#
# Packages that build everywhere but Windows, by identity. SwiftPM links their products on every
# other platform (`.when(platforms:)`), so the package still builds on Windows, where the code using
# them is left out by `#if canImport`. //:package_swift_test leaves their products out of its
# comparison.
NON_WINDOWS_PACKAGES = []

# Modules, executables and test targets Windows doesn't build, by name: on Windows, Package.swift
# leaves them out with their products and performance tests, and the umbrella doesn't import them.
# Anything that depends on one must be listed too.
# !architecture:begin
NON_WINDOWS_TARGETS = []  # !compilation:line
#| NON_WINDOWS_TARGETS = ["GreetingsCompilationTests"]  # compilation:line
# !architecture:end
# architecture:begin
#| NON_WINDOWS_TARGETS = ["ArchitectureTests"]  # !compilation:line
#| NON_WINDOWS_TARGETS = ["GreetingsCompilationTests", "ArchitectureTests"]  # compilation:line
# architecture:end

# windows:end
# android:begin
# Modules and executables the Android app's build (Android/Swift, through scripts/android.py) can't
# compile, by name. An Android build reaches a module only through a product Android/Swift depends
# on, so these matter for the umbrella: on Android it neither depends on them
# (`.when(platforms:)`) nor imports them. Their products stay in the manifest, which can't tell an
# Android build from the host's; Android/Swift must not depend on one. Anything that depends on one
# must be listed too. Test targets never build for Android. Bazel never builds for Android, so this
# changes no BUILD.bazel.
NON_ANDROID_TARGETS = []

# android:end

# Test targets with nothing to run off Apple platforms (all their tests under `#if os(macOS)`), by
# name. Bazel runs them on macOS alone: elsewhere they are incompatible, so `bazel test //...` skips
# them, where a test binary that ran no tests would fail. SwiftPM still builds them, empty, on Linux.
APPLE_ONLY_TESTS = []  # !views:line
#| APPLE_ONLY_TESTS = ["GreetingsUITests"]  # views:line

# Test targets that also run in the iOS simulator, by name: tests of a module every platform builds
# that holds code for UIKit alone (`#if canImport(UIKit)`). Each stays in Package.swift and keeps
# its swift_test on the Mac (and Linux), and gains `<name>Simulator`, an ios_unit_test of the same
# test library hosted by tools/test_host, which Bazel runs on macOS alone. A target that depends on
# an iOS module or a Bazel label runs in the simulator alone already and isn't listed. Needs the
# test host and .bazelrc's simulator settings, which the app type, --ios and --simulator ship. A
# target in PERFORMANCE_TESTS too takes only its debug tests into the simulator; its Performance/
# tests stay on the Mac and Linux.
SIMULATOR_TESTS = []

# Test targets that also run in the watchOS, tvOS or visionOS simulator, by name: tests of a library
# module that holds code for that platform alone (`#if os(watchOS)`, `os(tvOS)`, `os(visionOS)`),
# or of views. Each stays in Package.swift and keeps its other runners, and gains
# `<name><Stem>Simulator`, a unit test of the same tests (hostless, unless HOSTED_SIMULATOR_TESTS
# lists it) that tools/<platform>'s runner runs in the simulator, and
# `<name><Stem>Device`, which builds and links that bundle for the platform's devices (watchOS's
# arm64_32 has a 32-bit `Int`). The stems are Watch, TV and Vision (apple_simulator_platforms). Bazel
# runs both on macOS alone. Its exit tests sit under `#if !os(iOS) && !os(watchOS) && !os(tvOS) &&
# !os(visionOS)`, as none of those has them. Needs tools/<platform> and tools/apple_simulator, which
# --watchos, --tvos and --visionos ship. A target in PERFORMANCE_TESTS too takes only its debug
# tests into the simulator.
WATCH_SIMULATOR_TESTS = []  # !watchos:line
# watchos:begin
#| WATCH_SIMULATOR_TESTS = ["GreetingsTests"]  # !app:line
#| WATCH_SIMULATOR_TESTS = ["GreetingServiceTests"]  # app:line
# watchos:end
TVOS_SIMULATOR_TESTS = []  # !tvos:line
#| TVOS_SIMULATOR_TESTS = ["GreetingsTests"]  # tvos:line
VISIONOS_SIMULATOR_TESTS = []  # !visionos:line
#| VISIONOS_SIMULATOR_TESTS = ["GreetingsTests"]  # visionos:line
# Of the test targets in WATCH_SIMULATOR_TESTS, TVOS_SIMULATOR_TESTS and VISIONOS_SIMULATOR_TESTS,
# those whose tests run inside a host app (tools/<platform>:test_host) rather than hostless: tests of
# code that needs a running application or a scene (UIApplication.shared, connectedScenes, a window),
# or, on watchOS, views ViewInspector hosts (`ViewHosting.host`), which it shows through the host
# app's root view. A hosted run goes through xcodebuild and is slower, so list only what needs it.
# The device build of a hosted target links a hostless copy of the bundle
# (`<name><Stem>DeviceBundle`), as a hosted bundle can't be built for a device without a
# provisioning profile.
HOSTED_SIMULATOR_TESTS = []

# Deployment targets above WATCHOS_MINIMUM, TVOS_MINIMUM or VISIONOS_MINIMUM for one test target's
# watchOS, tvOS or visionOS tests, by test target name and platform ("watchos", "tvos", "visionos"):
# for tests of a package that builds only at a later version. Its unit test and device build take the
# version, and so do the first-party modules they build; a package keeps the minimum it declares,
# and rules_swift_package_manager refuses a target below it that imports it.
# views:begin
# visionos:begin
# ViewInspector 0.10.5 doesn't compile for visionOS below 26: its
# Sources/ViewInspector/SwiftUI/GlassEffectContainer.swift:130 uses `GlassEffect`, visionOS 26 API,
# without an availability check. MODULE.bazel raises its declared visionOS minimum to 26, so the
# visionOS view tests build at 26 too. Drop both once a release builds for visionOS 2.
# visionos:end
# views:end
SIMULATOR_TEST_MINIMUMS = {}

# Environment variables a test target's tests read, by test target name: Bazel runs a test with
# almost none of the caller's environment, so each name listed is handed through to that target's
# runners alone (`env_inherit` on its swift_test, its Performance/ one and its simulator
# ios_unit_test), and only those targets' cached results depend on the variable's value. For an
# integration test that runs only when a variable is set, such as one naming a database the
# developer starts. `--test_env` in .bazelrc would hand it to every test instead. SwiftPM passes the
# whole environment already, so Package.swift is unchanged.
# {"GreetingsTests": ["TEST_DATABASE_URL"]}
TEST_ENVIRONMENT = {}

# Test targets that reach a real service over the network, by name: opt-in checks against a live API
# that read a credential from TEST_ENVIRONMENT and skip themselves without it. Bazel alone builds
# them. Package.swift leaves them out, since `swift test` runs every target it declares and a shell
# that exports the credential would then reach the network. Their swift_test carries LIVE_TEST_TAGS,
# so `bazel test //...` and `just test` never run them: name the target (`just live-test`). Their
# library still builds under `bazel build //...`, so a change that breaks their code fails there.
# Each needs a test that runs without the credential, as rules_swift's runner fails a target whose
# tests were all skipped.
# ["GreetingsLiveTests"]
LIVE_TESTS = []

# A live test's swift_test tags: `manual` leaves it out of `//...`; `requires-network` lets the
# sandbox reach the network; `external` keeps its result out of every cache, since it depends on a
# service and not on its inputs; `no-remote` keeps the action, whose environment holds the
# credential, off the remote cache and executor; `no-cache` keeps it out of the local --disk_cache
# too, which other checkouts share.
LIVE_TEST_TAGS = ["manual", "requires-network", "external", "no-remote", "no-cache"]

# Swift language features a target compiles with, by name from MODULES or TEST_TARGETS (a test
# target's speed-reliant target, PERFORMANCE_TESTS, takes its features too). EXPERIMENTAL_FEATURES
# are the compiler's `-enable-experimental-feature` names, UPCOMING_FEATURES its
# `-enable-upcoming-feature` ones (a future language mode's, early). Package.swift gets
# `swiftSettings: [.enableExperimentalFeature(name)]` or `.enableUpcomingFeature(name)`, which,
# unlike `unsafeFlags`, a package that depends on this one still accepts; Bazel gets the same flags
# as the swift_library's `copts`, and //:package_swift_test compares the two. Only the target named
# compiles with the feature: a module that uses it in its implementation alone needs nothing in
# its dependents. A release compiler refuses an experimental feature not marked as available in
# production, so build with Xcode's toolchain, not only a development snapshot, after adding one.
# {"Greetings": ["Extern"]}, {"GreetingsTests": ["ExistentialAny"]}
EXPERIMENTAL_FEATURES = {}
UPCOMING_FEATURES = {}

# The product whose macro generates mocks. A module that depends on it is compiled with the
# MOCKING condition in debug builds only (SwiftPM's debug configuration, Bazel's
# --compilation_mode=dbg), so `@Mockable` emits Mock<Protocol> types for tests and release
# builds carry none.
MOCKING = "mockable/Mockable"
# compilation:begin

# The product whose `assertCompilation` type-checks a snippet of Swift with the host's swiftc and
# pins what the compiler reports (pointfreeco/swift-compilation-testing;
# docs/agents/compilation-tests.md). A test target that depends on it gets `<Target>Modules`
# (tools/compilation_testing.bzl) in its swift_test's `data`, which lays out the swiftmodules and
# compiler plugins its snippets import beside the test binary, where the package looks for them, and
# the swift_test runs outside Bazel's sandbox, inside which the compiler's own sandbox for plugins
# can't start. It can't be a simulator test (a simulator can't start the host's swiftc) and, with
# `--wasm`, must be in NON_WASI_TARGETS (WASI can't start a process).
COMPILATION_TESTING = "swift-compilation-testing/CompilationTesting"

# Compile-time test targets whose snippets compile for the arm64 iOS simulator at IOS_MINIMUM rather
# than for the host, by name: their `<Target>Modules` builds what the snippets import for the
# simulator, so a snippet can import UIKit, code under `#if canImport(UIKit)` and the iOS modules
# (IOS_MODULES), and their swift_test sets IOS_SIMULATOR_TARGET for the snippets' `-target` flag.
# SwiftPM can't build modules for the simulator, so such a target is Bazel's alone, on macOS alone:
# Package.swift leaves it out, its test library depends on CompilationTesting alone, and nothing
# records its snapshots, which are written by hand (docs/agents/compilation-tests.md).
IOS_COMPILATION_TESTS = []  # !compilation:line
#| IOS_COMPILATION_TESTS = ["GreetingsIOSCompilationTests"]  # compilation:line
# compilation:end

# (name, group, description, dependencies)
MODULES = [
    # Example
    ("Greetings", "Example", "Greeting: a greeting composed from a name and modifiers. Replace with the first real module.", []),
    # server:begin
    # !database:begin
    #| ("App", "Server", "The HTTP application: its routes and configuration.", ["Greetings", "vapor/Vapor"]),
    # !database:end
    # database:begin
    #| ("App", "Server", "The HTTP application: its routes, database and configuration.", ["Greetings", "vapor/Vapor", "fluent/Fluent", "fluent-sqlite-driver/FluentSQLiteDriver"]),
    # database:end
    # server:end
    # mcp:begin
    #| ("Tools", "MCP", "The MCP server: its tools, each with typed arguments and a typed result.", ["Greetings", "swift-sdk/MCP"]),
    # mcp:end
    # views:begin
    #| ("GreetingsUI", "Example", "GreetingCard: a SwiftUI view of a greeting, on macOS and iOS. Replace with the first real view module.", ["Greetings"]),
    # views:end
    # app:begin
    #| ("GreetingService", "App", "The service the greeting screen asks: a mocked seam in its tests.", ["Greetings", "afluent/Afluent", "dependencyinjection/DependencyInjection", "mockable/Mockable"]),
    #| ("DesignSystem", "App", "Colors and fonts every screen draws with, for light and dark mode and Dynamic Type.", []),
    #| ("GreetingFeature", "App", "The greeting screen: a name field, debounced, and the greeting it asks the service for.", ["GreetingService", "DesignSystem", "afluent/Afluent", "dependencyinjection/DependencyInjection", "swift-async-algorithms/AsyncAlgorithms", "swift-clocks/Clocks"]),
    # app:end
]

# Modules only iOS builds: SwiftUI views and what they draw with. Bazel builds them for the
# simulator; Package.swift, the umbrella and the docs leave them out, and a module that depends on
# one must be one too. A test target that depends on one, or on a Bazel label (`//tools/...`), runs
# in the simulator as an ios_unit_test, and Package.swift leaves it out as well.
IOS_MODULES = []  # !app:line
#| IOS_MODULES = ["DesignSystem", "GreetingFeature"]  # app:line
# app:begin
# watchos:begin
#| # IOS_MODULES the Apple Watch app (Apps/ProjectNameWatch) builds on too: SwiftUI it can draw with on
#| # watchOS, such as the design tokens. Bazel builds them for iOS and watchOS and skips them on the
#| # Mac; like every iOS module, Package.swift, the umbrella and the docs leave them out. An iOS
#| # module one depends on must be in it too, and a watch target can depend on no other iOS module.
#| WATCH_MODULES = ["DesignSystem"]
# watchos:end
# app:end
# Modules only Apple platforms build, by name from MODULES: ones whose sources import an Apple
# framework unconditionally (CryptoKit, Network, os). List a module for what it imports itself; its
# dependents follow it. Bazel skips it and them off Apple platforms, so `bazel build //...` passes on
# Linux, and Package.swift leaves them out there. The umbrella still builds on Linux, without them.
# MACOS_MODULES are those that build on the Mac alone (CoreServices, AppKit): no other platform's
# simulator tests, iOS module or docs can build one. A module that is to build on Linux puts the
# code that needs the framework under `#if canImport(...)` instead, and is in neither table.
# ["Pairing"]
APPLE_ONLY_MODULES = []
MACOS_MODULES = []
IOS_MINIMUM = "18.0"
# The watchOS, tvOS and visionOS simulator tests' deployment targets (WATCH_SIMULATOR_TESTS,
# TVOS_SIMULATOR_TESTS, VISIONOS_SIMULATOR_TESTS): PLATFORMS' .watchOS, .tvOS and .visionOS.
WATCHOS_MINIMUM = "11.0"
TVOS_MINIMUM = "18.0"
VISIONOS_MINIMUM = "2.0"
# apple_docs:begin
#| # The Apple platforms the docs cover besides the Mac's, as (platform, name, deployment target). On
#| # a Mac, each documented module's archive also takes its symbol graph built for each one's devices
#| # (`<Module><Name>SymbolGraph`, tools/docc.bzl), so API under `#if canImport(UIKit)` or
#| # `#if os(watchOS)` gets a page. Linux documents the host's API alone. Remove a platform whose
#| # builds no module can take; a module on an Apple-only package gets none (docs_platforms).
#| # visionOS's deployment target reaches its build through --minimum_os_version, as rules_apple sets
#| # it, since Bazel has no --visionos_minimum_os.
#| DOCS_PLATFORMS = [
#|     ("ios", "IOS", IOS_MINIMUM),  # simulator:line
#|     ("watchos", "WatchOS", WATCHOS_MINIMUM),  # watchos:line
#|     ("tvos", "TVOS", TVOS_MINIMUM),  # tvos:line
#|     ("visionos", "VisionOS", VISIONOS_MINIMUM),  # visionos:line
#| ]
# apple_docs:end

# Example modules, by name from MODULES: code that shows the library in use (a demo app's views, a
# sample server's routes) rather than part of it. They build and test like any module, but
# Package.swift offers no library product for them, and the umbrella and the docs leave them out,
# so neither they nor their dependencies ship in `import ProjectName`. Only executables, test
# targets and other example modules may depend on one. A compiler plugin (MACROS) an example module
# uses is listed here too: plugins ship nothing anyway, and the listing lets only examples use it.
EXAMPLE_MODULES = []

# Modules offered as products of their own but left out of the umbrella, by name from MODULES:
# ones an adopter imports on purpose rather than with `import ProjectName`, such as a test-support
# back end (an in-memory store for their tests). Each keeps its library product, its DocC archive
# and its place in the docs; only the generated umbrella doesn't import it.
NON_UMBRELLA_MODULES = []

# Library modules that import Swift Testing, by name from MODULES: test helpers adopters add to
# their test targets (a custom Trait, an assertion that records an Issue). Bazel finds Testing only
# on the developer search paths, which rules_swift gives testonly targets alone, so these get them
# too (`always_include_developer_search_paths`), as does their symbol graph extraction for the docs.
# Not `testonly`: their docs and anything shipped that depends on them would have to be as well.
# A module that depends on one is one too, and the umbrella leaves them out (NON_UMBRELLA_MODULES),
# so `import ProjectName` never needs Testing. The exception is a package adopters import from test
# targets alone (assertions, architecture rules): list the project's own name here too, and its
# generated umbrella, which then needs Testing itself, imports the others.
TESTING_MODULES = []

# Resources, by target name: a module from MODULES, a test target from TEST_TARGETS, or the
# <X>PerformanceTests target of one in PERFORMANCE_TESTS. Each is a list of (rule, path), the path
# relative to Sources/<name>, Tests/<name> or Tests/<X>/Performance (a file or a directory), and
# the rule SwiftPM's: "process" flattens the files into the bundle's root (keeping a
# localization's `.lproj`), and processes them on Apple platforms as Xcode does; "copy" keeps the
# entry whole, by its last path component. Package.swift gets `resources: [.process(path),
# .copy(path)]`, and Bazel the same `<PROJECT>_<name>.bundle` and a `Bundle.module` that finds it
# (tools/resources.bzl): in an app's or a test bundle's resources on Apple platforms, in the
# runfiles of `bazel test` and `bazel run` on macOS and Linux. So a module reads its resources
# through `Bundle.module` under either build system, and a test target its fixtures the same way
# (in its swift_test, its simulator ios_unit_test and its SwiftPM test target alike).
# Apple's privacy manifest is ("copy", "PrivacyInfo.xcprivacy"), at the bundle's root where Apple
# reads it: a module holding one must list it. Firmware modules have none: Embedded Swift has no
# Foundation and no bundles.
# {"Greetings": [("process", "Data/greetings.json"), ("copy", "PrivacyInfo.xcprivacy")],
#  "GreetingsTests": [("copy", "Fixtures")], "GreetingsPerformanceTests": [("copy", "Fixtures")]}
RESOURCES = {}

# Swift sources a generator writes at build time: {module, test target or TEST_SUPPORT: [(name,
# generator label, input labels, output names)]}. Bazel compiles the generator's output, so it never
# goes stale there; SwiftPM can't run the generator, so it compiles a checked-in copy, at
# <target directory>/Generated/<name>.swift, or with output names Generated/<name>/<output>.swift
# for each. `just sources` refreshes the copies, and <name>_test fails while one differs from what
# the generator writes (tools/generated_sources.bzl). The generator gets the inputs' paths as
# arguments; with no output names it writes the one source to standard output, with them it gets
# the outputs' paths first, before a `--`.
# Simulated benchmarks stage the generator's output at the copy's path  # benchmarks:line
# (tools/benchmarks.bzl).  # benchmarks:line
# {"Greetings": [("Phrases", "//tools/phrases", ["//Sources/Greetings:phrases.txt"], [])]}
GENERATED_SOURCES = {}

# Names of GENERATED_SOURCES whose generator runs on a Mac alone (a macOS-only binary). Bazel
# compiles the generator's output for Apple platforms and the checked-in copies elsewhere, and the
# generator and <name>_test are incompatible off Apple OSes, so Linux skips them.
# ["Phrases"]
APPLE_ONLY_GENERATED_SOURCES = []

# Compiler plugins holding macros: (name, group, description, dependencies), whose dependencies
# are packages' products (swift-syntax's) and modules from MODULES: a library holding expansions
# that plugins share, here and in adopters' own `.macro` targets, which keeps its product. Such a
# module runs inside the compiler, so it may not be an iOS module or one in TESTING_MODULES, nor
# reach a plugin through its own dependencies; SwiftPM builds it for the host as well, and Bazel in
# the exec configuration. A plugin is never another plugin's dependency. A plugin of an example
# module, or one depending on an example module, is an example too: list it in EXAMPLE_MODULES.
# A module lists one among its dependencies to offer its
# macros: SwiftPM takes it as a dependency of a `.macro` target, Bazel as a `plugins` entry of a
# swift_compiler_plugin, which rules_swift loads for that module and the modules that depend on it
# directly. A plugin is no library: it has no product, no docs and no place in the umbrella, so the
# module that declares the macros is what adopters import. A test target lists one to test its
# expansions: SwiftPM links the plugin's module into the tests, and Bazel links `<name>Library`,
# the same sources compiled as a library in the test's package, since rules_swift builds a
# test's plugin dependency for the host and loads it as a plugin, not as a module. (In the
# plugin's own package that library's swiftmodule would collide with the plugin's.)
MACROS = []

# SwiftPM command plugins: (name, verb, description, reason), run with `swift package <verb>`.
# Each is a `.plugin` target with a product of the same name, its sources in Plugins/<name>
# (SwiftPM's default). `reason` is why the plugin writes to the package directory, which SwiftPM
# shows when asking for it (`--allow-writing-to-package-directory` grants it up front); None asks
# for no permissions. Bazel builds none of them: PackagePlugin is SwiftPM's alone, so Plugins/ holds
# no BUILD.bazel, and the docs and //:package_swift_test leave them out. Keep a plugin thin, and
# prove it by running it.
PLUGINS = []

# Executables: (name, description, dependencies). Each is an `.executableTarget` and product in
# Package.swift and a swift_binary in Bazel (`bazel run //Sources/<name>`). Keep them thin: the
# code lives in MODULES, where tests can reach it. They are left out of the umbrella and the docs.
EXECUTABLES = [
    # server:begin
    #| (f"{PROJECT}Server", "The server executable: `serve` starts it.", ["App"]),
    # server:end
    # mcp:begin
    #| (f"{PROJECT}MCP", "The MCP server over stdio, as Claude Code launches it.", ["Tools", "swift-sdk/MCP", "swift-argument-parser/ArgumentParser"]),
    # mcp:end
]

# Test targets. SwiftPM rejects a target with no sources, so list a target only once its directory
# holds tests. (name, dependencies)
TEST_TARGETS = [
    ("GreetingsTests", ["Greetings", TEST_SUPPORT, "swift-property-based/PropertyBased", "swiftprng/Generators", "swiftprng/Sampling"]),
    (f"{PROJECT}Tests", [PROJECT]),  # library:line
    # server:begin
    #| ("AppTests", ["App", "vapor/VaporTesting"]),
    # server:end
    # mcp:begin
    #| ("ToolsTests", ["Tools", "swift-sdk/MCP"]),
    # mcp:end
    # compilation:begin
    #| ("GreetingsCompilationTests", ["Greetings", "swift-compilation-testing/CompilationTesting"]),
    #| ("GreetingsIOSCompilationTests", ["Greetings", "swift-compilation-testing/CompilationTesting"]),
    # compilation:end
    # architecture:begin
    #| ("ArchitectureTests", ["standardbylaws/StandardByLaws"]),  # !app:line
    #| ("ArchitectureTests", ["standardbylaws/StandardByLaws", "standardbylaws/DependencyInjectionBylaws"]),  # app:line
    # architecture:end
    # views:begin
    #| ("GreetingsUITests", ["GreetingsUI", "Greetings", "viewinspector/ViewInspector", "swift-snapshot-testing/SnapshotTesting", "xctest-dynamic-overlay/IssueReportingTestSupport"]),
    # views:end
    # app:begin
    #| ("GreetingServiceTests", ["GreetingService", "Greetings", "afluent/Afluent", "dependencyinjection/DependencyInjection"]),
    #| ("GreetingFeatureTests", ["GreetingFeature", "GreetingService", "Greetings", "afluent/Afluent", "dependencyinjection/DependencyInjection", "mockable/Mockable", "swift-clocks/Clocks", "swift-concurrency-extras/ConcurrencyExtras", "viewinspector/ViewInspector", "swift-snapshot-testing/SnapshotTesting", "xctest-dynamic-overlay/IssueReportingTestSupport", "//tools/snapshots:BazelSnapshotTesting"]),
    # app:end
]

# Executables a test target runs as child processes, by test target name, each by name from
# EXECUTABLES: {"<Target>": ["<Executable>"]}. Bazel puts each in the target's swift_test's runfiles
# (`data`) and sets an environment variable named after it to its path there, relative to the
# directory the test runs in (`env`). SwiftPM builds every executable with the tests
# (`swift build --build-tests`), into the directory beside the test bundle, so a test that doesn't
# find the variable looks there. Not for a simulator or speed-reliant target, which can't start a
# process of the host.
TEST_EXECUTABLES = {}

# Test targets that read this repository's own Swift sources (an architecture or lint-style test) or
# DocC pages (one that compares a page with what it documents), by name. Bazel runs a test from its
# runfiles, not the checkout, so the target's swift_test gets there (`data`) the Swift files of every
# module, compiler plugin, executable and test target (its own and Performance/ ones too) and of the
# test-support module, and the Markdown pages of each module's and executable's `.docc` catalog, at
# their paths from the root, and the test runs in that root. An edit to any of them reruns it.
# Tests/CompileFailures is no test target, so its fixtures, which break on purpose, stay out.
# Package.swift, which marks the root, comes with them.  # swiftpm:line
#| # MODULE.bazel, which marks the root, comes with them.  # !swiftpm:line
# SwiftPM runs tests against the checkout itself.  # swiftpm:line
# Xcode does too: the target's bundle links tools/run_from_workspace.c, which moves it to the root.
# Not for a target the simulator alone runs, and a target's Performance/ tests don't get them.
SOURCE_READING_TESTS = []  # !architecture:line
#| SOURCE_READING_TESTS = ["ArchitectureTests"]  # architecture:line

# wasm:begin
# Executables just wasi-test runs under wasmtime after the test targets, by name from EXECUTABLES:
# {"<Executable>": {"stdout": "<what it prints>", "exit": <its exit status>}}. WASI's test runners
# can't start a process, so TEST_EXECUTABLES can't reach an executable there; this runs it from the
# host, and fails when standard output or the exit status differs or it runs past 60 s.
WASI_EXECUTABLES = {}
# wasm:end

# The modules the test-support target depends on (fixtures are usually written against the
# vocabulary module). Empty is fine.
TEST_SUPPORT_DEPENDENCIES = []

# Bazel test sizes above the default "small" (60 s timeout), for suites whose solo run takes more
# than about 15 s on a laptop or 30 s on a four-core CI runner, and so can pass 60 s when other
# tests load the machine. "medium" is 300 s.
TEST_SIZES = {name: "medium" for name in [
]}

# Test targets whose speed-reliant tests live in Performance/ under the target's directory: tests
# that pass only if the code is fast enough, because they bound their own wall-clock time
# (ContinuousClock) or run a large or adversarial input under a `.timeLimit` meant to catch a
# complexity regression. Each is built as a target of its own, performance_target(name), with the
# same dependencies, in the same Bazel package. `--config=release` builds and runs only those:
# every other test target and test library is tagged RELEASE_EXCLUDED_TAG, which .bazelrc filters
# out under release. Debug runs both. A `.timeLimit` that only guards a small input against a hang
# does not make a test speed-reliant.
PERFORMANCE_TESTS = [
]

# Performance tests run up to their one-minute limits each, so their targets get "medium" (300 s).
PERFORMANCE_TEST_SIZE = "medium"

# The tag .bazelrc's release config filters out of builds and tests (see PERFORMANCE_TESTS).
RELEASE_EXCLUDED_TAG = "debug-only"

# The tag every simulator test carries: one unit of the `simulator` resource, of which .bazelrc
# declares one (--local_resources=simulator=1), so simulator tests run one at a time while compiles
# and Mac tests run beside them. Each boots a simulator of its own, and run all at once they swamp
# the machine. Rejected: `exclusive`, which also runs each alone but after every other action, so
# the run turns serial.
SIMULATOR_TEST_TAG = "resources:simulator:1"

# The `env` entry every simulator test carries: its suites run one at a time. Swift Testing runs a
# target's suites in parallel, and `.serialized` orders only the tests inside one suite, so two
# suites' hosted views, or their swaps of the process-wide main serial executor
# (withMainSerialExecutor), would overlap and fail a test now and then. The variable is Swift
# Testing's own and experimental: move to its replacement when it gets one. Rejected: one parent
# `.serialized` suite per target, which every new suite would have to remember to join.
SERIAL_SUITES_ENV = '"SWT_EXPERIMENTAL_MAXIMUM_PARALLELIZATION_WIDTH": "1"'

# embedded:begin
# The modules the firmware imports (Firmware/main). Each is also compiled as Embedded Swift for the
# chip (tools/embedded.bzl), so `bazel build //...` fails when one uses something Embedded Swift
# lacks, and //Firmware:Modules gathers them for the firmware's ESP-IDF build. A firmware module
# depends only on other firmware modules: external packages are built for the host alone.
#| FIRMWARE_MODULES = ["Greetings"]

# embedded:end
# differential:begin
# The library modules the differential harness (Differential/, scripts/differential.py) links.
# Both its Package.swift and its BUILD.bazel are written from this list.
DIFFERENTIAL_DEPENDENCIES = ["Greetings"]

# differential:end
# benchmarks:begin
# The Benchmarks/ package's targets: (name, library modules it imports). Both its Package.swift and
# its BUILD.bazel are written from this list. Each target is an ordo-one/benchmark executable in
# Benchmarks/Benchmarks/<name>; its Bazel target (tools/benchmarks.bzl) caches its simulated counts,
# so `just bench-simulated` measures again only the targets whose modules or sources changed.
BENCHMARKS = [
    ("GreetingsBenchmarks", ["Greetings"]),
]
BENCHMARK_PACKAGE = ("https://github.com/ordo-one/benchmark", "1.27.0")

# benchmarks:end
# Keep in step with .bazelrc's --macos_minimum_os.
PLATFORMS = '[.macOS(.v15), .iOS(.v18), .tvOS(.v18), .watchOS(.v11), .visionOS(.v2)]'  # library:line
#| PLATFORMS = '[.macOS(.v15)]'  # server:line
#| PLATFORMS = '[.macOS(.v15)]'  # embedded:line
#| PLATFORMS = '[.macOS(.v15)]'  # mcp:line
# app:begin
#| PLATFORMS = '[.macOS(.v15), .iOS(.v18)]'  # !watchos:line
#| PLATFORMS = '[.macOS(.v15), .iOS(.v18), .watchOS(.v11)]'  # watchos:line
# app:end
MACOS_MINIMUM = "15.0"

# The Swift the project builds with. SWIFT is the floor: every manifest's swift-tools-version, CI's
# swift:<SWIFT> and swift-bazel:<SWIFT>-<bazel> images, the Docker image's base and the minimum the
# docs state. SWIFT_TOOLCHAIN is the swift.org release swiftly installs where Xcode's toolchain falls
# short.
# The fuzz targets build with it.  # fuzz:line
# just wasi-test builds with it and its WebAssembly SDK.  # wasm:line
# The explorer builds with it and its WebAssembly SDK.  # explore:line
# The firmware builds with its Embedded Swift, and the embedded type's images pin it.  # embedded:line
# To raise the floor, change both and run `just modules`: it writes them into the generated
# manifests and replaces the previous ones in SWIFT_SITES. CI needs a swift-bazel image of the new
# version (the project template's ci-image/build.sh publishes them).
SWIFT = "6.4"
SWIFT_TOOLCHAIN = "6.4.3"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The files that name SWIFT or SWIFT_TOOLCHAIN besides the ones generated here, as globs from the
# root; each is also looked for under templates/<piece>/, where the project template keeps the
# optional pieces' files. A missing one is skipped.
SWIFT_SITES = [
    "Fuzz/Package.swift", "Explore/Package.swift", "Examples/Package.swift",
    ".github/workflows/*.yml", "Dockerfile", "justfile",
    "scripts/wasi_test.py", "scripts/fuzz.py", "Explore/build.sh", "tools/embedded-swift", "tools/swift_rules.bzl",  # wasm:line
    #| "scripts/fuzz.py", "Explore/build.sh", "tools/embedded-swift", "tools/swift_rules.bzl",  # !wasm:line
    "scripts/android.py",  # android:line
    "README.md", "AGENTS.md", "docs/agents/*.md", ".github/README.md", ".github/docs/*.md", "Fuzz/README.md", "Explore/README.md", "Examples/README.md",
]


def swift_version_bzl():
    return (
        '"""GENERATED by scripts/modules.py (SWIFT, SWIFT_TOOLCHAIN) — edit them there, then run `just modules`."""\n\n'
        "# The Swift versions the files in SWIFT_SITES name: the next `just modules` replaces these there\n"
        "# when scripts/modules.py declares others.\n"
        f'SWIFT = "{SWIFT}"\n'
        f'SWIFT_TOOLCHAIN = "{SWIFT_TOOLCHAIN}"\n'
    )


def recorded_swift(root):
    """The (SWIFT, SWIFT_TOOLCHAIN) that tools/swift_version.bzl under `root` records, or None."""
    path = os.path.join(root, "tools", "swift_version.bzl")
    if not os.path.isfile(path):
        return None
    with open(path) as file:
        values = dict(re.findall(r'^(SWIFT|SWIFT_TOOLCHAIN) = "([^"]*)"$', file.read(), re.MULTILINE))
    return values.get("SWIFT"), values.get("SWIFT_TOOLCHAIN")


def swift_sites(root):
    paths = set()
    for site in SWIFT_SITES:
        paths.update(glob.glob(os.path.join(root, site)))
        paths.update(glob.glob(os.path.join(root, "templates", "*", site)))
    return sorted(paths)


def replace_swift(root, old, new):
    """Replaces the versions `old` with `new`, both (SWIFT, SWIFT_TOOLCHAIN), in every file of
    SWIFT_SITES under `root`, in one pass, so a replacement is never matched again. A version matches
    only whole, never inside a longer one (1.2 isn't replaced in 1.2.3 or 11.2).

    Returns the paths it changed."""
    replacements = {o: n for o, n in zip(old, new) if o and n and o != n}
    if not replacements:
        return []
    versions = "|".join(re.escape(o) for o in sorted(replacements, key=len, reverse=True))
    pattern = re.compile(rf"(?<![\w.])(?:{versions})(?!\w|\.\d)")
    changed = []
    for path in swift_sites(root):
        with open(path) as file:
            text = file.read()
        replaced = pattern.sub(lambda match: replacements[match.group(0)], text)
        if replaced != text:
            with open(path, "w") as file:
                file.write(replaced)
            changed.append(path)
    return changed


def performance_target(name):
    """The speed-reliant target split from test target `name`: FlowsTests -> FlowsPerformanceTests."""
    return name.removesuffix("Tests") + "PerformanceTests"


def duplicate_definitions():
    """The top-level names this file assigns or defines more than once, sorted.

    A template update merges a table the template adds (`MACROS = []`) as a clean insertion even
    when the project already defines it elsewhere in the file, and the later assignment wins, so
    the check reads the source rather than the values.
    """
    with open(__file__) as file:
        tree = ast.parse(file.read())
    counts = collections.Counter()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            counts[node.name] += 1
        elif isinstance(node, ast.Assign):
            counts.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            counts[node.target.id] += 1
    return sorted(name for name, count in counts.items() if count > 1)


# Apple's privacy manifest, which a module that calls a required-reason API or collects data ships
# at the root of its resource bundle (RESOURCES).
PRIVACY_MANIFEST = "PrivacyInfo.xcprivacy"


def performance_parent(name):
    """The PERFORMANCE_TESTS target whose speed-reliant target is `name`, or None."""
    return next((test for test in PERFORMANCE_TESTS if performance_target(test) == name), None)


def resources_directory(name):
    """Where RESOURCES' paths for target `name` start: Tests/<X>/Performance for X's speed-reliant
    target, Tests/<name> for a test target, else Sources/<name>."""
    if performance_parent(name):
        return f"Tests/{performance_parent(name)}/Performance"
    return f"Tests/{name}" if name in [t[0] for t in TEST_TARGETS] else f"Sources/{name}"


def resources_target(name):
    """The name of target `name`'s module_resources call in its package's BUILD.bazel: a
    speed-reliant target's sits in its test target's package, beside that one's."""
    return "PerformanceResources" if performance_parent(name) else "Resources"


def check_resources(names):
    """RESOURCES names modules by `names`, test targets or their speed-reliant targets, each entry a
    "process" or "copy" of a path that exists under the target, none listed twice or inside
    another, a test target's none under Performance/; and a module holding a privacy manifest
    lists it."""
    tests = [t[0] for t in TEST_TARGETS]
    for name, entries in RESOURCES.items():
        if name.endswith("PerformanceTests") and name not in names + tests:
            assert performance_parent(name), \
                f"RESOURCES names {name}, but no test target in PERFORMANCE_TESTS has a speed-reliant target of that name"
        else:
            assert name in names or name in tests, f"RESOURCES names {name}, which is neither a module nor a test target"
        directory = resources_directory(name)
        #| assert name not in FIRMWARE_MODULES, f"{name} is a firmware module, and Embedded Swift has no resource bundles"  # embedded:line
        paths = [path for _, path in entries]
        for rule, path in entries:
            assert rule in ("process", "copy"), f"RESOURCES gives {directory}/{path} the rule {rule!r}: use \"process\" or \"copy\""
            assert path == os.path.normpath(path) and not os.path.isabs(path) and not path.startswith(".."), \
                f"RESOURCES lists {path!r} for {name}: give a path inside {directory}, without ./, ../ or a trailing /"
            assert os.path.exists(os.path.join(ROOT, directory, path)), \
                f"RESOURCES lists {directory}/{path}, which doesn't exist"
            assert not (name in tests and (path == "Performance" or path.startswith("Performance/"))), \
                f"RESOURCES lists {directory}/{path}, in the speed-reliant tests' directory, which the test target leaves out"
            assert paths.count(path) == 1, f"RESOURCES lists {directory}/{path} more than once"
            outer = [other for other in paths if path.startswith(other + "/")]
            assert not outer, f"RESOURCES lists {directory}/{path} inside {directory}/{outer[0]}, which it lists too"
    for name in names:
        if os.path.isfile(os.path.join(ROOT, "Sources", name, PRIVACY_MANIFEST)):
            assert PRIVACY_MANIFEST in [path for _, path in RESOURCES.get(name, [])], (
                f"Sources/{name} holds a {PRIVACY_MANIFEST} that RESOURCES doesn't list, so it would ship in no bundle: "
                f"add (\"copy\", \"{PRIVACY_MANIFEST}\") to RESOURCES[\"{name}\"]")


def generated_copies(name):
    """The checked-in copies of target `name`'s generated sources (GENERATED_SOURCES), each path
    relative to the target's directory."""
    return [f"Generated/{source}/{out}.swift" for source, _, _, outs in GENERATED_SOURCES.get(name, []) for out in outs] \
        + [f"Generated/{source}.swift" for source, _, _, outs in GENERATED_SOURCES.get(name, []) if not outs]


def check_generated_sources(names, tests):
    every = [source for sources in GENERATED_SOURCES.values() for source, _, _, _ in sources]
    assert len(APPLE_ONLY_GENERATED_SOURCES) == len(set(APPLE_ONLY_GENERATED_SOURCES)), \
        "APPLE_ONLY_GENERATED_SOURCES names a source twice"
    for source in APPLE_ONLY_GENERATED_SOURCES:
        assert source in every, (
            f"APPLE_ONLY_GENERATED_SOURCES names {source}, which GENERATED_SOURCES doesn't, so no checked-in "
            "copies stand in for it off Apple OSes: list it in GENERATED_SOURCES, or leave it out")
    for name, sources in GENERATED_SOURCES.items():
        assert name in names + tests + [TEST_SUPPORT], \
            f"GENERATED_SOURCES names {name}, which is neither a module, a test target nor {TEST_SUPPORT}"
        assert name not in PERFORMANCE_TESTS, \
            f"GENERATED_SOURCES names {name}, whose Performance/ target would compile the copies: generate them into a module"
        assert name not in IOS_MODULES, f"GENERATED_SOURCES names the iOS module {name}, which only the simulator builds"
        #| assert name not in FIRMWARE_MODULES, f"GENERATED_SOURCES names the firmware module {name}, whose Embedded Swift build compiles its directory as it is"  # embedded:line
        assert sources, f"GENERATED_SOURCES gives {name} no sources: list at least one, or leave {name} out"
        given = [source for source, _, _, _ in sources]
        assert len(given) == len(set(given)), f"GENERATED_SOURCES names a source of {name} twice"
        for source, generator, _, outs in sources:
            assert re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", source), \
                f"GENERATED_SOURCES gives {name} the source {source!r}, which isn't a Bazel target's plain name"
            assert generator.startswith("//") or generator.startswith(":"), \
                f"GENERATED_SOURCES gives {source} the generator {generator!r}, which isn't a Bazel label"
            assert len(outs) == len(set(outs)), f"GENERATED_SOURCES names an output of {source} twice"
        directory = ("Sources/" if name in names else "Tests/") + name
        for copy in generated_copies(name):
            assert os.path.isfile(os.path.join(ROOT, directory, copy)), (
                f"GENERATED_SOURCES declares {directory}/{copy}, SwiftPM's copy, which doesn't exist: create it "
                "(an empty file will do), then `just modules` and `just sources`")


def generated_bazel(name):
    """Target `name`'s generated sources in its BUILD.bazel (GENERATED_SOURCES): the load and the
    generated_swift_source calls, or nothing."""
    sources = GENERATED_SOURCES.get(name, [])
    if not sources:
        return "", ""
    rules = ""
    for source, generator, inputs, outs in sources:
        inputs_attr = "    srcs = [\n" + "".join(f'        "{i}",\n' for i in inputs) + "    ],\n" if inputs else ""
        outs_attr = "    outs = [\n" + "".join(f'        "{o}",\n' for o in outs) + "    ],\n" if outs else ""
        copy = f"Generated/{source}/" if outs else f"Generated/{source}.swift"
        rules += (
            f"# {copy} is SwiftPM's copy (GENERATED_SOURCES in scripts/modules.py); Bazel compiles the\n"
            "# generator's output, and `just sources` refreshes the copy.\n"
            f'generated_swift_source(\n    name = "{source}",\n    generator = "{generator}",\n{inputs_attr}{outs_attr}'
            + ("    apple_only = True,\n" if source in APPLE_ONLY_GENERATED_SOURCES else "")
            + f'    tags = ["{RELEASE_EXCLUDED_TAG}"],\n)\n\n'
        )
    return 'load("//tools:generated_sources.bzl", "generated_swift_source")\n', rules


def swift_srcs(name):
    """The `srcs` expression of target `name`'s sources: every .swift file but those in its DocC
    catalog, and with generated sources (GENERATED_SOURCES), the generators' outputs in place of the
    checked-in copies under Generated/."""
    # A catalog's .swift files are tutorial listings (`@Code`), resources DocC reads; SwiftPM
    # leaves a .docc directory out of the sources too.
    sources = GENERATED_SOURCES.get(name, [])
    if not sources:
        return 'glob(["**/*.swift"], exclude = ["*.docc/**"])'
    # allow_empty: a target whose only sources are generated (a test target of the docs' examples)
    # has nothing left once its copies are excluded.
    everywhere = [s for s, _, _, _ in sources if s not in APPLE_ONLY_GENERATED_SOURCES]
    apple = [(s, outs) for s, _, _, outs in sources if s in APPLE_ONLY_GENERATED_SOURCES]
    text = 'glob(["**/*.swift"], exclude = ["*.docc/**", "Generated/**"], allow_empty = True)'
    if everywhere:
        text += " + [" + ", ".join(f'":{s}"' for s in everywhere) + "]"
    if apple:
        # The generators' outputs on Apple OSes, the checked-in copies elsewhere
        # (APPLE_ONLY_GENERATED_SOURCES), as bazel_deps selects Apple-only packages.
        outputs = "".join(f'            ":{s}",\n' for s, _ in apple)
        keys = "".join(f'        "@platforms//os:{os_name}": [\n{outputs}        ],\n' for os_name in APPLE_OSES)
        copies = "".join(f'            "{copy}",\n' for s, outs in apple
                         for copy in ([f"Generated/{s}/{o}.swift" for o in outs] if outs else [f"Generated/{s}.swift"]))
        text += f' + select({{\n{keys}        "//conditions:default": [\n{copies}        ],\n    }})'
    return text


def language_features(name):
    """Target `name`'s (kind, feature) pairs, kind "experimental" or "upcoming", in table order: its
    own (EXPERIMENTAL_FEATURES, UPCOMING_FEATURES), or a speed-reliant target's parent's."""
    name = performance_parent(name) or name
    return ([("experimental", f) for f in EXPERIMENTAL_FEATURES.get(name, [])]
            + [("upcoming", f) for f in UPCOMING_FEATURES.get(name, [])])


def check_language_features(names):
    tests = [t[0] for t in TEST_TARGETS]
    for table, features in [("EXPERIMENTAL_FEATURES", EXPERIMENTAL_FEATURES), ("UPCOMING_FEATURES", UPCOMING_FEATURES)]:
        for name, listed in features.items():
            assert name in names + tests, f"{table} names {name}, which is neither a module nor a test target"
            assert listed, f"{table} gives {name} no features: list at least one, or leave {name} out"
            for feature in listed:
                # A name the compiler knows, optionally with a mode (Name=mode).
                assert re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(=[A-Za-z0-9]+)?", feature), \
                    f"{table} gives {name} {feature!r}, which isn't a feature's name"
                base = feature.split("=")[0]
                assert [f.split("=")[0] for f in listed].count(base) == 1, \
                    f"{table} lists {base} for {name} more than once"
    for name in sorted(set(EXPERIMENTAL_FEATURES) & set(UPCOMING_FEATURES)):
        both = sorted(set(EXPERIMENTAL_FEATURES[name]) & set(UPCOMING_FEATURES[name]))
        assert not both, f"{name} lists {', '.join(both)} as both experimental and upcoming: a feature is one or the other"


def features_setting(name):
    """Target `name`'s language features as Package.swift's swiftSettings entries."""
    spelling = {"experimental": "enableExperimentalFeature", "upcoming": "enableUpcomingFeature"}
    return [f".{spelling[kind]}({swift_string(feature)})" for kind, feature in language_features(name)]


def swift_settings_arg(name, mocking=False):
    """Target `name`'s `swiftSettings:` argument in Package.swift: the MOCKING condition in debug
    builds (with `mocking`), then its language features; or nothing."""
    settings = ['.define("MOCKING", .when(configuration: .debug))'] if mocking else []
    settings += features_setting(name)
    return f", swiftSettings: [{', '.join(settings)}]" if settings else ""


def copts_attr(name):
    """The `copts` lines enabling target `name`'s language features in its swift_library, or nothing."""
    flag = {"experimental": "-enable-experimental-feature", "upcoming": "-enable-upcoming-feature"}
    features = language_features(name)
    if not features:
        return ""
    return (
        "    # Language features (EXPERIMENTAL_FEATURES, UPCOMING_FEATURES in scripts/modules.py).\n"
        "    copts = [\n" + "".join(f'        "{flag[kind]}",\n        "{feature}",\n' for kind, feature in features) + "    ],\n"
    )


def check():
    names = [m[0] for m in MODULES]
    # A plugin is a dependency like a module, but no list of modules below but EXAMPLE_MODULES may name one.
    plugins = macro_names()
    assert len(names + plugins) == len(set(names + plugins)), "duplicate module"
    for name in APPLE_ONLY_TESTS:
        assert name in dict(TEST_TARGETS), f"APPLE_ONLY_TESTS names unknown test target {name}"
    for name in SIMULATOR_TESTS:
        assert name in dict(TEST_TARGETS), f"SIMULATOR_TESTS names unknown test target {name}"
        assert not simulator_only(name), \
            f"{name} depends on an iOS module or a Bazel label, so it runs in the simulator alone already: leave it out of SIMULATOR_TESTS"
    for platform, _, table, minimum, os_name in apple_simulator_platforms():
        table_name = apple_simulator_table_name(platform)
        for name in table:
            assert name in dict(TEST_TARGETS), f"{table_name} names unknown test target {name}"
            assert not simulator_only(name), \
                f"{name} depends on an iOS module or a Bazel label, which {os_name} can't build: leave it out of {table_name}"
            assert not any(is_macro(d) for d in dict(TEST_TARGETS)[name]), \
                f"{name} tests a compiler plugin, which only the Mac's tests can load: leave it out of {table_name}"
        if not table:
            continue
        version = re.search(rf"\.{os_name}\(\.v(\d+)(?:_(\d+))?\)", PLATFORMS)
        assert version, f"{', '.join(table)} run on {os_name} ({table_name}), which PLATFORMS doesn't name"
        minimum_name = apple_simulator_minimum_name(platform)
        assert minimum == f"{version.group(1)}.{version.group(2) or 0}", \
            f"{minimum_name} is {minimum} but PLATFORMS names .{os_name}(.v{version.group(1)}): keep the two in step"
        assert all(os.path.isfile(os.path.join(ROOT, "tools", d, "BUILD.bazel")) for d in (platform, "apple_simulator")), (
            f"{', '.join(table)} run in the {os_name} simulator ({table_name}), which needs tools/{platform} (its "
            f"runner) and tools/apple_simulator (the runner's rule and the device build test) that --{platform} ships: "
            f"from the project template's checkout, ./template.py add <project> --{platform}")
    for name, variables in TEST_ENVIRONMENT.items():
        assert name in dict(TEST_TARGETS), f"TEST_ENVIRONMENT names unknown test target {name}"
        assert variables, f"TEST_ENVIRONMENT gives {name} no variables: list at least one, or leave {name} out"
        for variable in variables:
            assert re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", variable), \
                f"TEST_ENVIRONMENT gives {name} {variable!r}, which isn't an environment variable's name"
            assert variables.count(variable) == 1, f"TEST_ENVIRONMENT lists {variable} for {name} more than once"
    simulated = {name for _, _, table, _, _ in apple_simulator_platforms() for name in table}
    for name in LIVE_TESTS:
        assert name in dict(TEST_TARGETS), f"LIVE_TESTS names unknown test target {name}"
        assert LIVE_TESTS.count(name) == 1, f"LIVE_TESTS lists {name} more than once"
        assert name not in PERFORMANCE_TESTS, \
            f"{name} is a live test, whose speed depends on a service: leave it out of PERFORMANCE_TESTS"
        assert not simulator_test(name) and name not in simulated, \
            f"{name} is a live test, which only its swift_test runs: leave it out of the simulator tests"
    check_language_features(names)
    # !simulator:begin
    # The root BUILD.bazel leaves iOS modules out of the docs and //:package_swift_test through
    # tools/ios.bzl, which only the app type, --ios and --simulator write.
    assert not IOS_MODULES, (
        "IOS_MODULES needs tools/ios.bzl, the iOS test host and the simulator settings the app type, --ios "
        "and --simulator ship: from the project template's checkout, ./template.py add <project> --ios for "
        "an iOS app, or --simulator for the modules and their tests alone")
    # !simulator:end
    hostable = set(WATCH_SIMULATOR_TESTS) | set(TVOS_SIMULATOR_TESTS) | set(VISIONOS_SIMULATOR_TESTS)
    for name in HOSTED_SIMULATOR_TESTS:
        assert name in hostable, (
            f"HOSTED_SIMULATOR_TESTS names {name}, which none of WATCH_SIMULATOR_TESTS, TVOS_SIMULATOR_TESTS and "
            "VISIONOS_SIMULATOR_TESTS lists: only watchOS, tvOS and visionOS simulator tests run hosted")
    tables = {platform: (table, minimum) for platform, _, table, minimum, _ in apple_simulator_platforms()}
    for name, minimums in SIMULATOR_TEST_MINIMUMS.items():
        for platform, version in minimums.items():
            assert platform in tables, \
                f"SIMULATOR_TEST_MINIMUMS gives {name} a minimum for {platform}, which isn't watchos, tvos or visionos"
            table, minimum = tables[platform]
            assert name in table, (
                f"SIMULATOR_TEST_MINIMUMS gives {name} a {platform} minimum, but "
                f"{apple_simulator_table_name(platform)} doesn't list it")
            assert os_version(version) and os_version(version) > os_version(minimum), (
                f"SIMULATOR_TEST_MINIMUMS gives {name} {version!r} for {platform}, which isn't a version above "
                f"{apple_simulator_minimum_name(platform)} ({minimum})")
    for platform, _, table, minimum, os_name in apple_simulator_platforms():
        if not any(name in HOSTED_SIMULATOR_TESTS for name in table):
            continue
        with open(os.path.join(ROOT, "tools", platform, "BUILD.bazel")) as file:
            host = re.search(r'name = "test_host",.*?minimum_os_version = "([^"]+)"', file.read(), re.S)
        assert host, (
            f"HOSTED_SIMULATOR_TESTS runs tests inside tools/{platform}:test_host, which tools/{platform}/BUILD.bazel "
            f"doesn't define: from the project template's checkout, ./template.py update <project>")
        assert host.group(1) == minimum, (
            f"tools/{platform}:test_host's minimum_os_version is {host.group(1)} but "
            f"{apple_simulator_minimum_name(platform)} is {minimum}: keep the two in step")
    # app:begin
    # watchos:begin
    #| # The Apple Watch app (the app type's --watchos) and its launch test build at WATCHOS_MINIMUM.
    #| for directory, _, files in os.walk(os.path.join(ROOT, "Apps")):
    #|     if "BUILD.bazel" not in files:
    #|         continue
    #|     with open(os.path.join(directory, "BUILD.bazel")) as file:
    #|         text = file.read()
    #|     for rule, name, version in re.findall(
    #|             r'^(watchos_application|watchos_unit_test)\(\n    name = "([^"]+)",.*?minimum_os_version = "([^"]+)"',
    #|             text, re.S | re.M):
    #|         package = os.path.relpath(directory, ROOT)
    #|         assert version == WATCHOS_MINIMUM, (
    #|             f"//{package}:{name}'s minimum_os_version is {version} but WATCHOS_MINIMUM is {WATCHOS_MINIMUM}: "
    #|             "keep the two in step")
    #| # A watch target's code (a swift_library for watchOS) builds on no module iOS alone builds.
    #| for directory, _, files in os.walk(os.path.join(ROOT, "Apps")):
    #|     if "BUILD.bazel" not in files:
    #|         continue
    #|     with open(os.path.join(directory, "BUILD.bazel")) as file:
    #|         text = file.read()
    #|     for library in re.findall(r"^swift_library\(\n.*?^\)", text, re.S | re.M):
    #|         if '"@platforms//os:watchos"' not in library:
    #|             continue
    #|         package = os.path.relpath(directory, ROOT)
    #|         name = re.search(r'name = "([^"]+)"', library).group(1)
    #|         for module in re.findall(r'"//Sources/([^":]+)(?::[^"]*)?"', library):
    #|             assert module not in IOS_MODULES or module in WATCH_MODULES, (
    #|                 f"//{package}:{name} builds for watchOS but depends on {module}, which IOS_MODULES builds for "
    #|                 f"iOS alone: add {module} to WATCH_MODULES to build it for watchOS too")
    # watchos:end
    # app:end
    platform_tests = sorted({name for _, _, table, _, _ in apple_simulator_platforms() for name in table})
    if platform_tests:
        with open(os.path.join(ROOT, ".bazelrc")) as file:
            assert "--local_resources=simulator=" in file.read(), (
                f"{', '.join(platform_tests)} run in the watchOS, tvOS or visionOS simulator, one at a time through "
                ".bazelrc's --local_resources=simulator=1, which --watchos, --tvos and --visionos ship")
    simulator_tests = sorted(name for name, _ in TEST_TARGETS if simulator_test(name))
    if simulator_tests:
        with open(os.path.join(ROOT, ".bazelrc")) as file:
            settings = "--local_resources=simulator=" in file.read()
        assert os.path.isfile(os.path.join(ROOT, "tools", "test_host", "BUILD.bazel")) and settings, (
            f"{', '.join(simulator_tests)} run in the iOS simulator (SIMULATOR_TESTS, or a dependency on an iOS "
            "module or a Bazel label), which needs the test host (tools/test_host) and the simulator settings "
            "in .bazelrc (--ios_minimum_os, --ios_simulator_device, --ios_simulator_version, "
            "--local_resources=simulator=1) that the app type, --ios and --simulator ship: from the project "
            "template's checkout, ./template.py add <project> --simulator (or --ios, for an iOS app too)")
    packages = [p[0] for p in PACKAGES]
    for name, _, version in PACKAGES:
        if version.startswith("range:"):
            lower, upper = version_range(version)
            assert "..<" in version and semantic_version(lower) and semantic_version(upper), (
                f"PACKAGES gives {name} {version!r}: write a range as range:<lower>..<<upper>, two versions "
                "such as range:603.0.0..<605.0.0")
            assert semantic_version(lower) < semantic_version(upper), \
                f"PACKAGES gives {name} {version!r}, whose lower bound isn't below its upper"
        # A bare minimum is `from:`, which takes every later 0.x minor release, and those may break the API.
        assert ":" in version or not version.startswith("0."), (
            f"PACKAGES gives {name} {version!r}, a 0.x release whose minor releases may break its API: "
            f"write \"minor:{version}\" for its patch releases, or exact:/range: to say otherwise")
    repeated = sorted({name for name in packages if packages.count(name) > 1})
    assert not repeated, (f"PACKAGES lists {', '.join(repeated)} more than once (a template update can add a row beside "
                          "the project's own): keep one")
    for name, traits in PACKAGE_TRAITS.items():
        assert name in packages, f"PACKAGE_TRAITS names unknown package {name}"
        assert isinstance(traits, list), f"PACKAGE_TRAITS gives {name} {traits!r}, not a list of traits"
        assert len(traits) == len(set(traits)), f"PACKAGE_TRAITS lists a trait of {name} more than once"
    # wasi:begin
    for name in NON_WASI_PACKAGES:
        assert name in packages, f"NON_WASI_PACKAGES names unknown package {name}"
        assert name not in APPLE_ONLY_PACKAGES, f"{name} is Apple-only, which already leaves WASI out"
    # wasi:end
    # wasm:begin
    wasi_targets = [m[0] for m in package_modules()] + [e[0] for e in EXECUTABLES] + [t[0] for t in package_tests()]
    for name in NON_WASI_TARGETS:
        assert name in wasi_targets, \
            f"NON_WASI_TARGETS names {name}, which is no module, executable or test target Package.swift declares"
        assert name not in WASI_EXECUTABLES, f"WASI_EXECUTABLES runs {name}, which NON_WASI_TARGETS leaves out of WASI"
    for name, deps in ([(m[0], m[3]) for m in package_modules() + MACROS] + [(e[0], e[2]) for e in EXECUTABLES]
                       + package_tests() + [(TEST_SUPPORT, TEST_SUPPORT_DEPENDENCIES)]):
        if name in NON_WASI_TARGETS:
            continue
        for d in deps:
            assert d not in NON_WASI_TARGETS, \
                f"{name} depends on {d}, which NON_WASI_TARGETS leaves out of WASI: list {name} there too"
    # wasm:end
    # windows:begin
    for name in NON_WINDOWS_PACKAGES:
        assert name in packages, f"NON_WINDOWS_PACKAGES names unknown package {name}"
        assert name not in APPLE_ONLY_PACKAGES, f"{name} is Apple-only, which already leaves Windows out"
    windows_targets = [m[0] for m in package_modules()] + [e[0] for e in EXECUTABLES] + [t[0] for t in package_tests()]
    for name in NON_WINDOWS_TARGETS:
        assert name in windows_targets, \
            f"NON_WINDOWS_TARGETS names {name}, which is no module, executable or test target Package.swift declares"
    for name, deps in ([(m[0], m[3]) for m in package_modules() + MACROS] + [(e[0], e[2]) for e in EXECUTABLES]
                       + package_tests() + [(TEST_SUPPORT, TEST_SUPPORT_DEPENDENCIES)]):
        if name in NON_WINDOWS_TARGETS:
            continue
        for d in deps:
            assert d not in NON_WINDOWS_TARGETS, \
                f"{name} depends on {d}, which NON_WINDOWS_TARGETS leaves out of Windows: list {name} there too"
    # windows:end
    # android:begin
    android_targets = [m[0] for m in package_modules()] + [e[0] for e in EXECUTABLES]
    for name in NON_ANDROID_TARGETS:
        assert name in android_targets, \
            f"NON_ANDROID_TARGETS names {name}, which is no module or executable Package.swift declares"
    for name, deps in [(m[0], m[3]) for m in package_modules() + MACROS] + [(e[0], e[2]) for e in EXECUTABLES]:
        if name in NON_ANDROID_TARGETS:
            continue
        for d in deps:
            assert d not in NON_ANDROID_TARGETS, \
                f"{name} depends on {d}, which NON_ANDROID_TARGETS leaves out of Android: list {name} there too"
    # android:end
    for name, deps in [(m[0], m[3]) for m in MODULES + MACROS] + [(e[0], e[2]) for e in EXECUTABLES]:
        for d in deps:
            if "/" in d:
                assert d.split("/")[0] in packages, f"{name} depends on unknown package {d}"
            else:
                assert d in names + plugins, f"{name} depends on unknown {d}"
    for name, _, _, deps in MACROS:
        for d in deps:
            if "/" in d:
                continue
            assert not is_macro(d), f"the plugin {name} depends on the plugin {d}: share the code through a module in MODULES"
            assert d not in IOS_MODULES, f"the plugin {name} depends on the iOS module {d}, which the compiler can't load"
            assert d not in TESTING_MODULES, f"the plugin {name} depends on {d}, which imports Testing, a test-only library"
            reached = plugins_reached(d)
            assert not reached, (f"the plugin {name} depends on {d}, which reaches the plugin {reached[0]}: a plugin's "
                                 "modules run inside the compiler and use no macros")
            assert d not in EXAMPLE_MODULES or name in EXAMPLE_MODULES, \
                f"the plugin {name} depends on the example module {d}, so it must be in EXAMPLE_MODULES"
    executables = [e[0] for e in EXECUTABLES]
    assert not set(executables) & set(names + plugins + [PROJECT]), "an executable shares a module's name"
    tests = [t[0] for t in TEST_TARGETS]
    assert len(tests) == len(set(tests)), "duplicate test target"
    for name, deps in TEST_TARGETS:
        for d in deps:
            if d.startswith("//"):
                continue
            if "/" in d:
                assert d.split("/")[0] in packages, f"{name} depends on unknown package {d}"
            else:
                assert d in names + plugins + [PROJECT, TEST_SUPPORT], f"{name} depends on unknown {d}"
        assert not (simulator_test(name) and any(is_macro(d) for d in deps)), \
            f"{name} tests a compiler plugin, which only tests on the Mac can link"
    # A command plugin shares SwiftPM's namespace of targets and products.
    taken = {**{t: "a test target" for t in tests + [TEST_SUPPORT]}, **{e: "an executable" for e in executables},
             **{m: "a macro" for m in plugins}, **{m: "a module" for m in names + [PROJECT]}}
    commands = [p[0] for p in PLUGINS]
    assert len(commands) == len(set(commands)), "duplicate command plugin"
    verbs = [p[1] for p in PLUGINS]
    assert len(verbs) == len(set(verbs)), "two command plugins share a verb"
    for name, _, _, _ in PLUGINS:
        assert name not in taken, f"the command plugin {name} has the name of {taken.get(name)}"
        assert glob.glob(os.path.join(ROOT, "Plugins", name, "**", "*.swift"), recursive=True), \
            f"the command plugin {name} has no Swift sources in Plugins/{name}"
    # !swiftpm:begin
    #| assert not PLUGINS, ("PLUGINS lists command plugins, which are SwiftPM's (`swift package <verb>`), and this "
    #|                      "project has no SwiftPM (--no-swiftpm): Bazel builds none of them")
    # !swiftpm:end
    for name in PERFORMANCE_TESTS:
        assert name in tests, f"PERFORMANCE_TESTS names unknown test target {name}"
        # A SIMULATOR_TESTS target takes only its debug tests into the simulator (test_build_bazel);
        # a simulator-only one has no Mac runner for its Performance/ tests to stay on.
        assert not simulator_only(name), f"{name} runs in the simulator alone, which PERFORMANCE_TESTS doesn't support"
    for name in IOS_MODULES:
        assert name in names, f"IOS_MODULES names unknown module {name}"
    for table, listed in [("APPLE_ONLY_MODULES", APPLE_ONLY_MODULES), ("MACOS_MODULES", MACOS_MODULES)]:
        for name in listed:
            assert name in names, f"{table} names unknown module {name}"
            assert listed.count(name) == 1, f"{table} lists {name} more than once"
            assert name not in IOS_MODULES, f"{name} is in both {table} and IOS_MODULES: an iOS module builds for iOS alone already"
            #| assert name not in FIRMWARE_MODULES, f"{name} is in both {table} and FIRMWARE_MODULES, and the chip has no Apple frameworks"  # embedded:line
    for name in MACOS_MODULES:
        assert name not in APPLE_ONLY_MODULES, f"{name} is in both MACOS_MODULES and APPLE_ONLY_MODULES: keep it in one"
    for name in IOS_MODULES:
        assert apple_oses(name) != ["macos"], f"the iOS module {name} depends on {macos_module(name)}, which only the Mac builds (MACOS_MODULES)"
    for table, listed in [("SIMULATOR_TESTS", SIMULATOR_TESTS)] + [(apple_simulator_table_name(p[0]), p[2]) for p in apple_simulator_platforms()]:
        for name in listed:
            assert apple_oses(name) != ["macos"], \
                f"{table} lists {name}, which depends on {macos_module(name)}, and only the Mac builds that (MACOS_MODULES)"
    for name, _ in TEST_TARGETS:
        assert not simulator_only(name) or apple_oses(name) != ["macos"], \
            f"{name} runs in the simulator alone and depends on {macos_module(name)}, which only the Mac builds (MACOS_MODULES)"
    # wasm:begin
    # A Mac cross-compiles for WASI, and its manifest declares every Apple-only module.
    for name in APPLE_ONLY_MODULES + MACOS_MODULES:
        assert name in NON_WASI_TARGETS, f"{name} builds on Apple platforms alone: list it in NON_WASI_TARGETS too"
    # wasm:end
    # android:begin
    # As it does for Android.
    for name in APPLE_ONLY_MODULES + MACOS_MODULES:
        assert name in NON_ANDROID_TARGETS, f"{name} builds on Apple platforms alone: list it in NON_ANDROID_TARGETS too"
    # android:end
    for name in EXAMPLE_MODULES:
        assert name in names + plugins, f"EXAMPLE_MODULES names unknown module {name}"
    for name in NON_UMBRELLA_MODULES:
        assert name in names, f"NON_UMBRELLA_MODULES names unknown module {name}"
        assert name != PROJECT and umbrella(), f"NON_UMBRELLA_MODULES lists {name}, but the package has no umbrella to leave it out of"
        assert name not in EXAMPLE_MODULES, f"{name} is an example module, which the umbrella already leaves out"
        assert name not in IOS_MODULES, f"{name} is an iOS module, which the umbrella already leaves out"
    for name, _, _, deps in MODULES:
        if name not in EXAMPLE_MODULES:
            for d in deps:
                assert d not in EXAMPLE_MODULES, f"{name} depends on the example module {d}, so it must be in EXAMPLE_MODULES"
    for name, _, _, deps in MODULES:
        if name not in IOS_MODULES:
            for d in deps:
                assert d not in IOS_MODULES, f"{name} depends on the iOS module {d}, so it must be in IOS_MODULES"
    # app:begin
    # watchos:begin
    #| for name in WATCH_MODULES:
    #|     assert name in IOS_MODULES, f"WATCH_MODULES names {name}, which isn't in IOS_MODULES"
    #|     for d in dict((m[0], m[3]) for m in MODULES)[name]:
    #|         assert d not in IOS_MODULES or d in WATCH_MODULES, \
    #|             f"{name} is in WATCH_MODULES and depends on the iOS module {d}, so {d} must be in WATCH_MODULES too"
    # watchos:end
    # app:end
    for name in TESTING_MODULES:
        assert name in names or (name == PROJECT and umbrella()), f"TESTING_MODULES names unknown module {name}"
        assert name not in IOS_MODULES, f"{name} is an iOS module, which the app ships, so it can't import Testing"
        #| assert name not in FIRMWARE_MODULES, f"{name} is a firmware module, and Embedded Swift has no Testing"  # embedded:line
        assert not umbrella() or PROJECT in TESTING_MODULES or name in NON_UMBRELLA_MODULES + EXAMPLE_MODULES, (
            f"{name} imports Testing, so the umbrella must leave it out: list it in NON_UMBRELLA_MODULES (or, in a "
            f"package adopters import from test targets alone, list {PROJECT} in TESTING_MODULES too)")
    for name, _, _, deps in MODULES:
        if name not in TESTING_MODULES:
            for d in deps:
                assert d not in TESTING_MODULES, f"{name} depends on {d}, which imports Testing, so it must be in TESTING_MODULES"
    for name, _, deps in EXECUTABLES:
        for d in deps:
            assert d not in TESTING_MODULES, f"the executable {name} depends on {d}, which imports Testing, a test-only library"
    for name, launched in TEST_EXECUTABLES.items():
        assert name in tests, f"TEST_EXECUTABLES names unknown test target {name}"
        assert not simulator_only(name), f"{name} runs in the simulator alone, which can't start {', '.join(launched)}"
        for e in launched:
            assert e in executables, f"TEST_EXECUTABLES gives {name} the unknown executable {e}"
    for name in SOURCE_READING_TESTS:
        assert name in tests, f"SOURCE_READING_TESTS names unknown test target {name}"
        assert SOURCE_READING_TESTS.count(name) == 1, f"SOURCE_READING_TESTS lists {name} more than once"
        assert not simulator_only(name), f"{name} runs in the simulator alone, which can't read the repository's sources"
    # compilation:begin
    for name in filter(compilation_test, tests):
        assert not simulator_test(name), \
            f"{name} runs compile-time tests ({COMPILATION_TESTING}), which a simulator can't run: it can't start the host's swiftc"
        assert not any(name in platform[2] for platform in apple_simulator_platforms()), \
            f"{name} runs compile-time tests ({COMPILATION_TESTING}), which a simulator can't run: it can't start the host's swiftc"
        #| assert name in NON_WASI_TARGETS or name in IOS_COMPILATION_TESTS, f"{name} runs compile-time tests ({COMPILATION_TESTING}), which WASI can't start a compiler for: list it in NON_WASI_TARGETS"  # wasm:line
    for name in IOS_COMPILATION_TESTS:
        assert name in tests, f"IOS_COMPILATION_TESTS names unknown test target {name}"
        assert compilation_test(name), f"{name} is in IOS_COMPILATION_TESTS but doesn't depend on {COMPILATION_TESTING}"
        assert name not in APPLE_ONLY_TESTS + LIVE_TESTS + list(PERFORMANCE_TESTS) + list(TEST_EXECUTABLES) + SOURCE_READING_TESTS + list(RESOURCES), \
            f"{name} compiles its snippets for the iOS simulator, a Bazel-only target that takes no other table: leave it out of the rest"
    # compilation:end
    # wasm:begin
    for name, expected in WASI_EXECUTABLES.items():
        assert name in executables, f"WASI_EXECUTABLES names unknown executable {name}"
        assert sorted(expected) == ["exit", "stdout"], f"WASI_EXECUTABLES gives {name} {sorted(expected)}, not exactly exit and stdout"
        assert isinstance(expected["stdout"], str) and type(expected["exit"]) is int, \
            f"WASI_EXECUTABLES gives {name} a stdout that isn't a string or an exit that isn't an integer"
    # wasm:end
    check_resources(names)
    check_generated_sources(names, tests)
    # embedded:begin
    #| for name in FIRMWARE_MODULES:
    #|     assert name in names, f"FIRMWARE_MODULES names unknown module {name}"
    #|     for d in dict((m[0], m[3]) for m in MODULES)[name]:
    #|         assert d in FIRMWARE_MODULES, f"firmware module {name} depends on {d}, which is not in FIRMWARE_MODULES"
    # embedded:end
    # benchmarks:begin
    for name, deps in BENCHMARKS:
        for d in deps:
            assert d in names or (d == PROJECT and umbrella()), f"benchmark {name} imports unknown module {d}"
            assert d not in EXAMPLE_MODULES, f"benchmark {name} imports the example module {d}, which has no product"
    # benchmarks:end
    for d in DIFFERENTIAL_DEPENDENCIES:  # differential:line
        assert d in names, f"DIFFERENTIAL_DEPENDENCIES names unknown module {d}"  # differential:line


def macro_names():
    """The compiler plugins' names (MACROS)."""
    return [m[0] for m in MACROS]


def plugins_reached(name):
    """The compiler plugins module `name` depends on, directly or through other modules, sorted."""
    deps = {m[0]: m[3] for m in MODULES}
    reached, seen, pending = set(), set(), [name]
    while pending:
        d = pending.pop()
        if d in seen or "/" in d:
            continue
        seen.add(d)
        if is_macro(d):
            reached.add(d)
        else:
            pending += deps.get(d, [])
    return sorted(reached)


def is_macro(d):
    """Whether dependency `d` names a compiler plugin (MACROS)."""
    return d in macro_names()


def simulator_only(name):
    """Whether test target `name` runs in the iOS simulator alone: it depends on an iOS module or a Bazel
    label, so Package.swift leaves it out."""
    deps = dict(TEST_TARGETS)[name]
    if name in IOS_COMPILATION_TESTS:  # compilation:line
        return False  # compilation:line
    return any(d in IOS_MODULES or d.startswith("//") for d in deps)


# compilation:begin
def compilation_test(name):
    """Whether test target `name` runs compile-time tests (COMPILATION_TESTING)."""
    return COMPILATION_TESTING in dict(TEST_TARGETS).get(name, [])


def compilation_modules_bazel(name, deps):
    """The `<name>Modules` target that lays out what test target `name`'s snippets import, or nothing."""
    if not compilation_test(name):
        return ""
    # Everything the test target depends on but the plugins it tests (whose modules load them) and
    # the package itself: under SwiftPM a snippet can import any module the build made.
    modules = [d for d in deps if not is_macro(d) and d != COMPILATION_TESTING]
    ios = name in IOS_COMPILATION_TESTS
    return (
        "# The swiftmodules and compiler plugins the compile-time tests' snippets import, linked beside\n"
        "# the test binary, where swift-compilation-testing looks for them (tools/compilation_testing.bzl).\n"
        + ("# Built for the iOS simulator (IOS_COMPILATION_TESTS in scripts/modules.py).\n" if ios else "")
        + "swift_compilation_testing_modules(\n"
        f'    name = "{name}Modules",\n'
        "    testonly = True,\n"
        + (f'    ios_simulator_minimum_os = "{IOS_MINIMUM}",\n' if ios else "")
        + ios_compilation_compatible_attr(name)
        + f"{_bazel_deps(modules)}"
        ")\n\n"
    )


def ios_compilation_compatible_attr(name):
    """The `target_compatible_with` that keeps test target `name`'s targets to macOS when its snippets
    compile for the iOS simulator (IOS_COMPILATION_TESTS), which needs Xcode's iOS SDK, or nothing."""
    if name not in IOS_COMPILATION_TESTS:
        return ""
    return ('    target_compatible_with = select({\n'
            "        # IOS_COMPILATION_TESTS in scripts/modules.py: the iOS simulator's SDK is Xcode's.\n"
            '        "@platforms//os:macos": [],\n'
            '        "//conditions:default": ["@platforms//:incompatible"],\n'
            '    }),\n')


# compilation:end
def simulator_test(name):
    """Whether test target `name` runs in the iOS simulator: alone, or on the Mac too (SIMULATOR_TESTS)."""
    return name in SIMULATOR_TESTS or simulator_only(name)


def simulator_label(name):
    """The ios_unit_test that runs simulator test target `name`: the package's own target, or
    `<name>Simulator` beside the Mac tests for one in SIMULATOR_TESTS."""
    return f"//Tests/{name}" + (f":{name}Simulator" if name in SIMULATOR_TESTS else "")


def apple_simulator_platforms():
    """The platforms whose simulator tests tools/apple_simulator runs: (platform as Bazel names it, the
    stem of its targets' names, its table, its deployment target, its name in PLATFORMS)."""
    return [
        ("watchos", "Watch", WATCH_SIMULATOR_TESTS, WATCHOS_MINIMUM, "watchOS"),
        ("tvos", "TV", TVOS_SIMULATOR_TESTS, TVOS_MINIMUM, "tvOS"),
        ("visionos", "Vision", VISIONOS_SIMULATOR_TESTS, VISIONOS_MINIMUM, "visionOS"),
    ]


def apple_simulator_table_name(platform):
    """The table that lists `platform`'s simulator tests, for messages."""
    return {"watchos": "WATCH_SIMULATOR_TESTS", "tvos": "TVOS_SIMULATOR_TESTS", "visionos": "VISIONOS_SIMULATOR_TESTS"}[platform]


def apple_simulator_minimum_name(platform):
    """The constant that holds `platform`'s deployment target, for messages."""
    return {"watchos": "WATCHOS_MINIMUM", "tvos": "TVOS_MINIMUM", "visionos": "VISIONOS_MINIMUM"}[platform]


def simulator_labels(name):
    """Every simulator test that runs test target `name`: its ios_unit_test (simulator_label) when it
    runs in the iOS simulator, and `<name><Stem>Simulator` for each of WATCH_SIMULATOR_TESTS,
    TVOS_SIMULATOR_TESTS and VISIONOS_SIMULATOR_TESTS that lists it."""
    return ([simulator_label(name)] if simulator_test(name) else []) \
        + [f"//Tests/{name}:{name}{stem}Simulator" for _, stem, table, _, _ in apple_simulator_platforms() if name in table]


def spm_dep(d):
    if "/" in d:
        package, product = d.split("/")
        # The manifest's `#if canImport(Darwin)` tests the host, so a Mac cross-compiling for Linux
        # still declares the package; this condition keeps its products out of that build.
        # wasi:begin
        condition = (", condition: .when(platforms: applePlatforms)" if package in APPLE_ONLY_PACKAGES
                     else ", condition: .when(platforms: nonWASIPlatforms)" if package in NON_WASI_PACKAGES else "")
        # wasi:end
        #| condition = ", condition: .when(platforms: applePlatforms)" if package in APPLE_ONLY_PACKAGES else ""  # !wasi:line
        # windows:begin
        if package in NON_WINDOWS_PACKAGES:
            condition = ", condition: .when(platforms: nonWindowsPlatforms)"
            # wasi:begin
            if package in NON_WASI_PACKAGES:
                condition = ", condition: .when(platforms: nonWASIOrWindowsPlatforms)"
            # wasi:end
        # windows:end
        return f'.product(name: "{product}", package: "{package}"{condition})'
    return f'"{d}"'


def spm_deps(deps):
    """A target's `dependencies:` value in Package.swift: a list of its dependencies, with the
    Apple-only products (APPLE_ONLY_PACKAGES) added through `appleOnly(...)`, which gives none off
    Apple platforms."""
    plain = "[" + ", ".join(spm_dep(d) for d in deps if not apple_only(d)) + "]"
    apple = [spm_dep(d) for d in deps if apple_only(d)]
    if not apple:
        return plain
    added = "appleOnly(" + ", ".join(apple) + ")"
    return added if plain == "[]" else f"{plain} + {added}"


def requirement(version):
    """A package's version requirement in a manifest: `from:` the minimum, `exact:` a pinned release,
    `.upToNextMinor(from:)` for `minor:`, patch releases only, or a half-open range
    (`"603.0.0"..<"605.0.0"`) for `range:603.0.0..<605.0.0`. check() refuses a malformed range."""
    if version.startswith("exact:"):
        return f'exact: "{version.removeprefix("exact:")}"'
    if version.startswith("minor:"):
        return f'.upToNextMinor(from: "{version.removeprefix("minor:")}")'
    if version.startswith("range:"):
        lower, upper = version_range(version)
        return f'"{lower}"..<"{upper}"'
    return f'from: "{version}"'


def package_declaration(package):
    """The `.package(...)` that declares `package`, a row of PACKAGES, in a manifest, with the traits
    PACKAGE_TRAITS gives it."""
    identity, url, version = package
    traits = PACKAGE_TRAITS.get(identity)
    traits_argument = "" if traits is None else f", traits: [{', '.join(swift_string(t) for t in traits)}]"
    return f'.package(url: "{url}", {requirement(version)}{traits_argument})'


def version_range(version):
    """The (lower, upper) bounds of a `range:<lower>..<<upper>` version, as written."""
    lower, _, upper = version.removeprefix("range:").partition("..<")
    return lower, upper


def semantic_version(text):
    """`text`'s (major, minor, patch) when it is a semantic version (a pre-release or build suffix
    allowed), else None."""
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?", text)
    return tuple(int(part) for part in match.groups()) if match else None


def os_version(text):
    """`text`'s components when it is an operating system version such as "26.0", else None."""
    return tuple(int(part) for part in text.split(".")) if re.fullmatch(r"\d+(?:\.\d+){0,2}", text) else None


def umbrella_import(name):
    """The umbrella's import of module `name`, left out on the platforms whose build leaves the module
    out (the NON_<PLATFORM>_TARGETS tables), or builds only where it does (apple_oses)."""
    oses = apple_oses(name)
    if oses:
        return f"#if {'os(macOS)' if oses == ['macos'] else 'canImport(Darwin)'}\n@_exported import {name}\n#endif\n"
    platforms = []
    platforms += ["WASI"] if name in NON_WASI_TARGETS else []  # wasm:line
    platforms += ["Windows"] if name in NON_WINDOWS_TARGETS else []  # windows:line
    platforms += ["Android"] if name in NON_ANDROID_TARGETS else []  # android:line
    if platforms:
        return f"#if {' && '.join(f'!os({p})' for p in platforms)}\n@_exported import {name}\n#endif\n"
    return f"@_exported import {name}\n"


def umbrella():
    """Whether the package has a generated umbrella module: unless MODULES lists the project's name."""
    return PROJECT not in [m[0] for m in MODULES]


def package_modules():
    """MODULES that Package.swift declares: every one but the iOS modules."""
    return [m for m in MODULES if m[0] not in IOS_MODULES]


def library_modules():
    """MODULES that the package offers as products and the umbrella imports: every one Package.swift
    declares but the example modules."""
    return [m for m in package_modules() if m[0] not in EXAMPLE_MODULES]


def umbrella_modules():
    """MODULES the generated umbrella imports: every library product but NON_UMBRELLA_MODULES."""
    return [m for m in library_modules() if m[0] not in NON_UMBRELLA_MODULES]


def package_tests():
    """TEST_TARGETS that Package.swift declares: every one but those run in the simulator alone and
    the live tests (LIVE_TESTS)."""
    return [t for t in TEST_TARGETS if not simulator_only(t[0]) and t[0] not in LIVE_TESTS]  # !compilation:line
    #| return [t for t in TEST_TARGETS if not simulator_only(t[0]) and t[0] not in LIVE_TESTS + IOS_COMPILATION_TESTS]  # compilation:line


def package_dependencies():
    """PACKAGES that Package.swift declares: always only those a target it declares uses, as SwiftPM
    warns about a dependency no target uses. A package used only outside Package.swift (iOS modules,
    simulator tests, a hand-written Bazel target) is Bazel's alone (swift/Package.swift)."""
    used = {d.split("/")[0] for _, deps in [(m[0], m[3]) for m in package_modules() + MACROS] + [(e[0], e[2]) for e in EXECUTABLES] + package_tests()
            + [(TEST_SUPPORT, TEST_SUPPORT_DEPENDENCIES)]
            for d in deps if "/" in d and not d.startswith("//")}
    return [p for p in PACKAGES if p[0] in used]


def first_party_reached(name):
    """Every first-party target `name` depends on, itself included, but what the umbrella imports: it
    leaves out the modules a platform doesn't build."""
    graph = {m[0]: m[3] for m in MODULES + MACROS} | {e[0]: e[2] for e in EXECUTABLES} | dict(TEST_TARGETS)
    graph[TEST_SUPPORT] = TEST_SUPPORT_DEPENDENCIES
    reached, pending = [], [name]
    while pending:
        d = pending.pop()
        if d not in reached:
            reached.append(d)
            pending += graph.get(d, [])
    return reached


def macos_module(name):
    """The MACOS_MODULES module that first-party target `name` is or depends on, or None."""
    return next((d for d in first_party_reached(name) if d in MACOS_MODULES), None)


def apple_oses(name):
    """The operating systems first-party target `name` builds on, as Bazel names them, when it is or
    depends on a module in MACOS_MODULES or APPLE_ONLY_MODULES; empty when neither limits it."""
    if macos_module(name):
        return ["macos"]
    return APPLE_OSES if set(first_party_reached(name)) & set(APPLE_ONLY_MODULES) else []


def apple_only_targets():
    """The targets Package.swift leaves out off Apple platforms: APPLE_ONLY_MODULES, MACOS_MODULES and
    all that depends on them, but the umbrella."""
    names = ([m[0] for m in package_modules() + MACROS] + [e[0] for e in EXECUTABLES] + [TEST_SUPPORT]
             + [t[0] for t in package_tests()])
    listed = [name for name in names if apple_oses(name)]
    return listed + [performance_target(name) for name in listed if name in PERFORMANCE_TESTS]


def module_compatible_attr(name):
    """The `target_compatible_with` of a module in APPLE_ONLY_MODULES or MACOS_MODULES, or nothing. Bazel
    skips its dependents with it, so they need none."""
    if name in MACOS_MODULES:
        return ("    # Imports a framework only macOS has (MACOS_MODULES in scripts/modules.py).\n"
                '    target_compatible_with = ["@platforms//os:macos"],\n')
    if name not in APPLE_ONLY_MODULES:
        return ""
    keys = "".join(f'        "@platforms//os:{os_name}": [],\n' for os_name in APPLE_OSES)
    return ("    # Imports an Apple framework (APPLE_ONLY_MODULES in scripts/modules.py).\n"
            "    target_compatible_with = select({\n"
            f"{keys}"
            '        "//conditions:default": ["@platforms//:incompatible"],\n'
            "    }),\n")


def umbrella_bazel_deps(names):
    """The umbrella's `deps`: the modules it imports, those of some platforms alone (apple_oses) in a
    `select`, as umbrella_import has them under `#if`."""
    limited = {name: apple_oses(name) for name in names if apple_oses(name)}
    if not limited:
        return bazel_deps(names)
    listed = "".join(f'        "{bazel_label(d)}",\n' for d in names if d not in limited)
    keys = ""
    for os_name in APPLE_OSES:
        labels = "".join(f'            "{bazel_label(d)}",\n' for d, oses in limited.items() if os_name in oses)
        keys += f'        "@platforms//os:{os_name}": [\n{labels}        ],\n' if labels else ""
    return (
        f"    deps = [\n{listed}    ] + select({{\n"
        "        # APPLE_ONLY_MODULES and MACOS_MODULES in scripts/modules.py, and what depends on them.\n"
        f"{keys}"
        '        "//conditions:default": [],\n'
        "    }),\n"
    )


def apple_only(d):
    return "/" in d and d.split("/")[0] in APPLE_ONLY_PACKAGES


def bazel_deps(deps, testing=False, ios=False):
    """A `deps` attribute, or nothing when there are none; Apple-only products sit in a macOS `select`,
    but for a target only iOS builds (`ios`), which lists them with the rest.
    A compiler plugin (MACROS) goes in a `plugins` attribute instead, but for a test library
    (`testing`), which links the plugin's `<name>Library` in its own package (see MACROS)."""
    if testing:
        return _bazel_deps([f":{d}Library" if is_macro(d) else d for d in deps], ios)
    plugins = "".join(f'        "{bazel_label(d)}",\n' for d in deps if is_macro(d))
    return _bazel_deps([d for d in deps if not is_macro(d)]) + (f"    plugins = [\n{plugins}    ],\n" if plugins else "")


# The Apple operating systems Bazel's platforms name, for APPLE_ONLY_PACKAGES' select.
APPLE_OSES = ["macos", "ios", "tvos", "watchos", "visionos"]


def _bazel_deps(deps, ios=False):
    if not deps:
        return ""
    listed = "".join(f'        "{bazel_label(d)}",\n' for d in deps if ios or not apple_only(d))
    text = f"    deps = [\n{listed}    ]"
    apple = "".join(f'            "{bazel_label(d)}",\n' for d in deps if not ios and apple_only(d))
    if apple:
        # Every Apple OS, as Package.swift's applePlatforms: a module built for the simulator (an iOS
        # module's dependency, a SIMULATOR_TESTS target) would otherwise compile out, without an
        # error, the code it holds under `#if canImport` of these products.
        keys = "".join(f'        "@platforms//os:{os_name}": [\n{apple}        ],\n' for os_name in APPLE_OSES)
        text += (
            " + select({\n"
            "        # Apple-only packages (APPLE_ONLY_PACKAGES in scripts/modules.py).\n"
            f"{keys}"
            '        "//conditions:default": [],\n'
            "    })"
        )
    return text + ",\n"


def bazel_label(d):
    if d.startswith("//") or d.startswith(":"):
        return d
    if "/" in d:
        package, product = d.split("/")
        return f"@swiftpkg_{package.replace('-', '_')}//:{product}"
    if d == TEST_SUPPORT:
        return f"//Tests/{TEST_SUPPORT}"
    return f"//Sources/{d}"


def excluded(path):
    """Non-source files SwiftPM would otherwise warn about, for the target at `path`."""
    return [f for f in ("BUILD.bazel", "README.md", "Performance", "__Snapshots__") if os.path.exists(os.path.join(ROOT, path, f))]


def swift_string(text):
    """`text` as a Swift string literal."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def resources_arg(name):
    """Target `name`'s `resources:` argument in Package.swift (RESOURCES), or nothing."""
    entries = RESOURCES.get(name, [])
    if not entries:
        return ""
    return ", resources: [" + ", ".join(f".{rule}({swift_string(path)})" for rule, path in entries) + "]"


def resources_bazel(name):
    """Target `name`'s resources in its BUILD.bazel (RESOURCES): the load, the swift_library's `srcs`
    and `data`, and the module_resources call (tools/resources.bzl). Without resources, the plain
    `srcs` and nothing else."""
    entries = RESOURCES.get(name, [])
    if not entries:
        return "", f"    srcs = {swift_srcs(name)},\n", "", ""
    what = ("speed-reliant tests' fixtures" if performance_parent(name)
            else "tests' fixtures" if resources_directory(name).startswith("Tests/") else "module's resources")
    target = resources_target(name)
    # The speed-reliant target's SwiftPM path is the package's Performance/, which its entries are
    # relative to.
    directory = '    directory = "Performance",\n' if performance_parent(name) else ""
    lists = "".join(
        f"    {rule} = [\n" + "".join(f'        "{path}",\n' for r, path in entries if r == rule) + "    ],\n"
        for rule in ("process", "copy") if any(r == rule for r, _ in entries)
    )
    return (
        'load("//tools:resources.bzl", "module_resources", "module_resources_data")\n',
        '    # `Bundle.module`, as SwiftPM generates it, for the resources below.\n'
        f'    srcs = {swift_srcs(name)} + [":{target}Accessor"],\n',
        f'    data = module_resources_data("{target}"),\n',
        f"\n# The {what} (RESOURCES in scripts/modules.py), in the bundle SwiftPM builds for them.\n"
        "module_resources(\n"
        f'    name = "{target}",\n'
        f'    bundle_name = "{PROJECT}_{name}",\n'
        f'    bundle_id = "{PROJECT.lower()}.{name}.resources",\n'
        f"{directory}"
        f"{lists}"
        ")\n",
    )


def exclude_arg(path):
    files = excluded(path)
    if files == ["BUILD.bazel"]:
        return ", exclude: bazelFiles"
    if files:
        return ", exclude: [" + ", ".join(f'"{f}"' for f in files) + "]"
    return ""


# wasm:begin
def exit_test_files(directory, excludes):
    """Swift files under `directory` (outside `excludes`) holding an exit test, as a Swift array literal."""
    root = os.path.join(ROOT, directory)
    found = []
    for folder, _, files in sorted(os.walk(root)):
        for file in sorted(files):
            rel = os.path.relpath(os.path.join(folder, file), root)
            if not file.endswith(".swift") or any(rel.startswith(e) for e in excludes):
                continue
            with open(os.path.join(folder, file), encoding="utf-8") as f:
                if "processExitsWith" in f.read():
                    found.append(rel)
    return "[" + ", ".join(f'"{f}"' for f in found) + "]"


# wasm:end
def package_swift():
    lines = [
        f"// swift-tools-version: {SWIFT}",
    ] + (["import CompilerPluginSupport"] if MACROS else []) + [
        "import PackageDescription",
        "",
        "// GENERATED by scripts/modules.py — edit the table there, then run `just modules`.",
        "//",
        "// The published package definition. Bazel is the development build system; both are generated",
        "// from the same table, and `just verify` builds and tests with both.",
        "",
        "// Every target directory holds a BUILD.bazel, which SwiftPM must be told to ignore.",
        'let bazelFiles = ["BUILD.bazel"]',
        "",
        # wasm:begin
        f"// The WebAssembly test run (scripts/wasi_test.py) sets {PROJECT.upper()}_WASI_TESTS to a comma-separated",
        "// list of test targets: the package then declares only those, as one binary of every target",
        "// can pass wasmtime's limit of a million functions, and leaves out each test file with an exit",
        "// test, since WASI cannot start a child process. Unset, nothing changes.",
        f'let wasiTests = Context.environment["{PROJECT.upper()}_WASI_TESTS"].map {{ Set($0.split(separator: ",").map(String.init)) }}',
        "",
        "func testExcludes(_ excludes: [String], wasi exitTestFiles: [String]) -> [String] {",
        "    wasiTests == nil ? excludes : excludes + exitTestFiles",
        "}",
        "",
        # wasm:end
    ]
    apple_packages = [p for p in package_dependencies() if p[0] in APPLE_ONLY_PACKAGES]
    if apple_packages:
        apple_dependencies = [f"    {package_declaration(p)}," for p in apple_packages]
        lines += [
            "// Packages only Apple platforms build (APPLE_ONLY_PACKAGES in scripts/modules.py), declared on an",
            "// Apple host alone, since SwiftPM builds every package's plugins and theirs may not build",
            "// elsewhere. Their products link for Apple platforms only, even when a Mac cross-compiles.",
            "let applePlatforms: [Platform] = [.macOS, .macCatalyst, .iOS, .tvOS, .watchOS, .visionOS]",
            "",
            "#if canImport(Darwin)",
            "let appleOnlyDependencies: [Package.Dependency] = [",
        ] + apple_dependencies + [
            "]",
            "",
            "func appleOnly(_ products: Target.Dependency...) -> [Target.Dependency] { products }",
            "#else",
            "let appleOnlyDependencies: [Package.Dependency] = []",
            "",
            "func appleOnly(_ products: Target.Dependency...) -> [Target.Dependency] { [] }",
            "#endif",
            "",
        ]
    if apple_only_targets():
        lines += [
            "// The targets only Apple platforms build (APPLE_ONLY_MODULES and MACOS_MODULES in",
            "// scripts/modules.py, and what depends on them): on any other host the package leaves them",
            "// out, with their products.",
            "#if canImport(Darwin)",
            "let appleOnlyTargets: Set<String> = []",
            "#else",
            "let appleOnlyTargets: Set<String> = [" + ", ".join(f'"{t}"' for t in apple_only_targets()) + "]",
            "#endif",
            "",
        ]
    # wasi:begin
    if NON_WASI_PACKAGES:
        lines += [
            "// Where the packages that don't build for WebAssembly have their products linked: every",
            "// platform but WASI (NON_WASI_PACKAGES in scripts/modules.py).",
            "let nonWASIPlatforms: [Platform] = [",
            "    .macOS, .macCatalyst, .iOS, .tvOS, .watchOS, .visionOS, .driverKit,",
            "    .linux, .windows, .android, .openbsd,",
            "]",
            "",
        ]
    # wasi:end
    # wasm:begin
    if NON_WASI_TARGETS:
        left_out = NON_WASI_TARGETS + [performance_target(t) for t in NON_WASI_TARGETS if t in PERFORMANCE_TESTS]
        lines += [
            "// The targets the WebAssembly test run doesn't build (NON_WASI_TARGETS in scripts/modules.py):",
            "// with wasiTests set the package leaves them out, with their products.",
            "let nonWASITargets: Set<String> = wasiTests == nil ? [] : [" + ", ".join(f'"{t}"' for t in left_out) + "]",
            "",
        ]
    # wasm:end
    # windows:begin
    if NON_WINDOWS_PACKAGES:
        lines += [
            "// Where the packages that don't build for Windows have their products linked: every platform",
            "// but Windows (NON_WINDOWS_PACKAGES in scripts/modules.py).",
            "let nonWindowsPlatforms: [Platform] = [",
            "    .macOS, .macCatalyst, .iOS, .tvOS, .watchOS, .visionOS, .driverKit,",
            "    .linux, .android, .wasi, .openbsd,",
            "]",
            "",
        ]
        # wasi:begin
        if set(NON_WINDOWS_PACKAGES) & set(NON_WASI_PACKAGES):
            lines += [
                "// Where the packages that build for neither WebAssembly nor Windows have their products linked.",
                "let nonWASIOrWindowsPlatforms: [Platform] = [",
                "    .macOS, .macCatalyst, .iOS, .tvOS, .watchOS, .visionOS, .driverKit,",
                "    .linux, .android, .openbsd,",
                "]",
                "",
            ]
        # wasi:end
    if NON_WINDOWS_TARGETS:
        left_out = NON_WINDOWS_TARGETS + [performance_target(t) for t in NON_WINDOWS_TARGETS if t in PERFORMANCE_TESTS]
        lines += [
            "// The targets Windows doesn't build (NON_WINDOWS_TARGETS in scripts/modules.py): there the",
            "// package leaves them out, with their products.",
            "#if os(Windows)",
            "let nonWindowsTargets: Set<String> = [" + ", ".join(f'"{t}"' for t in left_out) + "]",
            "#else",
            "let nonWindowsTargets: Set<String> = []",
            "#endif",
            "",
        ]
    # windows:end
    # android:begin
    if set(NON_ANDROID_TARGETS) & {m[0] for m in umbrella_modules()} and umbrella():
        lines += [
            "// Where the umbrella depends on the modules the Android build can't compile: every platform",
            "// but Android (NON_ANDROID_TARGETS in scripts/modules.py).",
            "let nonAndroidTargets: Set<String> = [" + ", ".join(f'"{t}"' for t in NON_ANDROID_TARGETS) + "]",
            "let nonAndroidPlatforms: [Platform] = [",
            "    .macOS, .macCatalyst, .iOS, .tvOS, .watchOS, .visionOS, .driverKit,",
            "    .linux, .windows, .wasi, .openbsd,",
            "]",
            "",
        ]
    # android:end
    lines += [
        "// Typed arrays of their own: as one `Package(...)` expression, a large manifest is too big for",
        "// the type checker.",
        "let products: [Product] = [",
    ]
    if umbrella():
        lines.append(f'    .library(name: "{PROJECT}", targets: ["{PROJECT}"]),')
    lines += [f'    .library(name: "{m[0]}", targets: ["{m[0]}"]),' for m in library_modules()]
    lines += [f'    .executable(name: "{e[0]}", targets: ["{e[0]}"]),' for e in EXECUTABLES]
    lines += [f'    .plugin(name: "{p[0]}", targets: ["{p[0]}"]),' for p in PLUGINS]
    plain_packages = [p for p in package_dependencies() if p[0] not in APPLE_ONLY_PACKAGES]
    added = " + appleOnlyDependencies" if apple_packages else ""
    lines += ["]", ""]
    if plain_packages or not apple_packages:
        lines += ["let dependencies: [Package.Dependency] = ["]
        lines += [f"    {package_declaration(p)}," for p in plain_packages]
        lines += ["]" + added]
    else:
        lines += ["let dependencies: [Package.Dependency] = appleOnlyDependencies"]
    lines += ["", "let targets: [Target] = ["]
    group = None
    for name, g, _, deps in package_modules():
        if g != group:
            lines.append(f"    // {g}")
            group = g
        ex = exclude_arg(f"Sources/{name}")
        settings = swift_settings_arg(name, mocking=MOCKING in deps)
        resources = resources_arg(name)
        if deps:
            lines.append(f'    .target(name: "{name}", dependencies: {spm_deps(deps)}{ex}{resources}{settings}),')
        else:
            lines.append(f'    .target(name: "{name}"{ex}{resources}{settings}),')
    for name, g, _, deps in MACROS:
        lines.append(f"    // {g}: compiler plugin")
        lines.append(f'    .macro(name: "{name}", dependencies: {spm_deps(deps)}{exclude_arg(f"Sources/{name}")}),')
    if EXECUTABLES:
        lines += ["", "    // Executables"]
    for name, _, deps in EXECUTABLES:
        lines.append(f'    .executableTarget(name: "{name}", dependencies: {spm_deps(deps)}{exclude_arg(f"Sources/{name}")}),')
    if PLUGINS:
        lines += ["", "    // Command plugins (PLUGINS in scripts/modules.py), which Bazel doesn't build"]
    for name, verb, description, reason in PLUGINS:
        intent = f".custom(verb: {swift_string(verb)}, description: {swift_string(description)})"
        permissions = "" if reason is None else f", permissions: [.writeToPackageDirectory(reason: {swift_string(reason)})]"
        lines.append(f'    .plugin(name: "{name}", capability: .command(intent: {intent}{permissions}){exclude_arg(f"Plugins/{name}")}),')
    all_deps = ", ".join(f'"{m[0]}"' for m in umbrella_modules())
    support_deps_arg = f"dependencies: {spm_deps(TEST_SUPPORT_DEPENDENCIES)}, " if TEST_SUPPORT_DEPENDENCIES else ""
    umbrella_deps = f"[{all_deps}]"
    umbrella_sets = left_out_sets({m[0] for m in umbrella_modules()})
    # android:begin
    dependency = "Target.Dependency.target(name: $0)"
    if set(NON_ANDROID_TARGETS) & {m[0] for m in umbrella_modules()}:
        dependency = ("Target.Dependency.target(name: $0, condition: nonAndroidTargets.contains($0) "
                      "? .when(platforms: nonAndroidPlatforms) : nil)")
    if umbrella_sets:
        umbrella_deps += ".filter { " + " && ".join(f"!{s}.contains($0)" for s in umbrella_sets) + " }"
    if umbrella_sets or dependency != "Target.Dependency.target(name: $0)":
        umbrella_deps += f".map {{ {dependency} }}"
    # android:end
    # !android:begin
    if umbrella_sets:
        umbrella_deps += (".filter { " + " && ".join(f"!{s}.contains($0)" for s in umbrella_sets)
                          + " }.map { Target.Dependency.target(name: $0) }")
    # !android:end
    if umbrella():
        lines += [
            "",
            f"    // Umbrella: `import {PROJECT}` imports every module.",
            f'    .target(name: "{PROJECT}", dependencies: {umbrella_deps}, exclude: bazelFiles),',
        ]
    lines += [
        "",
        "    // Shared fixtures (data only) for every test target.",
        f'    .target(name: "{TEST_SUPPORT}", {support_deps_arg}path: "Tests/{TEST_SUPPORT}", exclude: bazelFiles),',
        "",
    ]
    for name, deps in package_tests():
        files = excluded(f"Tests/{name}")
        ex = "[" + ", ".join(f'"{f}"' for f in files) + "]" if files != ["BUILD.bazel"] else "bazelFiles"
        lines.append(f'    .testTarget(name: "{name}", dependencies: {spm_deps(deps)}, exclude: testExcludes({ex}, wasi: {exit_test_files(f"Tests/{name}", files)}){resources_arg(name)}{swift_settings_arg(name)}),')  # wasm:line
        #| lines.append(f'    .testTarget(name: "{name}", dependencies: {spm_deps(deps)}, exclude: {ex}{resources_arg(name)}{swift_settings_arg(name)}),')  # !wasm:line
    if PERFORMANCE_TESTS:
        lines += [
            "",
            "    // Speed-reliant tests, split from the target of the same module (PERFORMANCE_TESTS in scripts/modules.py).",
        ]
        for name, deps in TEST_TARGETS:
            if name in PERFORMANCE_TESTS:
                lines.append(f'    .testTarget(name: "{performance_target(name)}", dependencies: {spm_deps(deps)}, path: "Tests/{name}/Performance", exclude: testExcludes([], wasi: {exit_test_files(f"Tests/{name}/Performance", [])}){resources_arg(performance_target(name))}{swift_settings_arg(performance_target(name))}),')  # wasm:line
                #| lines.append(f'    .testTarget(name: "{performance_target(name)}", dependencies: {spm_deps(deps)}, path: "Tests/{name}/Performance"{resources_arg(performance_target(name))}{swift_settings_arg(performance_target(name))}),')  # !wasm:line
    lines += [
        "]",
        "",
        "let package = Package(",
        f'    name: "{PROJECT}",',
        "    // Keep in step with .bazelrc's --macos_minimum_os.",
        f"    platforms: {PLATFORMS},",
        f"    products: {product_list()},",
        "    dependencies: dependencies,",
        f"    targets: {target_list()}",
        ")",
        "",
    ]
    return "\n".join(lines)


def left_out_sets(names=None):
    """The manifest's sets of targets a build leaves out (non<Platform>Targets, appleOnlyTargets), one
    for each that lists any of `names` (every target when None)."""
    sets = []
    if apple_only_targets() and (names is None or set(apple_only_targets()) & names):
        sets.append("appleOnlyTargets")
    if NON_WASI_TARGETS and (names is None or set(NON_WASI_TARGETS) & names):  # wasm:line
        sets.append("nonWASITargets")  # wasm:line
    if NON_WINDOWS_TARGETS and (names is None or set(NON_WINDOWS_TARGETS) & names):  # windows:line
        sets.append("nonWindowsTargets")  # windows:line
    return sets


def product_list():
    """The manifest's expression for the products it offers: `products`, less those of the targets a
    build leaves out (left_out_sets)."""
    sets = left_out_sets()
    return "products.filter { " + " && ".join(f"!{s}.contains($0.name)" for s in sets) + " }" if sets else "products"


def target_list():
    """The manifest's expression for the targets it declares: `targets`, filtered for each build that
    declares fewer (the WebAssembly tests' and Windows')."""
    filters = []
    filters.append("$0.type != .test || wasiTests?.contains($0.name) ?? true")  # wasm:line
    filters += [f"!{s}.contains($0.name)" for s in left_out_sets()]
    if len(filters) > 1:
        return "targets.filter { " + " && ".join(f"({f})" for f in filters) + " }"
    return f"targets.filter {{ {filters[0]} }}" if filters else "targets"


def dependency_manifest():
    deps = "".join(f"        {package_declaration(p)},\n" for p in PACKAGES)
    return (
        f"// swift-tools-version: {SWIFT}\n"
        "import PackageDescription\n\n"
        "// GENERATED by scripts/modules.py. Dependency-resolution manifest for Bazel\n"
        "// (rules_swift_package_manager); it lists the same packages as the root Package.swift.\n"  # swiftpm:line
        #| "// (rules_swift_package_manager), from PACKAGES in scripts/modules.py.\n"  # !swiftpm:line
        "// After changing it, run `just resolve`.\n"
        "let package = Package(\n"
        f'    name: "{PROJECT}Dependencies",\n'
        f'    platforms: [.macOS("{MACOS_MINIMUM}")],\n'
        f"    dependencies: [\n{deps}    ]\n"
        ")\n"
    )


# apple_docs:begin
#| def docs_platforms(name, deps):
#|     """The DOCS_PLATFORMS module `name` with `deps` is documented for besides the Mac: none when only
#|     the Mac builds it (MACOS_MODULES, which the umbrella leaves out elsewhere) or when it uses an
#|     Apple-only package (APPLE_ONLY_PACKAGES), directly or through other modules (the umbrella), as
#|     those are view-test tools that don't build for every platform's devices (ViewInspector doesn't
#|     for visionOS's), and a module on one has the same API everywhere it builds."""
#|     if macos_module(name):
#|         return []
#|     modules = {m[0]: m[3] for m in MODULES}
#|     seen, pending = set(), list(deps)
#|     while pending:
#|         d = pending.pop()
#|         if d in seen:
#|             continue
#|         seen.add(d)
#|         if apple_only(d):
#|             return []
#|         pending += modules.get(d, [])
#|     return DOCS_PLATFORMS
#|
#|
#| def platform_symbol_graphs_bazel(name, testing_attr, platforms):
#|     """A documented module's `platform_symbol_graphs` attribute and its symbol graph for each of
#|     `platforms`, or two empty strings when the list is empty. The select gives Linux none, since
#|     only Xcode has the SDKs."""
#|     if not platforms:
#|         return "", ""
#|     labels = "".join(f'            ":{name}{stem}SymbolGraph",\n' for _, stem, _ in platforms)
#|     attr = (
#|         "    platform_symbol_graphs = select({\n"
#|         '        "@platforms//os:macos": [\n'
#|         f"{labels}"
#|         "        ],\n"
#|         '        "//conditions:default": [],\n'
#|         "    }),\n"
#|     )
#|     targets = "\n# The module's symbol graph for each of DOCS_PLATFORMS' devices, which its archive documents with\n# the host's on a Mac.\n" + "\n".join(
#|         "docc_symbol_graph(\n"
#|         f'    name = "{name}{stem}SymbolGraph",\n'
#|         f'    module = ":{name}",\n'
#|         f'    platform = "{platform}",\n'
#|         + (f'    minimum_os_version = "{minimum}",\n' if minimum else "")
#|         + f"{testing_attr}"
#|         '    tags = ["manual"],\n'
#|         ")\n"
#|         for platform, stem, minimum in platforms
#|     )
#|     return attr, targets
#|
#|
# apple_docs:end
def build_bazel(name, description, deps, linked=()):
    """A module's BUILD.bazel. `linked` names modules its catalog links to without importing them:
    their archives join its docs' dependencies alone."""
    embedded = ""  # embedded:line
    # embedded:begin
    #| if name in FIRMWARE_MODULES:
    #|     embedded_deps = "".join(f'        "{bazel_label(d)}:{d}Embedded",\n' for d in deps)
    #|     embedded_deps_attr = f"    deps = [\n{embedded_deps}    ],\n" if deps else ""
    #|     embedded = (
    #|         "\n# The module as Embedded Swift for the chip (FIRMWARE_MODULES in scripts/modules.py), which\n"
    #|         "# //Firmware:Modules links into the firmware.\n"
    #|         "embedded_swift_module(\n"
    #|         f'    name = "{name}Embedded",\n'
    #|         '    srcs = glob(["**/*.swift"], exclude = ["*.docc/**"]),\n'
    #|         f'    module_name = "{name}",\n'
    #|         f'    package_name = "{PROJECT.lower()}",\n'
    #|         f"{copts_attr(name)}"
    #|         f"{embedded_deps_attr}"
    #|         '    visibility = ["//visibility:public"],\n'
    #|         ")\n"
    #|     )
    # embedded:end
    resources_load, srcs_attr, data_attr, resources = resources_bazel(name)
    generated_load, generated = generated_bazel(name)
    deps_attr = umbrella_bazel_deps(deps) if name == PROJECT and umbrella() else bazel_deps(deps)
    defines_attr = (
        "    # Mock<Protocol> types from @Mockable, in debug builds only (MOCKING in scripts/modules.py).\n"
        '    defines = select({"//tools:debug": ["MOCKING"], "//conditions:default": []}),\n'
    ) if MOCKING in deps else ""
    copts = copts_attr(name)
    testing_attr = (
        "    # Imports Testing, found on the developer search paths (TESTING_MODULES in scripts/modules.py).\n"
        "    always_include_developer_search_paths = True,\n"
    ) if name in TESTING_MODULES else ""
    # app:begin
    # watchos:begin
    #| # The iOS module's BUILD.bazel below, built for watchOS as well. Written out whole rather than
    #| # patched, so a project without the watch app keeps the iOS text as it is.
    #| if name in WATCH_MODULES:
    #|     return (
    #|         "# GENERATED by scripts/modules.py — edit the table there, then run `just modules`.\n\n"
    #|         f"{resources_load}"
    #|         'load("//tools:swift_rules.bzl", "swift_library")\n\n'
    #|         f"# {description}\n"
    #|         "# iOS and watchOS only (IOS_MODULES and WATCH_MODULES in scripts/modules.py): built through the\n"
    #|         "# iPhone and watch apps and the simulator tests, skipped by `bazel build //...` on the Mac.\n"
    #|         "swift_library(\n"
    #|         f'    name = "{name}",\n'
    #|         f"{srcs_attr}"
    #|         f"{data_attr}"
    #|         f'    module_name = "{name}",\n'
    #|         f"{defines_attr}"
    #|         f"{copts}"
    #|         f"{deps_attr}"
    #|         "    target_compatible_with = select({\n"
    #|         '        "@platforms//os:ios": [],\n'
    #|         '        "@platforms//os:watchos": [],\n'
    #|         '        "//conditions:default": ["@platforms//:incompatible"],\n'
    #|         "    }),\n"
    #|         '    visibility = ["//visibility:public"],\n'
    #|         ")\n"
    #|         f"{resources}"
    #|     )
    # watchos:end
    # app:end
    if name in IOS_MODULES:
        return (
            "# GENERATED by scripts/modules.py — edit the table there, then run `just modules`.\n\n"
            f"{resources_load}"
            'load("//tools:swift_rules.bzl", "swift_library")\n\n'
            f"# {description}\n"
            "# iOS only (IOS_MODULES in scripts/modules.py): built for the simulator through the app and the\n"
            "# simulator tests, skipped by `bazel build //...` on the Mac.\n"
            "swift_library(\n"
            f'    name = "{name}",\n'
            f"{srcs_attr}"
            f"{data_attr}"
            f'    module_name = "{name}",\n'
            f"{defines_attr}"
            f"{copts}"
            f"{deps_attr}"
            '    target_compatible_with = ["@platforms//os:ios"],\n'
            '    visibility = ["//visibility:public"],\n'
            ")\n"
            f"{resources}"
        )
    if name in EXAMPLE_MODULES:
        return (
            "# GENERATED by scripts/modules.py — edit the table there, then run `just modules`.\n\n"
            f"{generated_load}"
            f"{resources_load}"
            'load("//tools:swift_rules.bzl", "swift_library")\n\n'
            f"{generated}"
            f"# {description}\n"
            "# An example (EXAMPLE_MODULES in scripts/modules.py): no product, umbrella import or docs.\n"
            "swift_library(\n"
            f'    name = "{name}",\n'
            f"{srcs_attr}"
            f"{data_attr}"
            f'    module_name = "{name}",\n'
            f"{defines_attr}"
            f"{copts}"
            f"{deps_attr}"
            f"{testing_attr}"
            f"{module_compatible_attr(name)}"
            '    visibility = ["//visibility:public"],\n'
            ")\n"
            f"{resources}"
        )
    doc_deps = "".join(f'        "{bazel_label(d)}:{d}Documentation",\n' for d in [*deps, *linked] if "/" not in d and not is_macro(d))
    doc_deps_attr = f"    deps = [\n{doc_deps}    ],\n" if doc_deps else ""
    docs_testing_attr = "    always_include_developer_search_paths = True,\n" if name in TESTING_MODULES else ""
    # apple_docs:begin
    #| platforms = docs_platforms(name, deps)
    #| docc_symbols = '"docc_archive", "docc_symbol_graph"' if platforms else '"docc_archive"'
    #| platform_graphs_attr, platform_graphs = platform_symbol_graphs_bazel(name, docs_testing_attr, platforms)
    # apple_docs:end
    embedded_load = 'load("//tools:embedded.bzl", "embedded_swift_module")\n' if embedded else ""  # embedded:line
    return (
        "# GENERATED by scripts/modules.py — edit the table there, then run `just modules`.\n\n"
        'load("//tools:docc.bzl", "docc_archive")\n'  # !apple_docs:line
        #| f'load("//tools:docc.bzl", {docc_symbols})\n'  # apple_docs:line
        f"{embedded_load}"  # embedded:line
        f"{generated_load}"
        f"{resources_load}"
        'load("//tools:swift_rules.bzl", "swift_library")\n\n'
        f"{generated}"
        f"# {description}\n"
        "swift_library(\n"
        f'    name = "{name}",\n'
        f"{srcs_attr}"
        f"{data_attr}"
        f'    module_name = "{name}",\n'
        f"{defines_attr}"
        f"{copts}"
        f"{deps_attr}"
        f"{testing_attr}"
        f"{module_compatible_attr(name)}"
        '    visibility = ["//visibility:public"],\n'
        ")\n"
        f"{resources}"
        "\n"
        "# The module's DocC archive, merged into //:docs. `manual` keeps it out of `bazel build //...`.\n"
        "docc_archive(\n"
        f'    name = "{name}Documentation",\n'
        f'    module = ":{name}",\n'
        '    catalog = glob(["*.docc/**"], allow_empty = True),\n'
        f"{doc_deps_attr}"
        #| f"{platform_graphs_attr}"  # apple_docs:line
        f"{docs_testing_attr}"
        '    tags = ["manual"],\n'
        '    visibility = ["//visibility:public"],\n'
        ")\n"
        #| f"{platform_graphs}"  # apple_docs:line
        f"{embedded}"  # embedded:line
    )


def executable_build_bazel(name, description, deps):
    deps_attr = bazel_deps(deps)
    return (
        "# GENERATED by scripts/modules.py — edit EXECUTABLES there, then run `just modules`.\n\n"
        'load("//tools:swift_rules.bzl", "swift_binary")\n\n'
        f"# {description}\n"
        "swift_binary(\n"
        f'    name = "{name}",\n'
        '    srcs = glob(["**/*.swift"], exclude = ["*.docc/**"]),\n'
        f'    module_name = "{name}",\n'
        f"{deps_attr}"
        '    visibility = ["//visibility:public"],\n'
        ")\n"
    )


def macro_build_bazel(name, description, deps):
    return (
        "# GENERATED by scripts/modules.py — edit MACROS there, then run `just modules`.\n\n"
        'load("//tools:swift_rules.bzl", "swift_compiler_plugin")\n\n'
        f"# {description}\n"
        "swift_compiler_plugin(\n"
        f'    name = "{name}",\n'
        '    srcs = [":srcs"],\n'
        f'    module_name = "{name}",\n'
        f"{bazel_deps(deps)}"
        '    visibility = ["//visibility:public"],\n'
        ")\n\n"
        "# The sources, which the plugin's tests also compile as a library (MACROS in scripts/modules.py).\n"
        "filegroup(\n"
        '    name = "srcs",\n'
        '    srcs = glob(["**/*.swift"], exclude = ["*.docc/**"]),\n'
        '    visibility = ["//Tests:__subpackages__"],\n'
        ")\n"
    )


def macro_library_bazel(name):
    """The testonly library of plugin `name`'s sources that a test package links (see MACROS)."""
    deps = dict((m[0], m[3]) for m in MACROS)[name]
    return (
        f"# {name}'s sources as a library of the same module, for these tests to link (MACROS in\n"
        "# scripts/modules.py). Its `@main` entry point is renamed, as swift_compiler_plugin renames\n"
        "# the plugin's, so it doesn't clash with the test runner's.\n"
        "swift_library(\n"
        f'    name = "{name}Library",\n'
        "    testonly = True,\n"
        f'    srcs = ["//Sources/{name}:srcs"],\n'
        f'    module_name = "{name}",\n'
        "    copts = [\n"
        '        "-Xfrontend",\n'
        '        "-entry-point-function-name",\n'
        '        "-Xfrontend",\n'
        f'        "{name}_main",\n'
        "    ],\n"
        f'    tags = ["{RELEASE_EXCLUDED_TAG}"],\n'
        f"{bazel_deps(deps)}"
        ")\n\n"
    )


def macros_bzl():
    packages = "".join(f'    "Sources/{name}",\n' for name in macro_names())
    return (
        '"""GENERATED by scripts/modules.py (MACROS) — edit the table there, then run `just modules`."""\n\n'
        "# The source packages that hold a compiler plugin rather than a library: the root BUILD.bazel\n"
        "# leaves them out of the docs and the products.\n"
        f"MACRO_PACKAGES = [\n{packages}]\n"
    )


# embedded:begin
def firmware_build_bazel():
    modules = "".join(f'        "//Sources/{name}:{name}Embedded",\n' for name in FIRMWARE_MODULES)
    return (
        "# GENERATED by scripts/modules.py (FIRMWARE_MODULES): edit the list there, then run `just modules`.\n\n"
        'load("//tools:embedded.bzl", "embedded_swift_firmware")\n\n'
        "# The modules the firmware imports, compiled as Embedded Swift, for its ESP-IDF build\n"
        "# (CMakeLists.txt): Modules/libModules.a, every module's .swiftmodule and architecture.cmake.\n"
        "embedded_swift_firmware(\n"
        '    name = "Modules",\n'
        f"    modules = [\n{modules}    ],\n"
        ")\n"
    )


# embedded:end
# differential:begin
def differential_package_swift():
    deps = ", ".join(f'"{d}"' for d in DIFFERENTIAL_DEPENDENCIES)
    return (
        f"// swift-tools-version: {SWIFT}\n"
        "import PackageDescription\n\n"
        "// GENERATED by scripts/modules.py (DIFFERENTIAL_DEPENDENCIES): edit the list there, then run `just modules`.\n"
        "//\n"
        "// Differential testing: this executable answers a batch of cases with the library, and\n"
        "// scripts/differential.py asks reference implementations the same questions and compares. In\n"
        "// its own package so the library never depends on Foundation's JSON coding.\n"
        "// `just diff` builds it through Bazel (Differential/BUILD.bazel); this package is the\n"
        "// `--swiftpm` fallback. See Differential/README.md.\n\n"
        "// SwiftPM names a package at a path by its directory, whatever the checkout is called.\n"
        "let library = String(#filePath.split(separator: \"/\").dropLast(2).last!)\n"
        f"let products: [Target.Dependency] = [{deps}].map {{ .product(name: $0, package: library) }}\n\n"
        "let package = Package(\n"
        f'    name: "{PROJECT}Differential",\n'
        "    platforms: [.macOS(.v15)],\n"
        '    dependencies: [.package(path: "..")],\n'
        f'    targets: [.executableTarget(name: "{PROJECT}Differential", dependencies: products)]\n'
        ")\n"
    )


def differential_build_bazel():
    dl = "".join(f'        "{bazel_label(d)}",\n' for d in DIFFERENTIAL_DEPENDENCIES)
    return (
        "# GENERATED by scripts/modules.py (DIFFERENTIAL_DEPENDENCIES): edit the list there, then run\n"
        "# `just modules`.\n\n"
        'load("//tools:swift_rules.bzl", "swift_binary")\n\n'
        "# The library side of `just diff` (scripts/differential.py builds it with --config=release).\n"
        "# `manual` keeps it out of `bazel build //...`.\n"
        "swift_binary(\n"
        f'    name = "{PROJECT}Differential",\n'
        f'    srcs = glob(["Sources/{PROJECT}Differential/**/*.swift"]),\n'
        f'    module_name = "{PROJECT}Differential",\n'
        f"    deps = [\n{dl}    ],\n"
        '    tags = ["manual"],\n'
        ")\n"
    )


# differential:end
def test_support_build_bazel():
    deps_attr = bazel_deps(TEST_SUPPORT_DEPENDENCIES)
    generated_load, generated = generated_bazel(TEST_SUPPORT)
    return (
        "# GENERATED by scripts/modules.py — edit TEST_SUPPORT_DEPENDENCIES there, then run `just modules`.\n\n"
        f"{generated_load}"
        'load("//tools:swift_rules.bzl", "swift_library")\n\n'
        f"{generated}"
        "# Shared fixtures for every test target: data and generators only, no assertion helpers.\n"
        "swift_library(\n"
        f'    name = "{TEST_SUPPORT}",\n'
        "    testonly = True,\n"
        f"    srcs = {swift_srcs(TEST_SUPPORT)},\n"
        f'    module_name = "{TEST_SUPPORT}",\n'
        f"{deps_attr}"
        '    visibility = ["//visibility:public"],\n'
        ")\n"
    )


def env_inherit_attr(name):
    """The `env_inherit` line for test target `name`'s runners (TEST_ENVIRONMENT), or nothing."""
    variables = TEST_ENVIRONMENT.get(name)
    if not variables:
        return ""
    return "    env_inherit = [" + ", ".join(f'"{v}"' for v in variables) + "],\n"


def sources_bazel():
    """The `srcs` filegroup a module's or executable's BUILD.bazel ends with, its Swift files and
    DocC pages for the tests that read them (SOURCE_READING_TESTS), or nothing when no test does. A
    compiler plugin's BUILD.bazel has one already (macro_build_bazel), of Swift files alone, since
    the plugin compiles it."""
    if not SOURCE_READING_TESTS:
        return ""
    return (
        "\n# The Swift files and DocC pages, which tests read as data (SOURCE_READING_TESTS in scripts/modules.py).\n"
        "filegroup(\n"
        '    name = "srcs",\n'
        '    srcs = glob(["**/*.swift"], exclude = ["*.docc/**"]) + glob(["*.docc/**/*.md"], allow_empty = True),\n'
        '    visibility = ["//Tests:__subpackages__"],\n'
        ")\n"
    )


def test_sources_bazel():
    """The `srcs` filegroup a test target's or the test-support module's BUILD.bazel ends with, every
    Swift file under it for the tests that read them (SOURCE_READING_TESTS), or nothing when no test
    does. Its Performance/ and Generated/ files are in the same package, so it holds them too."""
    if not SOURCE_READING_TESTS:
        return ""
    return (
        "\n# The Swift files, which tests read as data (SOURCE_READING_TESTS in scripts/modules.py).\n"
        "filegroup(\n"
        '    name = "srcs",\n'
        '    srcs = glob(["**/*.swift"]),\n'
        '    visibility = ["//Tests:__subpackages__"],\n'
        ")\n"
    )


def runfiles_attrs(name):
    """The `data` and `env` lines that hand test target `name`'s swift_test what it reads or runs: the
    executables it starts (TEST_EXECUTABLES), each found through a variable of its name, and the
    repository's own sources (SOURCE_READING_TESTS). Nothing for a target that needs neither."""
    executables = TEST_EXECUTABLES.get(name, [])
    data = [f'"//Sources/{e}"' for e in executables]
    # compilation:begin
    # With them, the modules its compile-time tests import (COMPILATION_TESTING), and for snippets
    # compiled for the iOS simulator (IOS_COMPILATION_TESTS), the target their flags name. The SDK
    # can't come this way: Bazel sets SDKROOT to the Mac's for every test, and refuses a second one.
    data += [f'":{name}Modules"'] if compilation_test(name) else []
    if name in IOS_COMPILATION_TESTS:
        return (f"    data = [{', '.join(data)}],\n"
                "    env = {\n"
                f'        "IOS_SIMULATOR_TARGET": "arm64-apple-ios{IOS_MINIMUM}-simulator",\n'
                "    },\n")
    # compilation:end
    data_attr = f"    data = [{', '.join(data)}],\n" if data else ""
    if name in SOURCE_READING_TESTS:
        data += ['"//:Package.swift"']  # swiftpm:line
        #| data += ['"//:MODULE.bazel"']  # !swiftpm:line
        data += [f'"//Sources/{source}:srcs"' for source in source_directories()]
        data += [f'"//Tests/{test}:srcs"' for test in test_directories()]
        data_attr = "    data = [\n" + "".join(f"        {label},\n" for label in data) + "    ],\n"
    env = "".join(f'        "{e}": "$(rootpath //Sources/{e})",\n' for e in executables)
    return data_attr + (f"    env = {{\n{env}    }},\n" if executables else "")


def source_directories():
    """The directories under Sources/ that hold a target of these tables: modules, compiler plugins,
    executables and the generated umbrella."""
    return [m[0] for m in MODULES + MACROS] + [e[0] for e in EXECUTABLES] + ([PROJECT] if umbrella() else [])


def test_directories():
    """The directories under Tests/ that hold a target of these tables: test targets, the simulator's
    included, and the test-support module."""
    return [t[0] for t in TEST_TARGETS] + [TEST_SUPPORT]


def test_targets_bazel(name, deps, size, srcs, tags, simulator=False, environment=None, platforms=()):
    """One test module: its library, the swift_test that `bazel test` runs, and the Xcode bundle; with
    `simulator`, the ios_unit_test that runs the same library in the simulator too (SIMULATOR_TESTS);
    for each of `platforms` (apple_simulator_platforms), its unit test and the device build of it.
    `environment` names the TEST_ENVIRONMENT entry its runners inherit, `name` by default."""
    env_attr = env_inherit_attr(environment or name)
    # `bazel test` runs in a copy of the root; Xcode has to be sent there (tools/run_from_workspace.c).
    run_from_workspace = ', "//tools:run_from_workspace"' if name in SOURCE_READING_TESTS else ""
    tags_attr = f"    tags = {tags},\n".replace("'", '"') if tags else ""
    # A live test's runner alone carries LIVE_TEST_TAGS: its library still builds with `//...`.
    test_tags = tags + (LIVE_TEST_TAGS if name in LIVE_TESTS else [])
    # compilation:begin
    # On macOS the compiler runs a macro's plugin in a sandbox of its own, which can't start inside
    # Bazel's, and swift-compilation-testing passes the compiler no flag to turn it off.
    test_tags += ["no-sandbox"] if compilation_test(name) else []
    # compilation:end
    test_tags_attr = f"    tags = {test_tags},\n".replace("'", '"') if test_tags else ""
    # SnapshotTesting finds a reference beside the test file through #filePath, which Bazel makes
    # relative to the workspace, and a test runs from its runfiles: so the references go in them.
    # A test target's fixtures (RESOURCES) are a bundle of their own, found by `Bundle.module`.
    resources = bool(RESOURCES.get(name))
    srcs += f' + [":{resources_target(name)}Accessor"]' if resources else ""
    data = (['glob(["__Snapshots__/**"], allow_empty = True)'] if SNAPSHOT_TESTING in deps else []) \
        + ([f'module_resources_data("{resources_target(name)}")'] if resources else [])
    data_attr = f"    data = {' + '.join(data)},\n" if data else ""
    compatible_attr = ('    target_compatible_with = select({\n'
                       '        # APPLE_ONLY_TESTS in scripts/modules.py: nothing to run elsewhere.\n'
                       '        "@platforms//os:macos": [],\n'
                       '        "//conditions:default": ["@platforms//:incompatible"],\n'
                       '    }),\n'
                       if name in APPLE_ONLY_TESTS else "")
    # compilation:begin
    # Snippets compiled for the iOS simulator import the modules `<name>Modules` builds for it, so the
    # test library itself needs none of them (IOS_COMPILATION_TESTS).
    compatible_attr = compatible_attr or ios_compilation_compatible_attr(name)
    library_deps = [COMPILATION_TESTING] if name in IOS_COMPILATION_TESTS else deps
    # compilation:end
    return (
        "swift_library(\n"
        f'    name = "{name}Library",\n'
        "    testonly = True,\n"
        "    # Tests are found through metadata the linker would otherwise drop, since nothing\n"
        "    # references them by name.\n"
        "    alwayslink = True,\n"
        f"    srcs = {srcs},\n"
        f"{data_attr}"
        f'    module_name = "{name}",\n'
        f"{copts_attr(name)}"
        f"{tags_attr}"
        f"{ios_compilation_compatible_attr(name)}"  # compilation:line
        "    # Read by //:package_swift_test, which checks Package.swift against the Bazel graph.\n"  # swiftpm:line
        '    visibility = ["//:__pkg__"],\n'  # swiftpm:line
        f"{bazel_deps(deps, testing=True)}"  # !compilation:line
        #| f"{bazel_deps(library_deps, testing=True)}"  # compilation:line
        ")\n\n"
        f"{compilation_modules_bazel(name, deps)}"  # compilation:line
        "# `bazel test` / `just test`: a standalone executable, fast to start and run in Bazel's sandbox.\n"
        "swift_test(\n"
        f'    name = "{name}",\n'
        f"{env_attr}"
        f"{runfiles_attrs(name)}"
        f'    size = "{size}",\n'
        f"{test_tags_attr}"
        f"{compatible_attr}"
        f'    deps = [":{name}Library"],\n'
        ")\n\n"
        "# The generated Xcode project: a real .xctest bundle (an MH_BUNDLE), which is what Xcode's test\n"
        "# runner loads. `manual` keeps it out of `bazel test //...`; it runs through xcodebuild, so it\n"
        "# is only for Xcode. XCTest refuses exit tests in a sandboxed host, hence `no-sandbox`. The\n"
        "# runner leaves the result bundle as one archive, tests.xcresult.zip (tools/BUILD.bazel).\n"
        "macos_unit_test(\n"
        f'    name = "{name}Bundle",\n'
        f'    bundle_name = "{name}",\n'
        '    runner = "//tools:macos_test_runner",\n'
        f'    size = "{size}",\n'
        f'    minimum_os_version = "{MACOS_MINIMUM}",\n'
        '    tags = ["manual", "no-sandbox"],\n'
        "    # Visible so `//:xcodeproj` can name it as a top-level target.\n"
        '    visibility = ["//visibility:public"],\n'
        f'    deps = [":{name}Library"{run_from_workspace}],\n'
        ")\n"
    ) + (simulator_half_bazel(name, deps, srcs, tags, env_attr) if simulator else "") \
        + "".join(platform_half_bazel(name, deps, srcs, tags, env_attr, platform) for platform in platforms)


# The snapshot package, whose tests only the Mac runs.
SNAPSHOT_TESTING = "swift-snapshot-testing/SnapshotTesting"


def simulator_deps(deps):
    """A test target's `deps` for its simulator halves: all but SnapshotTesting. Snapshot tests are the
    Mac's (`#if os(macOS)`), so no simulator test uses it, and its 1.19.7 doesn't build for visionOS
    (Sources/SnapshotTesting/AssertSnapshot.swift:646 names `Image`, which Common/Internal.swift
    declares for macOS, iOS, tvOS and watchOS alone)."""
    return [d for d in deps if d != SNAPSHOT_TESTING]


def platform_half_bazel(name, deps, srcs, tags, env_attr, platform):
    """The same tests as test target `name`'s library, built for `platform`, one of
    apple_simulator_platforms (WATCH_SIMULATOR_TESTS, TVOS_SIMULATOR_TESTS, VISIONOS_SIMULATOR_TESTS):
    a library of their own, with its fixtures' bundle (RESOURCES) as the iOS simulator half's; the
    unit test that runs it in the simulator; and the build of that bundle for devices."""
    bazel_name, stem, _, minimum, os_name = platform
    minimum = SIMULATOR_TEST_MINIMUMS.get(name, {}).get(bazel_name, minimum)
    table_name = apple_simulator_table_name(bazel_name)
    hosted = name in HOSTED_SIMULATOR_TESTS
    # A hosted bundle needs a provisioning profile to build for a device, so the device build links
    # this hostless copy instead.
    device_bundle = (
        f"\n# The bundle without its host, which only the device build below builds: a hosted bundle needs a\n"
        "# provisioning profile to build for a device. `manual`, so nothing else builds it.\n"
        f"{bazel_name}_unit_test(\n"
        f'    name = "{name}{stem}DeviceBundle",\n'
        f'    minimum_os_version = "{minimum}",\n'
        '    tags = ["manual"],\n'
        f'    target_compatible_with = ["@platforms//os:{bazel_name}"],\n'
        f'    deps = [":{name}{stem}Library"],\n'
        ")\n"
    ) if hosted else ""
    tags_attr = f"    tags = {tags},\n".replace("'", '"') if tags else ""
    data_attr = '    data = module_resources_data("Resources"),\n' if RESOURCES.get(name) else ""
    return (
        f"\n# The same tests on {os_name} ({table_name} in scripts/modules.py), where the code under\n"
        f"# `#if os({os_name})` compiles. {os_name} only, so `bazel build //...` builds it through the tests\n"
        "# below alone.\n"
        "swift_library(\n"
        f'    name = "{name}{stem}Library",\n'
        "    testonly = True,\n"
        "    alwayslink = True,\n"
        f"    srcs = {srcs},\n"
        f"{data_attr}"
        f'    module_name = "{name}",\n'
        f"{copts_attr(name)}"
        f"{tags_attr}"
        f'    target_compatible_with = ["@platforms//os:{bazel_name}"],\n'
        f"{bazel_deps(simulator_deps(deps), testing=True, ios=True)}"
        ")\n\n"
        + (f"# A bundle in the {os_name} simulator, inside tools/{bazel_name}'s host app (HOSTED_SIMULATOR_TESTS),\n"
           f"# run by tools/{bazel_name}'s runner: rules_apple's own {os_name} runner only fails.\n"
           if hosted else
           f"# A hostless bundle in the {os_name} simulator, run by tools/{bazel_name}'s runner: rules_apple's own\n"
           f"# {os_name} runner only fails.\n")
        + f"# `{SIMULATOR_TEST_TAG}` runs one simulator test at a time (.bazelrc). PRODUCT_MODULE_NAME is the\n"
        "# runner's, not the tests': the module a --test_filter's Swift Testing suites are matched against.\n"
        f"{bazel_name}_unit_test(\n"
        f'    name = "{name}{stem}Simulator",\n'
        f'    env = {{"PRODUCT_MODULE_NAME": "{name}", {SERIAL_SUITES_ENV}}},\n'
        # The runner hands the simulator only the variables listed here, as rules_apple's does.
        f"{env_attr}"
        f'    size = "{TEST_SIZES.get(name, "medium")}",\n'
        f'    minimum_os_version = "{minimum}",\n'
        f'    runner = "//tools/{bazel_name}:runner",\n'
        "    tags = [\n" + "".join(f'        "{t}",\n' for t in tags + [SIMULATOR_TEST_TAG]) + "    ],\n"
        + (f'    test_host = "//tools/{bazel_name}:test_host",\n' if hosted else "")
        + "    # The simulator is the Mac's alone, so elsewhere `bazel test //...` skips the bundle.\n"
        f"    # {os_name} is the device build's, which builds it for the device below.\n"
        "    target_compatible_with = select({\n"
        '        "@platforms//os:macos": [],\n'
        f'        "@platforms//os:{bazel_name}": [],\n'
        '        "//conditions:default": ["@platforms//:incompatible"],\n'
        "    }),\n"
        f'    deps = [":{name}{stem}Library"],\n'
        ")\n"
        f"{device_bundle}\n"
        f"# The same bundle built and linked for {os_name} devices, which no simulator runs: the build is the\n"
        "# test.\n"
        "apple_device_build_test(\n"
        f'    name = "{name}{stem}Device",\n'
        '    size = "small",\n'
        f'    platform = "{bazel_name}",\n'
        f"{tags_attr}"
        "    # The device SDK is the Mac's alone.\n"
        "    target_compatible_with = select({\n"
        '        "@platforms//os:macos": [],\n'
        '        "//conditions:default": ["@platforms//:incompatible"],\n'
        "    }),\n"
        f'    targets = [":{name}{stem}{"DeviceBundle" if hosted else "Simulator"}"],\n'
        ")\n"
    )


def simulator_half_bazel(name, deps, srcs, tags, env_attr):
    """The same tests as test target `name`'s library, built for iOS and run in the simulator as well
    (SIMULATOR_TESTS): a library of their own, without the Mac's snapshot references, which
    rules_apple would flatten into the bundle as resources, but with its fixtures' bundle (RESOURCES),
    which it nests; and the ios_unit_test."""
    tags_attr = f"    tags = {tags},\n".replace("'", '"') if tags else ""
    data_attr = '    data = module_resources_data("Resources"),\n' if RESOURCES.get(name) else ""
    return (
        "\n# The same tests in the iOS simulator (SIMULATOR_TESTS in scripts/modules.py), where the code\n"
        "# under `#if canImport(UIKit)` compiles. iOS only, so `bazel build //...` builds it through the\n"
        "# bundle below alone.\n"
        "swift_library(\n"
        f'    name = "{name}SimulatorLibrary",\n'
        "    testonly = True,\n"
        "    alwayslink = True,\n"
        f"    srcs = {srcs},\n"
        f"{data_attr}"
        f'    module_name = "{name}",\n'
        f"{copts_attr(name)}"
        f"{tags_attr}"
        '    target_compatible_with = ["@platforms//os:ios"],\n'
        f"{bazel_deps(simulator_deps(deps), testing=True, ios=True)}"
        ")\n\n"
        # tools/test_host:runner (tools/apple_simulator's rule) uninstalls the host before each run,
        # as the UI tests' runner does the app (tools/ui_test), so a change to the host runs too.
        "# Run inside the test host (tools/test_host), which gives windows a scene, by its runner, which\n"
        "# filters Swift Testing's tests too. PRODUCT_MODULE_NAME is the runner's, not the tests': the\n"
        f"# module a --test_filter's suites are matched against. `{SIMULATOR_TEST_TAG}` runs one simulator test\n"
        "# at a time (.bazelrc).\n"
        "ios_unit_test(\n"
        f'    name = "{name}Simulator",\n'
        f'    env = {{"PRODUCT_MODULE_NAME": "{name}", {SERIAL_SUITES_ENV}}},\n'
        # The runner hands the simulator only the variables listed here, as rules_apple's does.
        f"{env_attr}"
        f'    size = "{TEST_SIZES.get(name, "medium")}",\n'
        f'    minimum_os_version = "{IOS_MINIMUM}",\n'
        '    runner = "//tools/test_host:runner",\n'
        "    tags = [\n" + "".join(f'        "{t}",\n' for t in tags + [SIMULATOR_TEST_TAG]) + "    ],\n"
        "    # The simulator is the Mac's alone, so elsewhere `bazel test //...` skips the bundle.\n"
        "    target_compatible_with = select({\n"
        '        "@platforms//os:macos": [],\n'
        '        "//conditions:default": ["@platforms//:incompatible"],\n'
        "    }),\n"
        '    test_host = "//tools/test_host",\n'
        '    visibility = ["//visibility:public"],\n'
        f'    deps = [":{name}SimulatorLibrary"],\n'
        ")\n"
    )


def simulator_test_build_bazel(name, deps, size):
    """A test module run in the iOS simulator: its library, its snapshot references, its fixtures
    (RESOURCES) and the ios_unit_test."""
    resources_load, srcs_attr, _, resources = resources_bazel(name)
    generated_load, generated = generated_bazel(name)
    data_attr = ('    data = [":Snapshots"] + module_resources_data("Resources"),\n' if resources
                 else '    data = [":Snapshots"],\n')
    return (
        "# GENERATED by scripts/modules.py — edit the table there, then run `just modules`.\n\n"
        'load("@rules_apple//apple:ios.bzl", "ios_unit_test")\n'
        'load("@rules_apple//apple:resources.bzl", "apple_resource_bundle")\n'
        f"{generated_load}"
        f"{resources_load}"
        'load("//tools:swift_rules.bzl", "swift_library")\n\n'
        f"{generated}"
        "# The tests, run in the iOS simulator: the target depends on an iOS module (IOS_MODULES in\n"
        f"# scripts/modules.py). Tagged `{RELEASE_EXCLUDED_TAG}`, like every target but the speed-reliant ones.\n"
        "swift_library(\n"
        f'    name = "{name}Library",\n'
        "    testonly = True,\n"
        f"{srcs_attr}"
        f"{data_attr}"
        f'    module_name = "{name}",\n'
        f"{copts_attr(name)}"
        f'    tags = ["{RELEASE_EXCLUDED_TAG}"],\n'
        '    target_compatible_with = ["@platforms//os:ios"],\n'
        f"{bazel_deps(deps)}"
        ")\n\n"
        "# The snapshot references under __Snapshots__, which the tests read from their bundle\n"
        "# (tools/snapshots; `just record-snapshots` rewrites them).\n"
        "apple_resource_bundle(\n"
        '    name = "Snapshots",\n'
        "    testonly = True,\n"
        '    structured_resources = glob(["__Snapshots__/**"], allow_empty = True),\n'
        f'    tags = ["{RELEASE_EXCLUDED_TAG}"],\n'
        ")\n\n"
        # tools/test_host:runner, with no uninstall: simulator_half_bazel says why.
        "# `bazel test` and the generated Xcode project both run this bundle in the simulator, inside the\n"
        "# test host (tools/test_host), which gives windows a scene; `bazel test` through its runner, which\n"
        "# filters Swift Testing's tests too.\n"
        f"# `{SIMULATOR_TEST_TAG}` runs one simulator test at a time (.bazelrc).\n"
        "ios_unit_test(\n"
        f'    name = "{name}",\n'
        # On one line and straight after the name, where scripts/mutate.py's pattern expects it.
        f"    env = {{{SERIAL_SUITES_ENV}}},\n"
        f"{env_inherit_attr(name)}"
        f'    size = "{size}",\n'
        f'    minimum_os_version = "{IOS_MINIMUM}",\n'
        '    runner = "//tools/test_host:runner",\n'
        f'    tags = [\n        "{RELEASE_EXCLUDED_TAG}",\n        "{SIMULATOR_TEST_TAG}",\n    ],\n'
        "    # The simulator is the Mac's alone, so elsewhere `bazel test //...` skips the bundle.\n"
        "    target_compatible_with = select({\n"
        '        "@platforms//os:macos": [],\n'
        '        "//conditions:default": ["@platforms//:incompatible"],\n'
        "    }),\n"
        '    test_host = "//tools/test_host",\n'
        '    visibility = ["//visibility:public"],\n'
        f'    deps = [":{name}Library"],\n'
        ")\n"
        f"{resources}"
    )


def test_build_bazel(name, deps):
    size = TEST_SIZES.get(name, "small")
    if simulator_only(name):
        # Booting a simulator takes much of a minute on its own.
        return simulator_test_build_bazel(name, deps, TEST_SIZES.get(name, "medium"))
    simulator = name in SIMULATOR_TESTS
    platforms = [platform for platform in apple_simulator_platforms() if name in platform[2]]
    resources_load, _, _, resources = resources_bazel(name)
    performance_load, _, _, performance_resources = resources_bazel(performance_target(name)) if name in PERFORMANCE_TESTS else ("", "", "", "")
    resources_load = resources_load or performance_load
    generated_load, generated = generated_bazel(name)
    header = (
        "# GENERATED by scripts/modules.py — edit the table there, then run `just modules`.\n\n"
        + ('load("@rules_apple//apple:ios.bzl", "ios_unit_test")\n' if simulator else "")
        + 'load("@rules_apple//apple:macos.bzl", "macos_unit_test")\n'
        + "".join(f'load("@rules_apple//apple:{p[0]}.bzl", "{p[0]}_unit_test")\n' for p in sorted(platforms))
        + generated_load
        + resources_load
        + ('load("//tools:compilation_testing.bzl", "swift_compilation_testing_modules")\n' if compilation_test(name) else "")  # compilation:line
        + 'load("//tools:swift_rules.bzl", "swift_library", "swift_test")\n'
        + ('load("//tools/apple_simulator:device_build_test.bzl", "apple_device_build_test")\n' if platforms else "")
        + "\n"
        + generated
    )
    excluded_note = (
        f"Tagged `{RELEASE_EXCLUDED_TAG}`: none of these relies on speed, so\n"
        "# `--config=release` neither builds nor runs them (.bazelrc).\n"
    )
    header += "".join(macro_library_bazel(d) for d in deps if is_macro(d))
    if name not in PERFORMANCE_TESTS:
        return (header + "# The tests, built once and linked into two runners.\n# " + excluded_note
                + test_targets_bazel(name, deps, size, swift_srcs(name), [RELEASE_EXCLUDED_TAG], simulator, platforms=platforms)
                + resources)
    return (
        header
        + "# The tests, built once and linked into two runners; the speed-reliant ones, in Performance/, are\n"
        + f"# {performance_target(name)} below. " + excluded_note
        + test_targets_bazel(name, deps, size, 'glob(["**/*.swift"], exclude = ["Performance/**"])', [RELEASE_EXCLUDED_TAG], simulator,
                             platforms=platforms)
        + "\n# The speed-reliant tests (PERFORMANCE_TESTS in scripts/modules.py): debug and `--config=release`\n"
        + "# both run them.\n"
        + test_targets_bazel(performance_target(name), deps, PERFORMANCE_TEST_SIZE, 'glob(["Performance/**/*.swift"])', [],
                             environment=name)
        + resources
        + performance_resources
    )


def performance_tests_bzl():
    packages = "".join(f'    "Tests/{name}",\n' for name in PERFORMANCE_TESTS)
    return (
        '"""GENERATED by scripts/modules.py (PERFORMANCE_TESTS) — edit the list there, then run `just modules`."""\n\n'
        "# The test packages that also hold a speed-reliant target, `<Name>PerformanceTests` built from\n"
        "# Performance/, which the root BUILD.bazel cannot find from the directory layout alone.\n"
        f"PERFORMANCE_TEST_PACKAGES = [\n{packages}]\n"
    )


def live_tests_bzl():
    packages = "".join(f'    "Tests/{name}",\n' for name in LIVE_TESTS)
    return (
        '"""GENERATED by scripts/modules.py (LIVE_TESTS) — edit the list there, then run `just modules`."""\n\n'
        "# The test packages that reach a live service, which Package.swift leaves out: the root\n"  # swiftpm:line
        "# BUILD.bazel leaves them out of //:package_swift_test and the Xcode project's \"All tests\" scheme.\n"  # swiftpm:line
        #| "# The test packages that reach a live service: the root BUILD.bazel leaves them out of the\n"  # !swiftpm:line
        #| "# Xcode project's \"All tests\" scheme.\n"  # !swiftpm:line
        f"LIVE_TEST_PACKAGES = [\n{packages}]\n"
    )


# compilation:begin
def compilation_tests_bzl():
    packages = "".join(f'    "Tests/{name}",\n' for name in IOS_COMPILATION_TESTS)
    return (
        '"""GENERATED by scripts/modules.py (IOS_COMPILATION_TESTS) — edit the list there, then run `just modules`."""\n\n'
        "# The test packages whose compile-time tests compile for the iOS simulator, which Package.swift\n"
        "# leaves out: the root BUILD.bazel leaves them out of //:package_swift_test.\n"
        f"IOS_COMPILATION_TEST_PACKAGES = [\n{packages}]\n"
    )


# compilation:end
def executables_bzl():
    packages = "".join(f'    "Sources/{e[0]}",\n' for e in EXECUTABLES)
    return (
        '"""GENERATED by scripts/modules.py (EXECUTABLES) — edit the table there, then run `just modules`."""\n\n'
        "# The source packages that hold a swift_binary rather than a library: the root BUILD.bazel\n"
        "# leaves them out of the docs and launches them from the Xcode project.\n"
        f"EXECUTABLE_PACKAGES = [\n{packages}]\n"
    )


def examples_bzl():
    packages = "".join(f'    "Sources/{name}",\n' for name in EXAMPLE_MODULES)
    return (
        '"""GENERATED by scripts/modules.py (EXAMPLE_MODULES) — edit the table there, then run `just modules`."""\n\n'
        "# The source packages of example modules, which have no DocC archive: the root BUILD.bazel\n"
        "# leaves them out of the docs.\n"
        f"EXAMPLE_PACKAGES = [\n{packages}]\n"
    )


# simulator:begin
#| def ios_bzl():
#|     modules = "".join(f'    "Sources/{name}",\n' for name in IOS_MODULES)
#|     tests = "".join(f'    "Tests/{name}",\n' for name, _ in TEST_TARGETS if simulator_only(name))
#|     return (
#|         '"""GENERATED by scripts/modules.py (IOS_MODULES) — edit the table there, then run `just modules`."""\n\n'
#|         "# The source packages only iOS builds, which the docs and //:package_swift_test leave out.\n"  # swiftpm:line
#|         "# The source packages only iOS builds, which the docs leave out.\n"  # !swiftpm:line
#|         f"IOS_PACKAGES = [\n{modules}]\n\n"
#|         "# The test packages run in the simulator: each holds one ios_unit_test, named after the package,\n"
#|         "# which Xcode runs too, and Package.swift leaves out.\n"  # swiftpm:line
#|         "# which Xcode runs too.\n"  # !swiftpm:line
#|         f"SIMULATOR_TEST_PACKAGES = [\n{tests}]\n"
#|     )
#|
#|
# simulator:end
# benchmarks:begin
def library_directories():
    """Every non-test target directory the root Package.swift declares."""
    directories = [f"Sources/{m[0]}" for m in package_modules()] + [f"Sources/{e[0]}" for e in EXECUTABLES] + [f"Sources/{name}" for name in macro_names()]
    directories += [f"Plugins/{p[0]}" for p in PLUGINS]
    if umbrella():
        directories.append(f"Sources/{PROJECT}")
    return sorted(directories + [f"Tests/{TEST_SUPPORT}"])


def benchmarks_package_swift():
    url, version = BENCHMARK_PACKAGE
    targets = "".join(
        "        .executableTarget(\n"
        f'            name: "{name}",\n'
        "            dependencies: [\n"
        '                .product(name: "Benchmark", package: "benchmark"),\n'
        + "".join(f'                .product(name: "{d}", package: "{PROJECT}"),\n' for d in deps)
        + "            ],\n"
        f'            path: "Benchmarks/{name}",\n'
        '            plugins: [.plugin(name: "BenchmarkPlugin", package: "benchmark")]\n'
        "        ),\n"
        for name, deps in BENCHMARKS
    )
    return (
        f"// swift-tools-version: {SWIFT}\n"
        "import PackageDescription\n\n"
        "// GENERATED by scripts/modules.py from BENCHMARKS: edit the table there, then run `just modules`.\n"
        "// Benchmarks live in their own package so the library and its tests never depend on the\n"
        "// benchmark framework. Run them with `just bench`; see Benchmarks/README.md.\n\n"
        "let package = Package(\n"
        f'    name: "{PROJECT}Benchmarks",\n'
        "    platforms: [.macOS(.v15)],\n"
        "    dependencies: [\n"
        "        // Named, so the identity does not depend on the checkout directory's name.\n"
        f'        .package(name: "{PROJECT}", path: ".."),\n'
        f'        .package(url: "{url}", from: "{version}"),\n'
        "    ],\n"
        f"    targets: [\n{targets}    ]\n"
        ")\n"
    )


def benchmarks_build_bazel():
    directories = "".join(f'    "{d}",\n' for d in library_directories())
    benchmarks = "".join(f'    "{name}",\n' for name, _ in BENCHMARKS)
    targets = "".join(
        "\nsimulated_benchmark(\n"
        f'    name = "{name}",\n'
        f'    srcs = glob(["Benchmarks/{name}/**"]),\n'
        "    modules = [\n"
        + "".join(f'        "{bazel_label(d)}",\n' for d in deps)
        + "    ],\n"
        "    manifests = MANIFESTS,\n"
        "    library_directories = LIBRARY_DIRECTORIES,\n"
        "    benchmarks = BENCHMARKS,\n"
        f'    project = "{PROJECT.lower()}",\n'
        '    harness = ".harness/bin/benchmark-harness",\n'
        "    # Empty until `just bench-simulated` copies the harness in; `bazel test //...` loads this anyway.\n"
        '    harness_files = glob([".harness/bin/*.bundle/**"], allow_empty = True),\n'
        '    stamp = ".harness/stamp",\n'
        "    # `manual`: measuring starts a VM, so `bazel build //...` leaves these out.\n"
        '    tags = ["manual"],\n'
        ")\n"
        for name, deps in BENCHMARKS
    )
    return (
        "# GENERATED by scripts/modules.py from BENCHMARKS: edit the table there, then run `just modules`.\n"
        "#\n"
        "# Each benchmark target's simulated counts, as a cached Bazel output (tools/benchmarks.bzl).\n"
        "# `just bench-simulated` writes .harness/ and builds these; nothing else should.\n\n"
        'load("//tools:benchmarks.bzl", "simulated_benchmark")\n\n'
        '# The root manifest, this package\'s manifest and its pins (which cover the whole graph).\n'
        'MANIFESTS = [\n    "//:Package.swift",\n    "Package.swift",\n    "Package.resolved",\n]\n\n'
        "# Every target directory SwiftPM needs to load the root manifest.\n"
        f"LIBRARY_DIRECTORIES = [\n{directories}]\n\n"
        "# Every benchmark target, each of which SwiftPM needs to load this package's manifest.\n"
        f"BENCHMARKS = [\n{benchmarks}]\n"
        + targets
    )


# benchmarks:end
def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def main():
    duplicates = duplicate_definitions()
    if duplicates:
        sys.exit(f"scripts/modules.py defines {', '.join(duplicates)} more than once (a template update "
                 "can merge a second copy in); keep one, holding this project's rows, and delete the other")
    check()
    # Before the record is rewritten: it names the versions the sites hold now.
    #| replace_swift(ROOT, recorded_swift(ROOT) or (SWIFT, SWIFT_TOOLCHAIN), (SWIFT, SWIFT_TOOLCHAIN))  # !wasi:line
    # wasi:begin
    for path in replace_swift(ROOT, recorded_swift(ROOT) or (SWIFT, SWIFT_TOOLCHAIN), (SWIFT, SWIFT_TOOLCHAIN)):
        if not path.endswith(".yml"):
            continue
        with open(path) as file:
            if "WASM_SDK_SHA256" in file.read():
                # A checksum can't be derived from the version; swift.org publishes it with the SDK.
                print(f"{os.path.relpath(path, ROOT)}: WASM_SDK_URL now names Swift {SWIFT_TOOLCHAIN}'s WebAssembly SDK; "
                      "set WASM_SDK_SHA256 to its checksum (swift.org's install page lists it)", file=sys.stderr)
    # wasi:end
    write(os.path.join(ROOT, "tools", "swift_version.bzl"), swift_version_bzl())
    for name, _, description, deps in MODULES:
        d = os.path.join(ROOT, "Sources", name)
        write(os.path.join(d, "BUILD.bazel"), build_bazel(name, description, deps) + sources_bazel())
        # SwiftPM and Bazel both reject a module with no sources. Until a module has real
        # sources, it carries a file holding only its description.
        if not any(fn.endswith(".swift") for _, _, fns in os.walk(d) for fn in fns):
            write(os.path.join(d, f"{name}.swift"), f"// {name}: {description}\n")
    for name, deps in TEST_TARGETS:
        d = os.path.join(ROOT, "Tests", name)
        write(os.path.join(d, "BUILD.bazel"), test_build_bazel(name, deps) + test_sources_bazel())
        # SwiftPM rejects a target with no sources, and one left out of PERFORMANCE_TESTS would be
        # compiled into the module's own target, which release skips.
        performance = os.path.join(d, "Performance")
        has_performance = any(fn.endswith(".swift") for _, _, fns in os.walk(performance) for fn in fns)
        assert has_performance == (name in PERFORMANCE_TESTS), \
            f"{name}: Performance/ holds Swift sources exactly when the target is in PERFORMANCE_TESTS"
    for name, description, deps in EXECUTABLES:
        d = os.path.join(ROOT, "Sources", name)
        write(os.path.join(d, "BUILD.bazel"), executable_build_bazel(name, description, deps) + sources_bazel())
    for name, _, description, deps in MACROS:
        write(os.path.join(ROOT, "Sources", name, "BUILD.bazel"), macro_build_bazel(name, description, deps))
    write(os.path.join(ROOT, "Tests", TEST_SUPPORT, "BUILD.bazel"), test_support_build_bazel() + test_sources_bazel())
    write(os.path.join(ROOT, "tools", "executables.bzl"), executables_bzl())
    write(os.path.join(ROOT, "tools", "examples.bzl"), examples_bzl())
    write(os.path.join(ROOT, "tools", "macros.bzl"), macros_bzl())
    write(os.path.join(ROOT, "tools", "performance_tests.bzl"), performance_tests_bzl())
    write(os.path.join(ROOT, "tools", "live_tests.bzl"), live_tests_bzl())
    #| write(os.path.join(ROOT, "tools", "compilation_tests.bzl"), compilation_tests_bzl())  # compilation:line
    names = [m[0] for m in umbrella_modules()]
    if umbrella():
        directory = os.path.join(ROOT, "Sources", PROJECT)
        write(os.path.join(directory, "BUILD.bazel"), build_bazel(PROJECT, f"Umbrella: `import {PROJECT}` imports every module.", names,
                                                             # The landing catalog may link a module left out of the umbrella.
                                                             linked=NON_UMBRELLA_MODULES) + sources_bazel())
        write(os.path.join(directory, f"{PROJECT}.swift"),
              f"// GENERATED by scripts/modules.py.\n//\n// Umbrella: `import {PROJECT}` imports every module.\n\n"
              + "".join(umbrella_import(n) for n in names))
    write(os.path.join(ROOT, "swift", "Package.swift"), dependency_manifest())
    #| write(os.path.join(ROOT, "tools", "ios.bzl"), ios_bzl())  # simulator:line
    #| write(os.path.join(ROOT, "Firmware", "BUILD.bazel"), firmware_build_bazel())  # embedded:line
    write(os.path.join(ROOT, "Differential", "BUILD.bazel"), differential_build_bazel())  # differential:line
    write(os.path.join(ROOT, "Differential", "Package.swift"), differential_package_swift())  # differential:line
    write(os.path.join(ROOT, "Benchmarks", "Package.swift"), benchmarks_package_swift())  # benchmarks:line
    write(os.path.join(ROOT, "Benchmarks", "BUILD.bazel"), benchmarks_build_bazel())  # benchmarks:line
    # Written last: which files each target must exclude depends on the BUILD files above.  # swiftpm:line
    write(os.path.join(ROOT, "Package.swift"), package_swift())  # swiftpm:line


if __name__ == "__main__":
    main()
