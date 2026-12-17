# ProjectName

<One paragraph: what the package is and what it is for.>

[Documentation](https://tyler-keith-thompson.github.io/ProjectName/documentation/) <!-- ci:line -->
<!-- library:begin -->

## Installation

ProjectName requires Swift 6.4 and supports macOS 15, iOS 18, tvOS 18, watchOS 11 and visionOS 2
or later.

```swift
dependencies: [
    .package(url: "https://github.com/Tyler-Keith-Thompson/ProjectName", from: "0.0.1"),
],
```

Then add a product to your target, either the umbrella or individual modules:

```swift
.target(name: "MyApp", dependencies: [
    .product(name: "ProjectName", package: "ProjectName"),
    // or, for example:
    // .product(name: "Greetings", package: "ProjectName"),
]),
```

## Usage

Every example here is a test in `Tests/ProjectNameTests`, so it cannot drift from the code.

```swift
import ProjectName

let greeting = try Greeting(name: "Ada").formal().punctuated(with: "!") <!-- !performance:line -->
let greeting = Greeting(name: "Ada").formal().punctuated(with: "!") <!-- performance:line -->
print(greeting.text)  // Good day, Ada!
```
<!-- library:end -->
<!-- server:begin -->

## Running

ProjectName is a [Vapor](https://vapor.codes) server and requires Swift 6.4 on macOS 15 or Linux.

```sh
just run                          # http://localhost:8080
curl localhost:8080/hello/Ada     # Good day, Ada!
<!-- database:begin -->
curl localhost:8080/hello/Ada/count
<!-- database:end -->
just docker                       # the production image, on the same port
```

<!-- database:begin -->
The database is SQLite: the file named by `DATABASE_PATH`, or memory when that is unset (production
refuses to start without it). `just run` keeps it in `.build/projectname.sqlite`.

<!-- database:end -->
<!-- fly:begin -->
## Deployment

Every push to `main` that passes CI deploys to [Fly.io](https://fly.io) (`fly.toml`, the `deploy` <!-- ci:line -->
job in `.github/workflows/Release.yml`); `just deploy` deploys a local checkout. One-time setup: <!-- ci:line -->
`just deploy` deploys this checkout to [Fly.io](https://fly.io) (`fly.toml`). One-time setup: <!-- !ci:line -->

```sh
fly launch --no-deploy --copy-config --name projectname
<!-- database:begin -->
fly volumes create data --size 1 --region den
<!-- database:end -->
fly tokens create deploy          # into the FLY_API_TOKEN secret on GitHub <!-- ci:line -->
```

<!-- litestream:begin -->
[Litestream](https://litestream.io) replicates the database to Backblaze B2 and restores it when
a machine starts on an empty volume (`litestream.yml`, `scripts/docker-entrypoint.sh`). Until its
secrets are set, the server runs without replication:

```sh
fly secrets set B2_KEY_ID=… B2_APPLICATION_KEY=… B2_BUCKET_NAME=… \
    B2_ENDPOINT=https://s3.<region>.backblazeb2.com
```

<!-- litestream:end -->
<!-- fly:end -->
<!-- server:end -->
<!-- embedded:begin -->

## Firmware

ProjectName is firmware for the ESP32-C6, written in
[Embedded Swift](https://www.swift.org/documentation/embedded-swift/) on Espressif's ESP-IDF. Its
logic lives in Swift modules that are tested on the Mac; the app in `Firmware/main` runs them on
the board.

Once per Mac:

- [ESP-IDF](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c6/get-started/) 5.5 in
  `~/esp/esp-idf` (or wherever `IDF_PATH` points), installed for the chip: `./install.sh esp32c6`.
- Swift 6.4.3 from [swiftly](https://www.swift.org/install/): `swiftly install 6.4.3`. Xcode's
  toolchain has no Embedded Swift for RISC-V.

```sh
just firmware                     # the image, in Firmware/build
just flash                        # flash the board on USB, then show its log (Ctrl-] quits)
just flash /dev/cu.usbmodem101    # the same, on a named port
just monitor                      # the log, without flashing
```

The log prints "Good day, ProjectName! (1)", counting up once a second.

<!-- embedded:end -->
<!-- app:begin -->

## Running

ProjectName is an iOS app in SwiftUI and requires Xcode with Swift 6.4 and an iOS 18 simulator.

```sh
just run          # the app, in the simulator .bazelrc names
just test         # lint, then every test, the view and snapshot tests in the simulator
just smoke        # the XCUITest smoke test against the built app
just run-watch    # the Apple Watch app, in the watch simulator <!-- watchos:line -->
just watch-smoke  # checks the watch app launches <!-- watchos:line -->
just generate     # an Xcode project in xcode/, for the debugger and previews
just phone-provision   # once per new iPhone: Xcode registers it and makes the signing profile
just phone-install     # a debug build on the connected iPhone, waiting for it to be unlocked
```

Type a name and, once typing pauses, the screen greets it: "Good day, Ada!".

<!-- app:end -->
<!-- mcp:begin -->

## Use it from Claude Code

ProjectName is an [MCP](https://modelcontextprotocol.io) server over stdio, and requires Swift 6.4
on macOS 15 or Linux. `just install` builds it optimized and installs it at
`~/.local/bin/projectname-mcp`; run it again after pulling to update. Then register the binary:

```sh
just install
claude mcp add projectname -- ~/.local/bin/projectname-mcp
```

Claude Code starts the server for each session; running sessions keep the old binary until they
restart. Add `--scope user` after `claude mcp add` to use it in every project. `claude mcp list`
shows whether it connected.

### Tools

| Tool | Does |
|---|---|
| `greet` | A greeting for a name, casual by default: `{"name": "Ada", "formal": true}` gives `{"text": "Good day, Ada!"}` |

Every tool returns a JSON object, as structured content and again as text. A failure is an error
result, `{"error": "<reason>"}`, that repeats no part of the request.

<!-- mcp:end -->
<!-- !blank:begin -->

## Modules

| Module | Holds |
|---|---|
| `Greetings` | `Greeting`: a greeting composed from a name and modifiers |
| `App` | The HTTP application: `configure(_:)` and its routes <!-- server:line --> |
| `ProjectNameServer` | The executable: `ProjectNameServer serve` <!-- server:line --> |
| `Tools` | The MCP server (`ToolServer`), its tools (`ToolHandler`) and their arguments and results <!-- mcp:line --> |
| `ProjectNameMCP` | The executable, `projectname-mcp`: the server over stdio <!-- mcp:line --> |
| `GreetingService` | The service the greeting screen asks, behind a protocol its tests mock <!-- app:line --> |
| `DesignSystem` | Colors and fonts for light and dark mode and Dynamic Type (iOS) <!-- app:line --> |
| `GreetingFeature` | The greeting screen, `GreetingView` (iOS) <!-- app:line -->
| `GreetingsUI` | `GreetingCard`: a SwiftUI view of a greeting, on macOS and iOS <!-- views:line --> |

## Development

Bazel is the development build; SwiftPM is the published package. Both are generated from <!-- swiftpm:line -->
`scripts/modules.py`. <!-- swiftpm:line -->
Bazel is the only build, generated from `scripts/modules.py`. <!-- !swiftpm:line -->

| Command | Does |
|---|---|
| `just test` | Build and run every test |
| `just verify` | The tests under Bazel and under SwiftPM <!-- swiftpm:line --> |
| `just modules` | Regenerate `Package.swift` and every `BUILD.bazel` <!-- swiftpm:line --> |
| `just modules` | Regenerate every `BUILD.bazel` <!-- !swiftpm:line --> |
| `just docs` | The DocC site into `.build/docs` |
| `just bench` | The benchmarks (`Benchmarks/README.md`) <!-- benchmarks:line --> |
| `just run` | The server on port 8080 <!-- server:line --> |
| `just docker` | The production image, built and run <!-- server:line --> |
| `just load` | A k6 load test against the production image (`brew install k6`) <!-- server:line --> |
| `just deploy` | This checkout, to Fly.io <!-- fly:line --> |
| `just firmware` | The firmware image (needs ESP-IDF and swiftly's Swift 6.4.3) <!-- embedded:line --> |
| `just flash`, `just monitor` | The image, flashed to the board; the board's log <!-- embedded:line --> |
| `just install` | The server, optimized, into `~/.local/bin` for `claude mcp add` <!-- mcp:line --> |
| `just run` | The server over stdio, waiting for a client <!-- mcp:line --> |
| `just run` | The app in the simulator <!-- app:line --> |
| `just lint` | SwiftLint and a11y-check over every first-party target <!-- swiftui:line --> |
| `just smoke` | The XCUITest smoke test against the built app <!-- app:line --> |
| `just phone-provision`, `just phone-install`, `just phone-install-release` | The connected iPhone, registered for signing; a debug or optimized build, installed on it once it is unlocked <!-- app:line --> |
| `just record-snapshots` | Every snapshot reference, re-recorded into the workspace <!-- swiftui:line --> |
| `just generate` | An Xcode project from the Bazel graph, in `xcode/` |

`AGENTS.md` describes the layout, the workflow and the house rules; `docs/agents/` holds its
step-by-step how-tos.
<!-- !blank:end -->
<!-- blank:begin -->

## Development

<How to build, run and test the project.>

`AGENTS.md` holds the rules coding agents follow here. `just template-update` merges later changes
from the project template into the agent setup (`.claude/`, `tools/load-gate`,
`scripts/building_blocks.py`) and `AGENTS.md`.
<!-- blank:end -->

## License

Apache 2.0. See `LICENSE`.
