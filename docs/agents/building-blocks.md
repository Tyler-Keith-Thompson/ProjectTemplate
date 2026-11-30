# Building blocks

The owner's own libraries come first under "Don't reinvent the wheel" (House rules). Use one before
you write a graph, a container or an operator chain by hand, and before you add a third-party package
that does the same job. To add one, put a row in `PACKAGES` (`scripts/modules.py`) under its identity,
which is the repository's name in lowercase (`swiftprng`). Then list a product among a module's
dependencies as `"<identity>/<Product>"` (`"swiftprng/Generators"`), spelled as in the table below.

## Finding them

`just building-blocks` lists them from GitHub as they are now (it needs `gh`, signed in). Run it
before you hand-write something general: the table below is the snapshot the template last
committed, so a library newer than it appears only there. A library is any repository of the
owner's, not a fork and not archived, that the template made as a library (its `.template.json`
says `"type": "library"`), so a new one shows up as soon as its repository exists. `INCLUDED` and
`EXCLUDED` in `scripts/building_blocks.py` adjust that by repository name: a library the template
didn't make, and a stamped project that isn't for reuse. The owner's apps, servers and
experiments aren't libraries, so they never appear.

Status says what you can depend on. A 1.x library takes minor releases without API breaks, so its
`PACKAGES` row is a bare version. A 0.x library may break its API in any minor release, so its row
is `minor:<version>` (`check()` refuses a bare one). Most are 0.x and still growing: read the
library's backlog before you hand-write something it plans. A private repository is out of reach
for a public project, because SwiftPM resolves dependencies without the owner's credentials. Only a
private project can depend on one.

## Notes

- SwiftPRNG: every seeded test, and any program whose randomness must replay, draws from it. Never
  hand-write a generator. `Xoroshiro128Plus(seed:)` gives the same numbers as a hand-written
  `SeededRandomNumberGenerator` (xoroshiro128+ seeded by SplitMix64), so replacing one changes no
  pinned value.
- DependencyInjection: any seam a test needs to replace (clocks, network, storage). Tests wrap
  their body in `withTestContainer { }` and register doubles there.
- DebugDrawer: any debug-only tool an app needs (a switch, a fake response, a state dump) is a <!-- swiftui:line -->
  plugin installed from the composition root, never a one-off debug screen or gesture. <!-- swiftui:line -->

## The libraries

| Library | What it is | Products | Status |
|---|---|---|---|
| [Afluent](https://github.com/Tyler-Keith-Thompson/Afluent) | Afluent is a Swift library that lives between swift-async-algorithms and foundation, adding reactive operators to async/await and AsyncSequence. The goal of Afluent is to provide a reactive friendly operator style API to enhance Apple's offerings. | `afluent/Afluent`, `afluent/AfluentTesting` | 1.x |
| [BenchmarkHarness](https://github.com/Tyler-Keith-Thompson/BenchmarkHarness) | `benchmark-harness` gives your ordo-one/benchmark benchmarks numbers that don't move when the machine is busy: it counts the work each iteration does (instructions, cache misses, mispredicted branches) in a simulation instead of timing it, and writes the counts as an ordinary ordo-one baseline. | `benchmarkharness/BenchmarkHarness`, `benchmarkharness/Callgrind`, `benchmarkharness/BenchmarkBaselines`, `benchmarkharness/BenchmarkCommands`, `benchmarkharness/SimulatedMetrics` | 0.x |
| [DebugDrawer](https://github.com/Tyler-Keith-Thompson/DebugDrawer) | A plugin-based debug drawer for SwiftUI apps on macOS and iOS: a slide-in panel of debugging tools, each its own library, so an app links only the tools it wants. Every entry point compiles to a no-op outside `DEBUG`, so builds that ship to end users carry none of it. | `debugdrawer/DebugDrawer`, `debugdrawer/DebugDrawerReceiver`, `debugdrawer/DebugDrawerTweaks`, `debugdrawer/DebugDrawerAnalytics`, `debugdrawer/DebugDrawerLocalization` and 44 more | 0.x |
| [DependencyInjection](https://github.com/Tyler-Keith-Thompson/DependencyInjection) | Dependency injection for Swift 6. Factories can be sync or async, throwing or not; macros inject them into properties; and each test gets its own container, so tests that run in parallel never see each other's test doubles. | `dependencyinjection/DependencyInjection` | 1.x |
| [DistributedAppLifecycle](https://github.com/Tyler-Keith-Thompson/DistributedAppLifecycle) | DistributedAppLifecycle lets each module of an app take part in the app's lifecycle without the app knowing about it. A feature module marks its own delegate with `@DistributedAppDelegate` and writes the lifecycle methods it needs. | `distributedapplifecycle/DistributedAppLifecycle`, `distributedapplifecycle/LifecycleKinds`, `distributedapplifecycle/LifecycleListeners`, `distributedapplifecycle/ProcessListeners`, `distributedapplifecycle/AndroidListeners` and 1 more | 0.x |
| [ECS](https://github.com/Tyler-Keith-Thompson/ECS) | An entity component system for Swift, for games, simulations and anything else that updates many similar things each step. | `ecs/ECS`, `ecs/WorldModule`, `ecs/Systems`, `ecs/SimulationModule` | 0.x |
| [Either](https://github.com/Tyler-Keith-Thompson/Either) | Either gives Swift one generic enum, `Either<Left, Right>`, whose value is one of two types: `left(Left)` or `right(Right)`. Use it where code handles two kinds of value in one place: two response shapes, two kinds of error, a view that shows one of two things. | `either/Either`, `either/EitherModule`, `either/EitherUI`, `either/EitherCombine` | 0.x |
| [ExperimentationService](https://github.com/Tyler-Keith-Thompson/ExperimentationService) | A vendor-agnostic experimentation service for Swift: feature flags, A/B tests and experiments behind one typed API, on Apple platforms and Linux. | `experimentationservice/ExperimentationService`, `experimentationservice/FeatureFlags`, `experimentationservice/FeatureFlagsTesting`, `experimentationservice/FeatureFlagsDebugDrawer` | 0.x |
| [GlobalStateManagement](https://github.com/Tyler-Keith-Thompson/GlobalStateManagement) | GlobalStateManagement is a global state library in the spirit of SwiftUI's environment. You declare a value by key, read it from anywhere and observe it as it changes, and only the code that owns a value writes it. | `globalstatemanagement/GlobalStateManagement`, `globalstatemanagement/GlobalState`, `globalstatemanagement/GreetingsUI` | 0.x, private |
| [Grafluent](https://github.com/Tyler-Keith-Thompson/Grafluent) | Grafluent is a generic graph library for Swift. It provides graph representations as value types, graph classes that enforce their invariants, and a broad set of graph algorithms, from shortest paths and connectivity to flows, matching, isomorphism and layout. | `grafluent/Grafluent`, `grafluent/GraphProtocols`, `grafluent/Walks`, `grafluent/Semirings`, `grafluent/PriorityQueueModule` and 45 more | 0.x |
| [GrafluentCollections](https://github.com/Tyler-Keith-Thompson/GrafluentCollections) | GrafluentCollections is a library of graph-shaped collections for Swift: balanced search trees, tries, suffix structures, decision diagrams and the other data structures whose shape is a tree or a graph. | `grafluentcollections/GrafluentCollections`, `grafluentcollections/CollectionErrors`, `grafluentcollections/BinarySearchTrees`, `grafluentcollections/BTrees`, `grafluentcollections/SkipLists` and 8 more | 0.x |
| [GraphQLService](https://github.com/Tyler-Keith-Thompson/GraphQLService) | A GraphQL client for apps on Apple platforms, built on Apollo iOS. Each query, mutation or subscription is built from small async modifiers that run before and after the request: add headers, refresh auth, map HTTP and GraphQL errors, and retry with a rewritten request. | `graphqlservice/GraphQLService`, `graphqlservice/Client` | 0.x, private |
| [Laminar](https://github.com/Tyler-Keith-Thompson/Laminar) | Laminar is a navigation framework for SwiftUI apps on iOS, iPadOS, macOS, tvOS, watchOS and visionOS. | `laminar/Laminar`, `laminar/LaminarDiagnostics`, `laminar/LaminarContracts`, `laminar/LaminarFlows`, `laminar/LaminarPresentation` and 2 more | 0.x, private, work in progress |
| [LinkerSets](https://github.com/Tyler-Keith-Thompson/LinkerSets) | LinkerSets gives Swift automatic discovery. You write a declaration anywhere in your program, in any module, mark it with a macro, and at run time you can ask for every declaration marked the same way. | `linkersets/LinkerSets`, `linkersets/LinkerSetsRuntime`, `linkersets/LinkerSetsMacroSupport`, `linkersets/ExampleDynamicPlugins`, `linkersets/ExampleLoadedPlugins` and 2 more | 0.x |
| [RESTService](https://github.com/Tyler-Keith-Thompson/RESTService) | RESTService is an HTTP client for Swift that supports every HTTP method and models the HTTP spec as types: methods, status codes, headers and their typed values, such as the `Retry-After` header that comes with a rate-limited response. | `restservice/RESTService` | 0.x |
| [SSEService](https://github.com/Tyler-Keith-Thompson/SSEService) | SSEService is a Server-Sent Events client for Swift. Give it an HTTP request, with any method and an optional body, and it returns the `text/event-stream` response as an asynchronous sequence of typed events, each delivered as soon as its bytes arrive. | `sseservice/SSEService`, `sseservice/EventStream`, `sseservice/Connection`, `sseservice/ServerSentEvents` | 0.x |
| [SwiftPRNG](https://github.com/Tyler-Keith-Thompson/SwiftPRNG) | Seeded random numbers for Swift, built so that a seed is something you can find, write down and hand to someone else. | `swiftprng/SwiftPRNG`, `swiftprng/Generators`, `swiftprng/Sampling`, `swiftprng/Distributions`, `swiftprng/SeedDiscovery` and 1 more | 0.x |
| [Traffluent](https://github.com/Tyler-Keith-Thompson/Traffluent) | Traffluent is an analytics library for Swift whose events are types, so the compiler checks every name and property. It batches events, keeps them on disk and delivers them to the destinations you choose, sending again until they arrive. | `traffluent/Traffluent`, `traffluent/AsyncQueues`, `traffluent/Events`, `traffluent/Destinations`, `traffluent/LoggingDestinations` and 32 more | 0.x |
