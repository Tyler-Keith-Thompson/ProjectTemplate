"""The modules a test target's compile-time tests import under Bazel, laid out as SwiftPM lays them out.

pointfreeco/swift-compilation-testing's `assertCompilation` type-checks a snippet with the host's
`swiftc` and looks for the modules and macro plugins it may use in the directory that holds the test
binary, where SwiftPM builds every module. Bazel puts each module's outputs in its own package
instead, so `swift_compilation_testing_modules`, built in the test's package, fills that directory:

- `<Module>.swiftmodule`, a link to the swiftmodule of every Swift module `deps` reach, which the
  package finds through `-I` on the directory;
- `<Name>`, a link to the executable of every compiler plugin those modules load, once under the
  name of each module it holds, which the package loads with `-load-plugin-executable`;
- `<Module>.build/module.modulemap` for every clang module they reach (a C target of a SwiftPM
  package, such as DependencyInjection's DispatchInterpose), which the package passes as
  `-fmodule-map-file`, with links to the module's headers beside it.

A module map names its headers relative to its own directory. The package finds that directory by
the test binary's path: under `bazel-out` on macOS, in the runfiles tree on Linux, where the
original's relative paths lead nowhere. So the copy names each header by its path from the execution
root, worked out when the copy is made, and `<Module>.build/<that path>` links to the header: the
same relative path holds wherever the directory is.

With `ios_simulator_minimum_os` set, `deps` are built for the arm64 iOS simulator at that version, so
a snippet compiled for the simulator (`-target arm64-apple-ios<version>-simulator` against its SDK)
imports them, UIKit and code under `#if canImport(UIKit)` included. The links go in this package's
directory alone, so a test target's snippets compile for the host or for the simulator, never both:
a Mac module of the same name there would shadow the simulator's.

scripts/modules.py generates one, `<Target>Modules`, in the `data` of the swift_test of each test
target that depends on CompilationTesting, for the simulator when the target is in
IOS_COMPILATION_TESTS (docs/agents/compilation-tests.md).
"""

load("@rules_swift//swift:providers.bzl", "SwiftInfo")

# Copies module map $1 to $2, naming each relative path in it (`header "a.h"`, `umbrella header`,
# `private`, `textual` and `exclude header`, `umbrella "dir"`) by its path from the execution root,
# the action's working directory. `cd` without -P resolves `..` by the text of the path, so the
# result stays under the execution root rather than wherever its symlinks lead.
_REROOT = """map="$1"
directory="$(dirname "$map")"
while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
        *header\\ \\"[!/]*|*umbrella\\ \\"[!/]*)
            before="${line%%\\"*}"
            rest="${line#*\\"}"
            path="${rest%%\\"*}"
            after="${rest#*\\"}"
            if [ -d "$directory/$path" ]; then
                resolved="$(cd "$directory/$path" && pwd)"
            else
                resolved="$(cd "$directory/$(dirname "$path")" && pwd)/$(basename "$path")"
            fi
            line="$before\\"${resolved#"$PWD"/}\\"$after"
            ;;
    esac
    printf '%s\\n' "$line"
done < "$map" > "$2"
"""

def _swift_compilation_testing_modules_impl(ctx):
    modules = depset(transitive = [dep[SwiftInfo].transitive_modules for dep in ctx.attr.deps]).to_list()
    links = {}
    clang_modules = {}
    for module in modules:
        if module.swift:
            if module.swift.swiftmodule:
                links[module.name + ".swiftmodule"] = module.swift.swiftmodule
            for plugin in module.swift.plugins:
                for name in plugin.module_names.to_list():
                    links[name] = plugin.executable
        elif module.clang and hasattr(module.clang.module_map, "path"):
            # A Swift module's own clang module (its generated -Swift.h header) is skipped: the
            # package skips those too, and the swiftmodule stands for it.
            context = module.clang.compilation_context
            clang_modules[module.name] = (module.clang.module_map, context.headers.to_list() if context else [])
    files = []

    # Sorted, so the outputs and their order are the same on every build.
    for name, target in sorted(links.items()):
        link = ctx.actions.declare_file(name)
        ctx.actions.symlink(output = link, target_file = target, is_executable = not name.endswith(".swiftmodule"))
        files.append(link)
    for name, (module_map, headers) in sorted(clang_modules.items()):
        copy = ctx.actions.declare_file(name + ".build/module.modulemap")
        ctx.actions.run_shell(
            inputs = [module_map] + headers,
            outputs = [copy],
            command = _REROOT,
            arguments = [module_map.path, copy.path],
            mnemonic = "RerootModuleMap",
            progress_message = "Re-rooting the module map of %s for compile-time tests" % name,
        )
        files.append(copy)
        for header in headers:
            link = ctx.actions.declare_file(name + ".build/" + header.path)
            ctx.actions.symlink(output = link, target_file = header)
            files.append(link)
    return [DefaultInfo(files = depset(files), runfiles = ctx.runfiles(files = files))]

# The simulator's platform, which `deps` are built for when the snippets compile for it. The same
# transition as swift_compile_failure_test's (tools/compile_failure_test.bzl), repeated here rather
# than shared, since that file is every project's and this one only --compilation's.
_IOS_SIMULATOR_PLATFORM = str(Label("@build_bazel_apple_support//platforms:ios_sim_arm64"))

def _deps_platform_impl(settings, attr):
    if attr.ios_simulator_minimum_os:
        return {
            "//command_line_option:platforms": [_IOS_SIMULATOR_PLATFORM],
            "//command_line_option:ios_minimum_os": attr.ios_simulator_minimum_os,
        }
    return {
        "//command_line_option:platforms": settings["//command_line_option:platforms"],
        "//command_line_option:ios_minimum_os": settings["//command_line_option:ios_minimum_os"],
    }

# Builds deps for the simulator when the snippets compile for it, else leaves them as they are.
_deps_platform = transition(
    implementation = _deps_platform_impl,
    inputs = ["//command_line_option:platforms", "//command_line_option:ios_minimum_os"],
    outputs = ["//command_line_option:platforms", "//command_line_option:ios_minimum_os"],
)

swift_compilation_testing_modules = rule(
    implementation = _swift_compilation_testing_modules_impl,
    doc = "Lays out the swiftmodules, compiler plugins and clang modules `deps` reach in this package's output directory, beside a test binary built here, for swift-compilation-testing to find.",
    attrs = {
        "deps": attr.label_list(providers = [SwiftInfo], cfg = _deps_platform, doc = "The modules a snippet may import: the test target's own."),
        "ios_simulator_minimum_os": attr.string(doc = "The iOS version the snippets compile for in the arm64 simulator, against `deps` built for it, or empty for the host."),
    },
)
