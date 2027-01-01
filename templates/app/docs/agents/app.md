# The app

The app is `Apps/ProjectName`: the composition root and nothing else. Screens live in feature
modules, which build on services, which hold no UI (`docs/agents/code.md`, Seams and composition).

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
  `withTestContainer`. The main actor rules out a test's own serial executor (`docs/agents/tests.md`), and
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
