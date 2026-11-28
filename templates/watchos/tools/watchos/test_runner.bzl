"""A runner for `watchos_unit_test` that runs a test bundle in the watchOS simulator.

rules_apple's own watchOS runner only fails (its xctestrunner hard-codes iOS), so the watchOS
simulator tests (WATCH_SIMULATOR_TESTS in scripts/modules.py) take this one. It runs a hostless
bundle with the simulator's `xctest` agent through `simctl spawn`, which runs Swift Testing's tests
as well as XCTest's, in a simulator of `device_type` on the watchOS version of Xcode's watchOS SDK
(test_runner.template.sh), made the first time and kept for later runs.
"""

load("@build_bazel_apple_support//xcode:providers.bzl", "XcodeVersionInfo", "XcodeVersionPropertiesInfo")
load("@rules_apple//apple:providers.bzl", "apple_provider")

def _watchos_simulator_test_runner_impl(ctx):
    xcode_config = ctx.attr._xcode_config
    xcode_version = str(xcode_config[XcodeVersionInfo].xcode_version())
    if not xcode_version:
        fail("No Xcode version in the build's Xcode configuration: is Xcode installed and selected (xcode-select -p)?")

    # The SDK the bundle builds against names the runtime it runs on, so a new Xcode moves both.
    os_version = str(xcode_config[XcodeVersionPropertiesInfo].default_watchos_sdk_version or "")
    if not os_version:
        fail("Xcode " + xcode_version + " names no watchOS SDK: install its watchOS platform (Settings > Components)")

    # The test rule fills the template's other placeholders (the bundle, the environment) with its
    # own expand_template, so only the simulator's are filled here.
    ctx.actions.expand_template(
        template = ctx.file._template,
        output = ctx.outputs.test_runner_template,
        substitutions = {
            "%(device_type)s": ctx.attr.device_type,
            "%(os_version)s": os_version,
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

watchos_simulator_test_runner = rule(
    implementation = _watchos_simulator_test_runner_impl,
    doc = "Runs a hostless `watchos_unit_test` bundle in a watchOS simulator of `device_type`, on the runtime of Xcode's watchOS SDK.",
    attrs = {
        "device_type": attr.string(
            mandatory = True,
            doc = "The simulator's device type, as `xcrun simctl list devicetypes` names it.",
        ),
        "_template": attr.label(
            default = Label("//tools/watchos:test_runner.template.sh"),
            allow_single_file = True,
        ),
        "_xcode_config": attr.label(
            default = configuration_field(name = "xcode_config_label", fragment = "apple"),
        ),
    },
    fragments = ["apple"],
    outputs = {"test_runner_template": "%{name}.sh"},
)
