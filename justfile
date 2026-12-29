PROJECT_ROOT := justfile_directory()
# !blank:begin
BAZEL := "bazel"

# Optimized builds use a separate output base: switching --compilation_mode changes the
# configuration, and sharing a base with debug builds would discard the analysis cache on every
# switch (which .bazelrc refuses). Each checkout gets its own, so two never wait on one server's
# lock or overwrite each other's outputs. It sits in Bazel's output user root under a 32-digit hex
# name like the debug base's, where tools/sweep-output-bases deletes it once its checkout is gone.
BAZEL_RELEASE_OUTPUT_BASE := cache_directory() / "bazel" / ("_bazel_" + env("USER", "root")) / replace_regex(sha256(PROJECT_ROOT + ":release"), '^(.{32}).*$', '$1')
BAZEL_RELEASE := "bazel --output_base=" + BAZEL_RELEASE_OUTPUT_BASE

# SwiftPM runs through Xcode's default toolchain. A development snapshot selected through
# TOOLCHAINS (or first on PATH via swiftly) can fail to read the SDK's Testing module.
SWIFT := "env -u TOOLCHAINS xcrun --toolchain default swift"

[doc('Build everything (default)')]
all: build

# ios:begin
#| # The iOS app is `manual` (Apps/ProjectName/BUILD.bazel), so `//...` leaves it out, as Linux has no
#| # iOS toolchain; on a Mac, build and test name it too.
# ios:end
[doc('Build every target')]
build:
    {{BAZEL}} build //...  # !ios:line
    #| {{BAZEL}} build //... $(uname | grep -q Darwin && echo //Apps/ProjectName)  # ios:line

# !swiftui:begin
[doc('Run every test')]
test:
    {{BAZEL}} test //...  # !ios:line
    #| {{BAZEL}} test //... $(uname | grep -q Darwin && echo //Apps/ProjectName)  # ios:line
# !swiftui:end
# views:begin
#| [doc('Lint, then run every test')]
#| test: lint
#|     {{BAZEL}} test //...  # !ios:line
#|     {{BAZEL}} test //... $(uname | grep -q Darwin && echo //Apps/ProjectName)  # ios:line
#|
#| # SwiftPM compiles #filePath as an absolute path, so SnapshotTesting writes each reference beside
#| # its test; under Bazel it would land in the test's runfiles. Recording reports every snapshot it
#| # wrote as an issue, so the tests fail; run `just test` afterwards to check against them. Then the
#| # generator runs, since a target's first __Snapshots__ needs excluding from Package.swift.
#| [doc('Re-record every snapshot reference into the workspace, after a change to how a view looks')]
#| record-snapshots:
#|     -SNAPSHOT_TESTING_RECORD=all {{SWIFT}} test
#|     python3 {{PROJECT_ROOT}}/scripts/modules.py
#|
# views:end
# swiftui:begin
#| # `//...` leaves out `manual` targets, and the aspect reaches an iOS-only library only through an app
#| # or a test that uses it, so on a Mac the `manual` apps and UI tests are named too: the smoke test,
#| # the simulator tests' hosts, the example apps. Only their reports are built, not the apps. Linux
#| # has no toolchain to analyse them with.
#| [doc('SwiftLint and a11y-check over every first-party target (tools/lint.bzl)')]
#| lint:
#|     manual=$(if uname | grep -q Darwin; then {{BAZEL}} query 'attr(tags, "\bmanual\b", kind("(_application|_ui_test) rule", //...))'; fi) && {{BAZEL}} build //... $manual --config=lint
#|
# swiftui:end
# app:begin
#| [doc('Lint, then run every test: the simulator tests boot the simulator .bazelrc names')]
#| test: lint
#|     {{BAZEL}} test //...
#|
#| [doc('Launch the app in the simulator')]
#| run:
#|     {{BAZEL}} run //Apps/ProjectName
#|
#| [doc('The XCUITest smoke test: the built app, driven in the simulator (never cached)')]
#| smoke:
#|     {{BAZEL}} test //Apps/ProjectNameSmokeTests
#|
# watchos:begin
#| [doc('Launch the Apple Watch app in the watch simulator, without the iPhone app')]
#| run-watch:
#|     {{BAZEL}} run //Apps/ProjectNameWatch
#|
#| [doc("The watch app's launch check: a test hosted in it, in the watch simulator (never cached)")]
#| watch-smoke:
#|     {{BAZEL}} test //Apps/ProjectNameWatchLaunchTests --nocache_test_results
#|
# watchos:end
#| # Recording sets test environment variables, which changes the configuration, so this one command
#| # lets Bazel discard its analysis cache.
#| [doc('Re-record every snapshot reference into the workspace, after a change to how a screen looks')]
#| record-snapshots:
#|     {{BAZEL}} test //... --allow_analysis_cache_discard --nocache_test_results --test_env=SNAPSHOT_TESTING_RECORD=all --test_env=SNAPSHOT_REFERENCE_ROOT="$PWD"
#|
#| # The app's bundle identifier, which names its provisioning profile: bundle_id in
#| # Apps/ProjectName/BUILD.bazel. com.example signs with the team's wildcard profile; an
#| # app with a capability needs a prefix of your own (AGENTS.md, App).
#| PHONE_BUNDLE_ID := "com.example.projectname"
#|
#| [doc("Have Xcode's automatic signing register the connected iPhone (or the one with this UDID) and make the app's provisioning profile: once, and again for each new iPhone")]
#| phone-provision udid="":
#|     bash {{PROJECT_ROOT}}/scripts/generate-xcodeproj.sh --no-open
#|     bash {{PROJECT_ROOT}}/tools/iphone/provision-iphone.sh {{PROJECT_ROOT}}/xcode/ProjectName.xcodeproj ProjectName {{PHONE_BUNDLE_ID}} "{{udid}}"  # !watchos:line
#|     bash {{PROJECT_ROOT}}/tools/iphone/provision-iphone.sh {{PROJECT_ROOT}}/xcode/ProjectName.xcodeproj ProjectName {{PHONE_BUNDLE_ID}} "{{udid}}" {{PHONE_BUNDLE_ID}}.watchkitapp  # watchos:line
#|
#| # signing-profile.sh picks the profile that holds the iPhone, the bundle identifier's or the team's
#| # wildcard one, and fails before building when neither does. The device build changes the
#| # configuration; analysing the ordinary one again afterwards keeps the next build from refusing to
#| # discard the analysis cache. The .ipa is copied out before any wait for an unlock, so restoring
#| # first is safe. The install script replaces the recipe's shell (`exec`), so its parent is `just`,
#| # and it stops waiting when `just` is gone.
#| # The watch app's profile is picked apart from the iPhone app's, since Xcode can sign the two # watchos:line
#| # with different ones: an iPhone app with a capability takes its own, a watch app without the # watchos:line
#| # team's wildcard. # watchos:line
#| [doc('Install and launch a debug build, with its debug drawer, on the connected iPhone or the one with this UDID, waiting up to PHONE_UNLOCK_WAIT seconds (1800) for it to be unlocked; a newer install ends the wait')]
#| phone-install udid="":
#|     #!/usr/bin/env bash
#|     set -euo pipefail
#|     udid="{{udid}}"
#|     [[ -n "$udid" ]] || udid=$(bash {{PROJECT_ROOT}}/tools/iphone/connected-iphone.sh)
#|     profile=$(bash {{PROJECT_ROOT}}/tools/iphone/signing-profile.sh {{PHONE_BUNDLE_ID}} "$udid")
#|     device=(--config=device --define=signing_profile="$profile")
#|     watch_profile=$(bash {{PROJECT_ROOT}}/tools/iphone/signing-profile.sh {{PHONE_BUNDLE_ID}}.watchkitapp "$udid")  # watchos:line
#|     device+=(--define=watch_signing_profile="$watch_profile")  # watchos:line
#|     restore() { {{BAZEL}} build --nobuild --allow_analysis_cache_discard //Apps/ProjectName >/dev/null 2>&1 || true; }
#|     trap restore EXIT
#|     {{BAZEL}} build "${device[@]}" //Apps/ProjectName
#|     ipa="$({{BAZEL}} info "${device[@]}" execution_root 2>/dev/null)/$({{BAZEL}} cquery "${device[@]}" --output=files //Apps/ProjectName 2>/dev/null)"
#|     restore
#|     trap - EXIT
#|     exec bash {{PROJECT_ROOT}}/tools/iphone/install-iphone-app.sh "$ipa" "$udid"
#|
#| [doc('Install and launch the optimized build, without the debug drawer, on the connected iPhone or the one with this UDID, waiting for it to be unlocked')]
#| phone-install-release udid="":
#|     #!/usr/bin/env bash
#|     set -euo pipefail
#|     udid="{{udid}}"
#|     [[ -n "$udid" ]] || udid=$(bash {{PROJECT_ROOT}}/tools/iphone/connected-iphone.sh)
#|     profile=$(bash {{PROJECT_ROOT}}/tools/iphone/signing-profile.sh {{PHONE_BUNDLE_ID}} "$udid")
#|     device=(--config=device --define=signing_profile="$profile")
#|     watch_profile=$(bash {{PROJECT_ROOT}}/tools/iphone/signing-profile.sh {{PHONE_BUNDLE_ID}}.watchkitapp "$udid")  # watchos:line
#|     device+=(--define=watch_signing_profile="$watch_profile")  # watchos:line
#|     restore() { {{BAZEL_RELEASE}} build --config=release --nobuild --allow_analysis_cache_discard //Apps/ProjectName >/dev/null 2>&1 || true; }
#|     trap restore EXIT
#|     {{BAZEL_RELEASE}} build --config=release "${device[@]}" //Apps/ProjectName
#|     ipa="$({{BAZEL_RELEASE}} info --config=release "${device[@]}" execution_root 2>/dev/null)/$({{BAZEL_RELEASE}} cquery --config=release "${device[@]}" --output=files //Apps/ProjectName 2>/dev/null)"
#|     restore
#|     trap - EXIT
#|     exec bash {{PROJECT_ROOT}}/tools/iphone/install-iphone-app.sh "$ipa" "$udid"
# app:end
# ios:begin
#|
#| [doc('Launch the iOS app in the simulator')]
#| run:  # library:line
#| run-app:  # server:line
#|     {{BAZEL}} run //Apps/ProjectName
# ios:end

[doc('Run one test target, e.g. just test-one //Tests/<Module>Tests')]
test-one target:
    {{BAZEL}} test {{target}}

[doc('Run tests matching a filter, e.g. just filter Greeting')]
filter pattern:
    {{BAZEL}} test //... --test_filter={{pattern}}

# The live tests are `manual` (LIVE_TEST_TAGS), so `//...` never reaches them: they are named here.
[doc('Run the live tests (LIVE_TESTS in scripts/modules.py) against their real services, with their credentials exported (TEST_ENVIRONMENT); `just test` never runs them')]
live-test *args:
    #!/usr/bin/env bash
    set -euo pipefail
    cd {{PROJECT_ROOT}}
    targets=$(python3 -c 'import sys; sys.path.insert(0, "scripts"); import modules; print(" ".join("//Tests/" + name for name in modules.LIVE_TESTS))')
    if [[ -z "$targets" ]]; then
        echo "No live tests: LIVE_TESTS in scripts/modules.py is empty"
        exit 0
    fi
    {{BAZEL}} test $targets --test_output=all {{args}}

[doc('Run the speed-reliant tests (the PerformanceTests targets) optimized (-O); the rest run in debug only')]
test-release:
    {{BAZEL_RELEASE}} test --config=release //...

[doc('Re-resolve SwiftPM dependencies for Bazel after editing PACKAGES in scripts/modules.py')]
resolve:
    cd {{PROJECT_ROOT}}/swift && {{SWIFT}} package resolve

# swiftpm:begin
[doc('Build via SwiftPM too, to verify the published package')]
spm:
    {{SWIFT}} build

# compilation:begin
#| # The compile-time tests type-check with the swiftc SWIFT_EXEC names, else the first on PATH,
#| # which swiftly's can shadow: name the one that builds the tests.
# compilation:end
[doc('Run the tests via SwiftPM')]
spm-test *args="":
    {{SWIFT}} test {{args}}  # !compilation:line
    #| SWIFT_EXEC="${SWIFT_EXEC:-$(env -u TOOLCHAINS xcrun --toolchain default -f swiftc)}" {{SWIFT}} test {{args}}  # compilation:line

[doc('Verify both build systems agree — run before pushing')]
verify: test spm-test
# swiftpm:end

#| [doc('Regenerate every BUILD.bazel from scripts/modules.py')] # !swiftpm:line
[doc('Regenerate Package.swift and every BUILD.bazel from scripts/modules.py')] # swiftpm:line
modules:
    python3 {{PROJECT_ROOT}}/scripts/modules.py

#| [doc('Refresh the checked-in copies of generated sources (GENERATED_SOURCES in scripts/modules.py), which each <Name>_test checks')] # !swiftpm:line
[doc('Refresh the checked-in copies of generated sources (GENERATED_SOURCES in scripts/modules.py) that SwiftPM compiles')] # swiftpm:line
sources:
    #!/usr/bin/env bash
    set -euo pipefail
    cd {{PROJECT_ROOT}}
    targets=$({{BAZEL}} query 'attr(generator_function, generated_swift_source, kind(genrule, //Sources/... + //Tests/...))')
    [ -n "$targets" ] || { echo "No generated sources (GENERATED_SOURCES in scripts/modules.py)."; exit 0; }
    # An Apple-only generator (APPLE_ONLY_GENERATED_SOURCES) is incompatible off a Mac: skip it there.
    {{BAZEL}} build --skip_incompatible_explicit_targets $targets
    for target in $targets; do
        package="${target#//}"; package="${package%%:*}"
        for output in $({{BAZEL}} cquery "$target" --output=files 2>/dev/null); do
            [ -f "$output" ] || continue
            copy="$package/Generated/${output#*/bin/$package/}"
            mkdir -p "$(dirname "$copy")"
            install -m 644 "$output" "$copy"
        done
    done

#| [doc('Build the combined DocC site for every library module into .build/docs')] # !ci:line
[doc('Build the combined DocC site for every library module into .build/docs (what the DocC workflow publishes)')] # ci:line
docs:
    {{BAZEL}} build //:docs
    rm -rf {{PROJECT_ROOT}}/.build/docs && mkdir -p {{PROJECT_ROOT}}/.build
    cp -RL {{PROJECT_ROOT}}/bazel-bin/docs {{PROJECT_ROOT}}/.build/docs && chmod -R u+w {{PROJECT_ROOT}}/.build/docs

# mutation:begin
[doc('Mutation testing: plant the bugs in scripts/mutants/<Module>.py and check the tests catch each, e.g. just mutate <Module>, or just mutate <Module> --all')]
mutate module *args="":
    python3 {{PROJECT_ROOT}}/scripts/mutate.py {{module}} {{args}}
# mutation:end

# fuzz:begin
[doc('Fuzz with libFuzzer, time-boxed (a swift.org toolchain through swiftly; Fuzz/README.md), e.g. just fuzz, or just fuzz Fuzz<Module> -t 600')]
fuzz *args="":
    python3 {{PROJECT_ROOT}}/scripts/fuzz.py run {{args}}

[doc('Replay every fuzz corpus once, after a change')]
fuzz-regress *args="":
    python3 {{PROJECT_ROOT}}/scripts/fuzz.py regress {{args}}

[doc('Replay and minimize one crash, e.g. just fuzz-repro Fuzz<Module> Fuzz/Crashes/Fuzz<Module>/crash-…')]
fuzz-repro target input:
    python3 {{PROJECT_ROOT}}/scripts/fuzz.py repro {{target}} {{input}}
# fuzz:end

# differential:begin
[doc('Differential testing against reference implementations (Differential/README.md; needs uv), e.g. just diff, just diff --module <Module>, or just diff --cases 20000 --seed 7')]
diff *args="":
    python3 {{PROJECT_ROOT}}/scripts/differential.py {{args}}
# differential:end

# wasm:begin
[doc('SwiftPM tests on wasm32-wasi under wasmtime, a 32-bit Int, in groups of targets, e.g. just wasi-test, just wasi-test -c release, just wasi-test --targets <Module>Tests, or just wasi-test --executables (WASI_EXECUTABLES alone)')]
wasi-test *args="":
    python3 -u {{PROJECT_ROOT}}/scripts/wasi_test.py {{args}}
# wasm:end

# examples:begin
[doc('Build every example app, then run the examples’ tests')]
examples: example-ios example-mac example-visionos example-watchos examples-test

[doc('Run the examples’ tests (SwiftPM, in Examples/)')]
examples-test *args="":
    cd {{PROJECT_ROOT}}/Examples && {{SWIFT}} test {{args}}

[doc('Build the iPhone and iPad example, one universal app, for the simulator')]
example-ios:
    {{BAZEL}} build //Examples/Apps/ExampleApp:iOSExample

[doc('Build the Mac example')]
example-mac:
    {{BAZEL}} build //Examples/Apps/ExampleApp:MacExample

[doc('Build the visionOS example for the simulator')]
example-visionos:
    {{BAZEL}} build //Examples/Apps/ExampleApp:VisionExample

[doc('Build the watchOS example for the simulator')]
example-watchos:
    {{BAZEL}} build //Examples/Apps/ExampleApp:WatchExample
# examples:end

# android:begin
[doc('Build the Android app (Android/): the library with the Swift SDK for Android, then the debug APK through Gradle')]
android:
    python3 -u {{PROJECT_ROOT}}/scripts/android.py build

[doc("Run the Android app's instrumented tests on the one device adb lists, else on an emulator it boots without a window (--avd, default the project's name in lowercase)")]
android-test *args="":
    python3 -u {{PROJECT_ROOT}}/scripts/android.py test {{args}}
# android:end

# windows:begin
[doc('Run the Windows CI job (.github/workflows/Windows.yml) on the committed HEAD and wait for it: Bazel builds nothing for Windows (docs/agents/windows.md)')]
windows *args="":
    python3 -u {{PROJECT_ROOT}}/scripts/windows_ci.py {{args}}
# windows:end

# explore:begin
[doc('Build the browser explorer (Explore/) as size-optimized release WebAssembly into Explore/dist; EXPLORE_XCODE=/Applications/Xcode-<older>.app if the toolchain crashes on a newer SDK')]
explore:
    {{PROJECT_ROOT}}/Explore/build.sh
# explore:end

# benchmarks:begin
# The checkout of BenchmarkHarness whose benchmark-harness tool records simulated baselines.
BENCHMARK_HARNESS := env("BENCHMARK_HARNESS", home_directory() / "workspace" / "BenchmarkHarness")

# The benchmark recipes pass their arguments as "$@" ([positional-arguments]), not {{args}}, which
# just joins with spaces: a --filter regex such as "BASELINE raw write" stays one argument.
[doc('Run the benchmarks, e.g. just bench, or just bench --target <Module>Benchmarks')]
[positional-arguments]
bench *args:
    cd {{PROJECT_ROOT}}/Benchmarks && {{SWIFT}} package --allow-writing-to-package-directory benchmark "$@"

[doc('Record the current results as the baseline named main')]
bench-baseline:
    cd {{PROJECT_ROOT}}/Benchmarks && {{SWIFT}} package --allow-writing-to-package-directory benchmark baseline update main

[doc('Compare the current results against the saved baseline')]
bench-compare:
    cd {{PROJECT_ROOT}}/Benchmarks && {{SWIFT}} package --allow-writing-to-package-directory benchmark baseline compare main

[doc("Record the benchmarks' simulated counts (Callgrind in a Linux VM; steady on a busy machine) as the simulated baseline, measuring only targets whose code changed (Bazel caches the rest), e.g. just bench-simulated, or just bench-simulated --target X; --remeasure measures again uncached")]
[positional-arguments]
bench-simulated *args:
    BENCHMARK_HARNESS={{BENCHMARK_HARNESS}} python3 {{PROJECT_ROOT}}/scripts/bench_simulated.py simulated "$@"

[doc("Record simulated counts as simulated-current and compare them against the simulated baseline, e.g. just bench-simulated-compare --target X")]
[positional-arguments]
bench-simulated-compare *args:
    BENCHMARK_HARNESS={{BENCHMARK_HARNESS}} python3 {{PROJECT_ROOT}}/scripts/bench_simulated.py simulated-current --fresh "$@"
    cd {{PROJECT_ROOT}}/Benchmarks && {{SWIFT}} package --allow-writing-to-package-directory benchmark baseline compare simulated simulated-current "$@"
# benchmarks:end

# server:begin
[doc('Run the server on http://localhost:8080, e.g. just run, or just run routes')]
run *args="serve":
    # database:begin
    mkdir -p {{PROJECT_ROOT}}/.build
    DATABASE_PATH={{PROJECT_ROOT}}/.build/projectname.sqlite {{BAZEL}} run //Sources/ProjectNameServer -- {{args}}
    # database:end
    # !database:begin
    {{BAZEL}} run //Sources/ProjectNameServer -- {{args}}
    # !database:end

[doc('Build the production image and run it on http://localhost:8080')]
docker:
    docker build -t projectname {{PROJECT_ROOT}}
    # database:begin
    docker run --rm -p 8080:8080 -e DATABASE_PATH=/data/projectname.sqlite -v projectname-data:/data projectname
    # database:end
    # !database:begin
    docker run --rm -p 8080:8080 projectname
    # !database:end

[doc('Load-test the production image with k6 (brew install k6), e.g. just load, or just load --vus 5 --duration 10s; BASE_URL=… just load tests a running server instead')]
load *args="":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ -z "${BASE_URL:-}" ]; then
        docker build -t projectname {{PROJECT_ROOT}}
        # database:begin
        container=$(docker run -d --rm -p 127.0.0.1::8080 -e DATABASE_PATH=/tmp/load.sqlite projectname)
        # database:end
        # !database:begin
        container=$(docker run -d --rm -p 127.0.0.1::8080 projectname)
        # !database:end
        trap 'docker stop "$container" >/dev/null' EXIT
        export BASE_URL="http://$(docker port "$container" 8080/tcp | head -n 1)"
        for _ in $(seq 60); do curl -fs "$BASE_URL/health" >/dev/null && break; sleep 1; done
        curl -fs "$BASE_URL/health" >/dev/null || { docker logs "$container"; echo "The server never answered /health" >&2; exit 1; }
    fi
    k6 run {{args}} {{PROJECT_ROOT}}/LoadTests/load.js
# server:end

# embedded:begin
# ESP-IDF: the checkout at IDF_PATH, else ~/esp/esp-idf, set up for each recipe by its export.sh.
# ~/esp/bin goes first on PATH when it exists: the place for a python3 that ESP-IDF supports when
# the system's is newer.
ESP_IDF := env("IDF_PATH", home_directory() / "esp" / "esp-idf")
IDF := "export PATH=\"$HOME/esp/bin:$PATH\" && . " + ESP_IDF + "/export.sh >/dev/null && cd " + PROJECT_ROOT / "Firmware" + " && idf.py"

[doc('Build the firmware: Bazel compiles the modules as Embedded Swift, ESP-IDF the app and the image (Firmware/build)')]
firmware:
    {{IDF}} build

[doc('Build and flash the board on USB, then show its log (Ctrl-] quits), e.g. just flash, or just flash /dev/cu.usbmodem101')]
flash port="":
    {{IDF}} {{ if port == "" { "" } else { "-p " + port } }} flash monitor

[doc("Show the board's log without flashing (Ctrl-] quits), e.g. just monitor, or just monitor /dev/cu.usbmodem101")]
monitor port="":
    {{IDF}} {{ if port == "" { "" } else { "-p " + port } }} monitor

[doc('Change ESP-IDF settings, saving what differs from its defaults to Firmware/sdkconfig.defaults')]
menuconfig:
    {{IDF}} menuconfig
    {{IDF}} save-defconfig

[doc("The firmware image's size, by component")]
firmware-size:
    {{IDF}} size-components
# embedded:end
# mcp:begin
#| [doc('Serve the MCP server over stdio, as Claude Code would launch it; it waits for a client on standard input')]
#| run *args="":
#|     {{BAZEL}} run //Sources/ProjectNameMCP -- {{args}}
#|
#| # Where `just install` puts the server; INSTALL_DIR=… just install for elsewhere.
#| INSTALL_DIR := env("INSTALL_DIR", home_directory() / ".local" / "bin")
#|
#| [doc('Build the server optimized and install it as projectname-mcp in ~/.local/bin, where `claude mcp add` points; running sessions keep the old one until they restart')]
#| install:
#|     {{SWIFT}} build -c release --product ProjectNameMCP  # swiftpm:line
#|     {{BAZEL_RELEASE}} build --config=release //Sources/ProjectNameMCP  # !swiftpm:line
#|     mkdir -p {{INSTALL_DIR}}
#|     install -m 755 "$({{SWIFT}} build -c release --show-bin-path)/ProjectNameMCP" {{INSTALL_DIR}}/.projectname-mcp.new  # swiftpm:line
#|     install -m 755 "$({{BAZEL_RELEASE}} info --config=release execution_root 2>/dev/null)/$({{BAZEL_RELEASE}} cquery --config=release --output=files //Sources/ProjectNameMCP 2>/dev/null)" {{INSTALL_DIR}}/.projectname-mcp.new  # !swiftpm:line
#|     # A binary that can't start never replaces a working one.
#|     {{INSTALL_DIR}}/.projectname-mcp.new --help >/dev/null
#|     mv -f {{INSTALL_DIR}}/.projectname-mcp.new {{INSTALL_DIR}}/projectname-mcp
#|     @echo "Installed {{INSTALL_DIR}}/projectname-mcp. Register it once: claude mcp add projectname -- {{INSTALL_DIR}}/projectname-mcp"
# mcp:end
# fly:begin
#| [doc('Deploy this checkout to Fly.io')] # !ci:line
[doc('Deploy this checkout to Fly.io (the Release workflow deploys every push to main)')] # ci:line
deploy:
    flyctl deploy --remote-only --ha=false
# fly:end

[doc('Generate an Xcode project from the Bazel graph and open it')]
generate *args="":
    @bash scripts/generate-xcodeproj.sh {{args}}

[doc('Build optimized: the library and the speed-reliant tests, not the debug-only test targets')]
release:
    {{BAZEL_RELEASE}} build --config=release //...

[doc('Store the BuildBuddy API key in the login Keychain (asks for it), once per Mac: every project from the template then builds with the remote cache (tools/bazel)')]
buildbuddy-key:
    #!/usr/bin/env bash
    set -euo pipefail
    read -r -s -p "BuildBuddy API key (hidden): " key
    echo
    if [ -z "$key" ]; then
        echo "No key entered; nothing stored" >&2
        exit 1
    fi
    # Through security's own command reader, so the key never appears in a process's arguments.
    printf 'add-generic-password -U -s buildbuddy -a api-key -l "BuildBuddy API key" -w %s\n' "$key" | security -i >/dev/null
    echo "Stored. Builds use BuildBuddy from the next Bazel command."

# ci:begin
[doc('Set this repository’s BUILDBUDDY_API_KEY Actions secret from the Keychain with gh, so CI uses the remote cache too')]
ci-secrets:
    #!/usr/bin/env bash
    set -euo pipefail
    if ! key="$(security find-generic-password -s buildbuddy -a api-key -w 2>/dev/null)"; then
        echo "No BuildBuddy API key in the Keychain; store it with just buildbuddy-key" >&2
        exit 1
    fi
    printf '%s' "$key" | gh secret set BUILDBUDDY_API_KEY
# ci:end
# !blank:end
# blank:begin
#|
#| [doc('List the recipes')]
#| default:
#|     @just --list
# blank:end

# The checkout of ProjectTemplate this project came from; .template.json records the commit.
PROJECT_TEMPLATE := env("PROJECT_TEMPLATE", home_directory() / "workspace" / "ProjectTemplate")

[doc('Merge the project template’s changes since .template.json’s commit into this checkout (needs a clean worktree), e.g. just template-update, or just template-update --to <commit>')]
template-update *args="":
    python3 {{PROJECT_TEMPLATE}}/template.py update {{PROJECT_ROOT}} {{args}}
# !blank:begin

[doc('Remove all build artifacts')]
clean:
    {{BAZEL}} clean
    {{BAZEL_RELEASE}} clean || true
    rm -rf {{PROJECT_ROOT}}/.build
    rm -rf {{PROJECT_ROOT}}/Benchmarks/.build # benchmarks:line
    rm -rf {{PROJECT_ROOT}}/Fuzz/.build # fuzz:line
    rm -rf {{PROJECT_ROOT}}/Differential/.build # differential:line
    rm -rf {{PROJECT_ROOT}}/Examples/.build # examples:line
    rm -rf {{PROJECT_ROOT}}/Explore/.build {{PROJECT_ROOT}}/Explore/dist # explore:line
    rm -rf {{PROJECT_ROOT}}/Firmware/build {{PROJECT_ROOT}}/Firmware/managed_components # embedded:line

[doc('Print the dependency graph of a target')]
deps target="//Sources/ProjectName":
    {{BAZEL}} query 'deps({{target}})' --output=label_kind

[doc('List every buildable target')]
targets:
    {{BAZEL}} query '//...' --output=label_kind
# !blank:end
