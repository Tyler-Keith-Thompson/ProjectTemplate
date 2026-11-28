"""A runner for `watchos_unit_test`, `tvos_unit_test` and `visionos_unit_test` that runs a test bundle in the simulator.

rules_apple's own watchOS, tvOS and visionOS runners only fail (its xctestrunner hard-codes iOS),
so the simulator tests of those platforms (WATCH_SIMULATOR_TESTS, TVOS_SIMULATOR_TESTS and
VISIONOS_SIMULATOR_TESTS in scripts/modules.py) take this one. It runs a hostless bundle with the
simulator's `xctest` agent through `simctl spawn`, which runs Swift Testing's tests as well as
XCTest's, in a simulator of `device_type` on the version of Xcode's SDK for the platform
(test_runner.template.sh), made the first time and kept for later runs.
"""

load("@build_bazel_apple_support//xcode:providers.bzl", "XcodeVersionInfo", "XcodeVersionPropertiesInfo")
load("@rules_apple//apple:providers.bzl", "apple_provider")

# What differs between the platforms: the name `simctl` lists runtimes under, the runtime
# identifier's prefix (visionOS's is xrOS), the simulator platform's directory in Xcode, and the
# name `xcodebuild -downloadPlatform` takes.
PLATFORMS = {
    "tvos": struct(name = "tvOS", runtime = "tvOS", directory = "AppleTVSimulator"),
    "visionos": struct(name = "visionOS", runtime = "xrOS", directory = "XRSimulator"),
    "watchos": struct(name = "watchOS", runtime = "watchOS", directory = "WatchSimulator"),
}

def _apple_simulator_test_runner_impl(ctx):
    platform = PLATFORMS[ctx.attr.platform]
    xcode_config = ctx.attr._xcode_config
    xcode_version = str(xcode_config[XcodeVersionInfo].xcode_version())
    if not xcode_version:
        fail("No Xcode version in the build's Xcode configuration: is Xcode installed and selected (xcode-select -p)?")

    # The SDK the bundle builds against names the runtime it runs on, so a new Xcode moves both.
    properties = xcode_config[XcodeVersionPropertiesInfo]
    os_version = str(getattr(properties, "default_{}_sdk_version".format(ctx.attr.platform)) or "")
    if not os_version:
        fail("Xcode {} names no {} SDK: install its {} platform (Settings > Components)".format(
            xcode_version,
            platform.name,
            platform.name,
        ))

    # The test rule fills the template's other placeholders (the bundle, the environment) with its
    # own expand_template, so only the simulator's are filled here.
    ctx.actions.expand_template(
        template = ctx.file._template,
        output = ctx.outputs.test_runner_template,
        substitutions = {
            "%(device_type)s": ctx.attr.device_type,
            "%(os_version)s": os_version,
            "%(platform)s": ctx.attr.platform,
            "%(platform_name)s": platform.name,
            "%(runtime_prefix)s": platform.runtime,
            "%(simulator_directory)s": platform.directory,
        },
    )
    return [
        apple_provider.make_apple_test_runner_info(
            test_runner_template = ctx.outputs.test_runner_template,
            # As rules_apple's own runners do: the test's cache key and `xcrun` follow the Xcode the
            # build used, rather than whichever is selected when the test runs.
            execution_environment = {"XCODE_VERSION_OVERRIDE": xcode_version},
            execution_requirements = {"requires-darwin": ""},
        ),
        DefaultInfo(),
    ]

apple_simulator_test_runner = rule(
    implementation = _apple_simulator_test_runner_impl,
    doc = "Runs a hostless watchOS, tvOS or visionOS unit test bundle in a simulator of `device_type`, on the runtime of Xcode's SDK for `platform`.",
    attrs = {
        "device_type": attr.string(
            mandatory = True,
            doc = "The simulator's device type, as `xcrun simctl list devicetypes` names it.",
        ),
        "platform": attr.string(
            mandatory = True,
            values = sorted(PLATFORMS),
            doc = "The platform the bundle is built for: `watchos`, `tvos` or `visionos`.",
        ),
        "_template": attr.label(
            default = Label("//tools/apple_simulator:test_runner.template.sh"),
            allow_single_file = True,
        ),
        "_xcode_config": attr.label(
            default = configuration_field(name = "xcode_config_label", fragment = "apple"),
        ),
    },
    fragments = ["apple"],
    outputs = {"test_runner_template": "%{name}.sh"},
)
