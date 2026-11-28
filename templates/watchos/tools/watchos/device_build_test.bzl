"""A test that test bundles build and link for watchOS devices (arm64_32).

`watchos_device_build_test` builds `targets`, `watchos_unit_test`s, for a watchOS device: the
transition names `arm64_32` in `--watchos_cpus` (which rules_apple's bundling rules turn into the
platform) for this test's targets alone. It passes once they have built: no simulator runs code for
a device, so the build is the test. Building the test bundle links it, so a symbol that only a
32-bit device lacks fails here, where a library built alone would only compile. rules_apple's
`watchos_build_test` takes its architectures from `--watchos_cpus` on the command line, which would
move every watchOS target of the build (the simulator tests among them) to the device.
"""

def _device_impl(_settings, _attr):
    return {
        "//command_line_option:watchos_cpus": ["arm64_32"],
        "//command_line_option:platforms": [str(Label("@build_bazel_apple_support//platforms:watchos_arm64_32"))],
    }

_device = transition(
    implementation = _device_impl,
    inputs = [],
    outputs = ["//command_line_option:watchos_cpus", "//command_line_option:platforms"],
)

def _watchos_device_build_test_impl(ctx):
    script = ctx.actions.declare_file(ctx.label.name + ".sh")
    ctx.actions.write(script, "#!/bin/sh\n# The targets built and linked for the device; that is the test.\nexit 0\n", is_executable = True)

    # The built bundles as runfiles, so the test depends on building and linking every target.
    built = depset(transitive = [target[DefaultInfo].files for target in ctx.attr.targets])
    return [DefaultInfo(executable = script, runfiles = ctx.runfiles(transitive_files = built))]

watchos_device_build_test = rule(
    implementation = _watchos_device_build_test_impl,
    doc = "Passes once `targets`, watchOS test bundles, have built and linked for a watchOS device (arm64_32).",
    attrs = {
        "targets": attr.label_list(
            mandatory = True,
            allow_empty = False,
            cfg = _device,
            doc = "The `watchos_unit_test`s to build for the device, at their own `minimum_os_version`.",
        ),
    },
    test = True,
)
