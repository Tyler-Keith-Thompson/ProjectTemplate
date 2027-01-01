#!/usr/bin/env python3
"""Tests of template.py's add and remove, against a copy of this checkout committed in a scratch repository.

    python3 template_test.py

Each test makes a project the way bootstrap.sh would (a render, its generated files, a stamp, one
commit), changes it the way an owner might, runs template.py from the copy, and compares the result
with a fresh render. The copy includes uncommitted changes, so the tests check the working tree.
Like template.py, this file stays behind: bootstrap.sh leaves it out of projects.
"""
import importlib.util
import io
import contextlib
import json
import os
import pathlib
import plistlib
import re
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

TEMPLATE = pathlib.Path(__file__).resolve().parent
NAME = "Demo"
# A line in AGENTS.md's placeholder paragraph, far from what any option marks, and what a project
# writes there instead.
PLACEHOLDER = "<One paragraph: what Demo is, what it optimizes for, who uses it.>"
DESCRIPTION = "Demo greets people, quickly, for the people who need greeting."


def run(*command, cwd):
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True)


def git(*args, cwd):
    result = run("git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args, cwd=cwd)
    assert result.returncode == 0, f"git {' '.join(args)}: {result.stderr}"
    return result.stdout.strip()


def tree(root):
    """Every file under `root` but git's and the stamp, by path, as bytes."""
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path in root.rglob("*")
            if path.is_file() and ".git" not in path.relative_to(root).parts and path.name != ".template.json"}


class TemplateCommandTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = pathlib.Path(tempfile.mkdtemp(prefix="template-test-"))
        cls.template = cls.scratch / "ProjectTemplate"
        listed = git("ls-files", "-z", "--cached", "--others", "--exclude-standard", cwd=TEMPLATE).split("\0")
        for relative in filter(None, listed):
            source = TEMPLATE / relative
            if source.is_file() and not source.is_symlink():
                destination = cls.template / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
        git("init", "-q", "-b", "main", cwd=cls.template)
        git("add", "-A", cwd=cls.template)
        git("commit", "-q", "-m", "template", cwd=cls.template)
        cls.commit = git("rev-parse", "HEAD", cwd=cls.template)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.scratch)

    def render(self, directory, *flags):
        """The template rendered with `flags`, with the files scripts/modules.py generates."""
        result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", *flags, NAME, str(directory),
                     cwd=self.scratch)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = run(sys.executable, "scripts/modules.py", cwd=directory)
        self.assertEqual(result.returncode, 0, result.stderr)
        return directory

    def project(self, label, stamp, *flags):
        """A committed project rendered with `flags`, stamped with `stamp`'s options."""
        directory = self.render(self.scratch / label, *flags)
        stamp = {"commit": self.commit, "name": NAME, "type": "library", "benchmarks": False, "mutation": False,
                 "fuzz": False, "differential": False, "wasm": False, "explore": False, "views": False,
                 "examples": False, "performance": False, "fly": False, "database": False, "ci": True, "trunk": False,
                 **stamp}
        (directory / ".template.json").write_text(json.dumps(stamp, indent=2) + "\n")
        git("init", "-q", "-b", "main", cwd=directory)
        git("add", "-A", cwd=directory)
        git("commit", "-q", "-m", "project", cwd=directory)
        return directory

    def own_edits(self, project):
        """The project's own changes, committed: its description and a module of its own."""
        agents = project / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        own = project / "Sources" / "Greetings" / "Farewell.swift"
        own.write_text("public let farewell = \"Goodbye\"\n")
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "own edits", cwd=project)

    def template_py(self, *args):
        return run(sys.executable, str(self.template / "template.py"), *args, cwd=self.scratch)

    def test_remove_wasm_gives_a_fresh_render_without_it_plus_the_project_edits(self):
        project = self.project("remove-wasm", {"wasm": True}, "--library", "--wasm")
        self.own_edits(project)
        expected = self.render(self.scratch / "expected-no-wasm", "--library")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")
        expected_commits = git("rev-list", "--count", "HEAD", cwd=project)

        result = self.template_py("remove", str(project), "--wasm")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)
        stamp = json.loads((project / ".template.json").read_text())
        self.assertFalse(stamp["wasm"])
        self.assertEqual(stamp["commit"], self.commit)
        self.assertEqual(git("rev-list", "--count", "HEAD", cwd=project), expected_commits)
        self.assertTrue(git("status", "--porcelain", cwd=project))

    def test_remove_wasm_keeps_what_the_explorer_still_builds_for_wasi(self):
        project = self.project("remove-wasm-explore", {"wasm": True, "explore": True}, "--library", "--wasm", "--explore")
        expected = self.render(self.scratch / "expected-explore", "--library", "--explore")

        result = self.template_py("remove", str(project), "--wasm")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)
        self.assertIn("NON_WASI_PACKAGES = []", (project / "scripts" / "modules.py").read_text())
        self.assertFalse((project / "scripts" / "wasi_test.py").exists())

    def test_remove_refuses_an_option_the_stamp_lacks_and_changes_nothing(self):
        project = self.project("remove-absent", {}, "--library")
        expected_stamp = (project / ".template.json").read_text()

        result = self.template_py("remove", str(project), "--wasm")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("doesn't have --wasm", result.stderr)
        self.assertEqual(git("status", "--porcelain", cwd=project), "")
        self.assertEqual((project / ".template.json").read_text(), expected_stamp)

    def test_remove_refuses_ci_while_trunk_stays_on(self):
        project = self.project("remove-ci", {"trunk": True}, "--library", "--trunk")

        result = self.template_py("remove", str(project), "--ci")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("remove --trunk with it", result.stderr)
        self.assertEqual(git("status", "--porcelain", cwd=project), "")

    def test_add_wasm_gives_a_fresh_render_with_it_plus_the_project_edits(self):
        project = self.project("add-wasm", {}, "--library")
        self.own_edits(project)
        expected = self.render(self.scratch / "expected-wasm", "--library", "--wasm")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")

        result = self.template_py("add", str(project), "--wasm")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)
        self.assertTrue(json.loads((project / ".template.json").read_text())["wasm"])

    def test_add_ios_to_a_server_gives_a_fresh_render_with_it_plus_the_project_edits(self):
        project = self.project("add-ios", {"type": "server"}, "--server")
        self.own_edits(project)
        expected = self.render(self.scratch / "expected-ios", "--server", "--ios")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")

        result = self.template_py("add", str(project), "--ios")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)
        self.assertIn("Apps/Demo/BUILD.bazel", actual)
        self.assertIn("tools/test_host/BUILD.bazel", actual)
        self.assertIn("tools/ios.bzl", actual)
        self.assertTrue(json.loads((project / ".template.json").read_text())["ios"])

    def test_add_simulator_to_a_library_gives_a_fresh_render_with_it_plus_the_project_edits(self):
        project = self.project("add-simulator", {}, "--library")
        self.own_edits(project)
        expected = self.render(self.scratch / "expected-simulator", "--library", "--simulator")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")

        result = self.template_py("add", str(project), "--simulator")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)
        self.assertIn("tools/test_host/BUILD.bazel", actual)
        self.assertIn("tools/ios.bzl", actual)
        self.assertIn(b"--local_resources=simulator=1", actual[".bazelrc"])
        self.assertFalse(any(path.startswith("Apps/") for path in actual))
        stamp = json.loads((project / ".template.json").read_text())
        self.assertTrue(stamp["simulator"])
        self.assertFalse(stamp.get("ios", False))

    def test_simulator_comes_with_ios_so_add_and_remove_leave_it_to_ios(self):
        project = self.project("simulator-with-ios", {"ios": True}, "--library", "--ios")

        added = self.template_py("add", str(project), "--simulator")
        both = dict(json.loads((project / ".template.json").read_text()), simulator=True)
        (project / ".template.json").write_text(json.dumps(both, indent=2) + "\n")
        git("commit", "-q", "-am", "stamp both", cwd=project)
        removed = self.template_py("remove", str(project), "--simulator")

        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertIn("already has --simulator", added.stdout)
        self.assertNotEqual(removed.returncode, 0)
        self.assertIn("--ios brings --simulator's files too", removed.stderr)
        self.assertEqual(git("status", "--porcelain", cwd=project), "")

    def test_remove_simulator_deletes_the_generated_file_only_its_generator_wrote(self):
        project = self.project("remove-simulator", {"simulator": True}, "--library", "--simulator")
        self.own_edits(project)
        expected = self.render(self.scratch / "expected-no-simulator", "--library")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")
        self.assertTrue((project / "tools" / "ios.bzl").is_file())

        result = self.template_py("remove", str(project), "--simulator")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((project / "tools" / "ios.bzl").exists())
        self.assertIn("tools/ios.bzl (generated, and scripts/modules.py no longer writes it)", result.stdout)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)

    def test_a_failed_regeneration_keeps_every_generated_file_with_its_time(self):
        project = self.project("remove-simulator-failing", {"simulator": True}, "--library", "--simulator")
        modules = project / "scripts" / "modules.py"
        # It stops before writing anything, as a table check() refuses would.
        modules.write_text(modules.read_text().replace("\ndef main():\n", "\ndef main():\n    sys.exit(\"broken\")\n", 1))
        git("commit", "-q", "-am", "a broken table", cwd=project)
        ios = project / "tools" / "ios.bzl"
        expected = ios.stat().st_mtime_ns

        result = self.template_py("remove", str(project), "--simulator")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("scripts/modules.py failed", result.stdout)
        self.assertNotIn("no longer writes it", result.stdout)
        self.assertTrue(ios.is_file())
        actual = ios.stat().st_mtime_ns
        self.assertEqual(actual, expected)

    def test_add_simulator_refuses_a_type_it_doesnt_apply_to(self):
        project = self.project("add-simulator-mcp", {"type": "mcp"}, "--mcp")

        result = self.template_py("add", str(project), "--simulator")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--simulator doesn't apply to the mcp type", result.stderr)

    def test_add_skips_a_file_the_option_adds_to_a_sample_module_the_project_removed(self):
        project = self.project("add-performance-without-greetings", {}, "--library")
        shutil.rmtree(project / "Sources" / "Greetings")
        shutil.rmtree(project / "Tests" / "GreetingsTests")
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "the Greetings sample replaced", cwd=project)

        result = self.template_py("add", str(project), "--performance")

        self.assertIn("Tests/GreetingsTests/GreetingExitTests.swift (the template added it to Tests/GreetingsTests, "
                      "which this project removed)", result.stdout)
        # scripts/modules.py still lists Greetings here, so its generated files (BUILD.bazel, a stub
        # source) return; none of the template's own does.
        self.assertFalse((project / "Tests" / "GreetingsTests" / "GreetingExitTests.swift").exists())
        self.assertFalse((project / "Sources" / "Greetings" / "Greeting.swift").exists())

    def test_add_installs_a_file_the_option_adds_to_a_kept_directory_or_a_new_one(self):
        project = self.project("add-performance-and-benchmarks", {}, "--library")
        shutil.rmtree(project / "Sources" / "Greetings")
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "the Greetings module replaced, its tests kept", cwd=project)

        performance = self.template_py("add", str(project), "--performance")
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "performance", cwd=project)
        benchmarks = self.template_py("add", str(project), "--benchmarks")

        self.assertIn("Tests/GreetingsTests/GreetingExitTests.swift", performance.stdout)
        self.assertNotIn("which this project removed", performance.stdout)
        self.assertTrue((project / "Tests" / "GreetingsTests" / "GreetingExitTests.swift").is_file())
        self.assertNotIn("which this project removed", benchmarks.stdout)
        self.assertTrue((project / "Benchmarks" / "Package.swift").is_file())

    def test_add_ios_reports_what_the_project_had_already_copied_by_hand_as_duplicates(self):
        project = self.project("add-ios-by-hand", {"type": "server"}, "--server")
        load = 'load("//tools:ios.bzl", "IOS_PACKAGES", "SIMULATOR_TEST_PACKAGES")'
        build = project / "BUILD.bazel"
        build.write_text(load + "\n" + build.read_text())
        justfile = project / "justfile"
        justfile.write_text(justfile.read_text() + "\n[doc('Launch the iOS app')]\nrun-app:\n    {{BAZEL}} run //Apps/Demo\n")
        git("commit", "-q", "-am", "iOS pieces copied by hand", cwd=project)

        result = self.template_py("add", str(project), "--ios")

        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("DUPLICATES", result.stdout)
        self.assertIn(f"BUILD.bazel: {load}", result.stdout)
        self.assertIn("justfile: run-app:", result.stdout)
        self.assertIn("justfile: {{BAZEL}} run //Apps/Demo", result.stdout)
        self.assertEqual(build.read_text().count(load), 2)

    # The bullets every variant of docs/agents/code.md's Errors section keeps word for word.
    INVARIANT_BULLETS = (
        "- **Invariant-breaking mutations throw on the plain spelling** and change nothing, with one typed\n"
        "  error per invariant whose cases make a single `catch` exhaustive.\n"
        "- **Queries whose failure is the answer return a witness** (`findCycle() -> Cycle?`), not an\n"
        "  error.\n")
    TRAP_BULLETS = (
        "- **Plain spellings trap** on a precondition failure, like an `Array` subscript. They are the\n"
        "  fast path.\n"
        "- **`checked:` spellings throw** a typed, payload-free error (`Greeting(checkedName:)` throws\n"
        "  `EmptyName`). There are no nil-returning variants; `try?` gives `nil`.\n")

    def test_a_library_without_performance_throws_where_it_can_fail_and_never_traps(self):
        directory = self.render(self.scratch / "throwing-library", "--library")

        agents = (directory / "AGENTS.md").read_text()
        code = (directory / "docs" / "agents" / "code.md").read_text()
        features = (directory / "docs" / "agents" / "features.md").read_text()
        greeting = (directory / "Sources" / "Greetings" / "Greeting.swift").read_text()

        for phrase in ("checked:", "Plain spellings trap", "exit test", "Performance patterns"):
            for text in (agents.replace("Exit tests", ""), code, features):
                self.assertNotIn(phrase, text)
        for text in (agents, code):
            self.assertIn("- **Everything that can fail throws** a typed, payload-free error from its one spelling", text)
        self.assertIn("`--performance`", code)
        self.assertIn("   - every error the code throws, each from the input that causes it;\n", features)
        self.assertIn("Their conventions carry over: value types, typed errors, tests with Swift Testing.\n", code)
        self.assertIn("### Errors\n\n- **Everything that can fail throws**", code)
        self.assertIn(self.INVARIANT_BULLETS, code)
        self.assertIn("public init(name: String) throws(EmptyName) {", greeting)
        for absent in ("checkedName", "precondition(", "@inlinable", "@frozen"):
            self.assertNotIn(absent, greeting)
        self.assertFalse((directory / "Tests" / "GreetingsTests" / "GreetingExitTests.swift").exists())
        self.assertNotIn("precondition", (directory / "Tests" / "DemoTestSupport" / "Tags.swift").read_text())

    def test_a_library_with_performance_keeps_trap_and_checked_spellings_and_the_performance_patterns(self):
        directory = self.render(self.scratch / "performance-library", "--library", "--performance")
        template_code = git("show", "HEAD~0:docs/agents/code.md", cwd=self.template)

        agents = (directory / "AGENTS.md").read_text()
        code = (directory / "docs" / "agents" / "code.md").read_text()
        features = (directory / "docs" / "agents" / "features.md").read_text()
        tests = (directory / "docs" / "agents" / "tests.md").read_text()
        greeting = (directory / "Sources" / "Greetings" / "Greeting.swift").read_text()

        self.assertIn("### Errors\n\n" + self.TRAP_BULLETS + self.INVARIANT_BULLETS, code)
        self.assertIn("   - `checked:` spellings and their errors;\n   - exit tests for every trap;\n", features)
        self.assertIn("Their conventions carry over: value types, typed errors, `checked:` spellings that throw where\n"
                      "the plain spelling traps, tests with Swift Testing.\n", code)
        self.assertIn('("The checked spelling throws EmptyName for an empty name")', tests)
        self.assertIn("- **Plain spellings trap** on a precondition failure", agents)
        self.assertIn("`docs/agents/code.md` (Performance patterns)", agents)
        for text in (agents, code):
            self.assertNotIn("Everything that can fail throws", text)
            self.assertNotIn("performance:", text)
        patterns = code[code.index("### Performance patterns"):]
        self.assertIn("- Write overflow guards as comparisons (`x <= Int.max / 4`), not a discarded\n"
                      "  `multipliedReportingOverflow` result.\n", patterns)
        self.assertTrue(code.endswith("`multipliedReportingOverflow` result.\n"))
        self.assertIn("### Performance patterns", template_code)
        self.assertIn('precondition(!name.isEmpty, "A greeting needs a name")', greeting)
        self.assertIn("public init(checkedName name: String) throws(EmptyName) {", greeting)
        self.assertTrue((directory / "Tests" / "GreetingsTests" / "GreetingExitTests.swift").is_file())

    def test_performance_is_refused_for_a_type_that_doesnt_take_it(self):
        refused = {}
        for kind in ("mcp", "app", "embedded"):
            result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", f"--{kind}", "--performance",
                         NAME, str(self.scratch / f"performance-{kind}"), cwd=self.scratch)
            refused[kind] = (result.returncode != 0, "--performance applies to the library and server types only" in result.stderr)
        project = self.project("add-performance-mcp", {"type": "mcp"}, "--mcp")

        added = self.template_py("add", str(project), "--performance")

        self.assertEqual(refused, {kind: (True, True) for kind in refused})
        self.assertNotEqual(added.returncode, 0)
        self.assertIn("--performance doesn't apply to the mcp type", added.stderr)

    def test_update_notes_the_throwing_default_once_for_a_library_or_server_stamped_before_performance(self):
        notes = {}
        stamps = {}
        for kind in ("library", "server", "mcp"):
            project = self.project(f"update-before-performance-{kind}", {"type": kind}, f"--{kind}")
            path = project / ".template.json"
            stamp = json.loads(path.read_text())
            del stamp["performance"]
            path.write_text(json.dumps(stamp, indent=2) + "\n")
            git("commit", "-q", "-am", "a stamp from before --performance", cwd=project)
            readme = self.template / "README.md"
            readme.write_text(readme.read_text() + "\nA later template change.\n")
            git("commit", "-q", "-am", "later", cwd=self.template)
            try:
                first = self.template_py("update", str(project))
                git("add", "-A", cwd=project)
                git("commit", "-q", "-m", "update", cwd=project)
                readme.write_text(readme.read_text() + "\nAnother.\n")
                git("commit", "-q", "-am", "later still", cwd=self.template)
                second = self.template_py("update", str(project))
            finally:
                git("reset", "-q", "--hard", self.commit, cwd=self.template)
            notes[kind] = ("stamp predates --performance" in first.stderr, "stamp predates --performance" in second.stderr)
            stamps[kind] = json.loads(path.read_text()).get("performance")
            if kind == "library":
                self.assertIn("renders the throwing error convention by default", first.stderr)
                self.assertIn(f"./template.py add {project.resolve()} --performance", first.stderr)

        self.assertEqual(notes, {"library": (True, False), "server": (True, False), "mcp": (False, False)})
        self.assertEqual(stamps, {"library": False, "server": False, "mcp": None})

    def test_a_render_leaves_out_the_templates_own_readme_and_docs(self):
        directory = self.render(self.scratch / "own-docs", "--library")

        actual = tree(directory)

        self.assertIn(".github/workflows/CI.yml", actual)
        self.assertNotIn(".github/README.md", actual)
        self.assertEqual([path for path in actual if path.startswith(".github/docs/")], [])

    def test_agents_md_names_every_how_to_a_render_ships_and_an_options_how_to_ships_with_it_alone(self):
        plain = self.render(self.scratch / "how-tos-plain", "--library")
        types = [self.render(self.scratch / f"how-tos-{flags[0][2:]}-{len(flags)}", *flags)
                 for flags in (["--server"], ["--embedded"], ["--mcp"], ["--app"], ["--library", "--views"])]
        when = re.compile(r"Read `docs/agents/([\w-]+\.md)`[^.]*?\b(?:before|when)\b")
        full = self.render(self.scratch / "how-tos-full", "--library", "--wasm", "--benchmarks")
        marker = re.compile(r"<!--|\w:(?:line|begin|end)\b")

        for directory in (plain, full, *types):
            agents = (directory / "AGENTS.md").read_text()
            own = {"how-tos-server-1": "server.md", "how-tos-embedded-1": "firmware.md", "how-tos-mcp-1": "mcp.md",
                   "how-tos-app-1": "app.md", "how-tos-library-2": "views.md"}.get(directory.name)
            expected_read_when = {"code.md", "features.md", "commands.md"} | ({own} if own else set())
            self.assertLessEqual(expected_read_when, set(when.findall(agents)), directory.name)
            self.assertIn("`docs/agents/tests.md` before writing tests", agents)
            how_tos = sorted((directory / "docs" / "agents").glob("*.md"))
            self.assertTrue(how_tos)
            for how_to in how_tos:
                self.assertRegex(agents, rf"(?:docs/agents/|`){re.escape(how_to.name)}", how_to)
                self.assertIsNone(marker.search(how_to.read_text()), how_to)
            for named in re.findall(r"docs/agents/([\w-]+\.md)", agents):
                self.assertTrue((directory / "docs" / "agents" / named).is_file(), named)
        self.assertFalse((plain / "docs" / "agents" / "wasm.md").exists())
        self.assertFalse((plain / "docs" / "agents" / "benchmarks.md").exists())
        self.assertTrue((full / "docs" / "agents" / "wasm.md").is_file())
        self.assertTrue((full / "docs" / "agents" / "benchmarks.md").is_file())

    def test_the_agents_md_check_passes_under_its_budget_and_names_the_largest_sections_over_it(self):
        directory = self.render(self.scratch / "agents-md-budget", "--library")
        agents = directory / "AGENTS.md"
        check = directory / "tools" / "agents_md_test.py"
        budget = int(re.search(r"^BUDGET = ([\d_]+)$", check.read_text(), re.MULTILINE).group(1))
        module_line = "Sources/Demo/  é # not a heading\n"
        layout = "## Layout\n\n```\n" + module_line * (budget // len(module_line)) + "```\n"

        fresh = run("python3", "-I", str(check), cwd=directory)
        agents.write_text("x" * budget)
        at_budget = run("python3", "-I", str(check), cwd=directory)
        agents.write_text("# Demo\n\n" + layout + "\n## App\n\nShort.\n")
        over = run("python3", "-I", str(check), cwd=directory)

        self.assertLess(budget, 80_000)
        self.assertEqual(fresh.returncode, 0, fresh.stderr)
        self.assertEqual(at_budget.returncode, 0, at_budget.stderr)
        self.assertNotEqual(over.returncode, 0)
        self.assertIn(f"AGENTS.md has {len(agents.read_text()):,} characters; its budget is {budget:,}.", over.stderr)
        self.assertRegex(over.stderr, rf"Largest sections:\n +{len(layout) + 1:,}  ## Layout\n")
        self.assertIn("docs/agents/ or the module's DocC catalog", over.stderr)

    def test_every_types_agents_md_keeps_detail_out_and_fits_its_budget_with_the_most_options(self):
        options = ["--benchmarks", "--mutation", "--fuzz", "--differential", "--compilation", "--architecture"]
        renders = {
            "library": ["--library", *options, "--trunk", "--performance", "--wasm", "--explore", "--views", "--examples",
                        "--ios", "--simulator", "--watchos", "--tvos", "--visionos", "--android", "--windows"],
            "server": ["--server", *options, "--trunk", "--performance", "--ios", "--simulator", "--fly", "--database"],
            "embedded": ["--embedded", *options, "--trunk", "--wasm"],
            "mcp": ["--mcp", *options, "--trunk"],
            "app": ["--app", *options, "--watchos"]}
        expected_rule = ("Layout gives a module one line, and detail goes in `docs/agents/` or DocC. "
                         "`//tools:agents_md_test` fails when the file is over its budget.")
        expected_blank_rule = "Layout gives a module one line, and detail goes in the project's docs."

        fresh = self.render(self.scratch / "fresh-library-size", "--library")
        self.assertLessEqual(len((fresh / "AGENTS.md").read_text()), 12_000)
        for name, flags in renders.items():
            directory = self.render(self.scratch / f"most-options-{name}", *flags)
            actual = run("python3", "-I", str(directory / "tools" / "agents_md_test.py"), cwd=directory)
            self.assertEqual(actual.returncode, 0, name + actual.stderr)
            self.assertIn(expected_rule, " ".join((directory / "AGENTS.md").read_text().split()), name)
        blank = self.render_blank("blank-budget")
        self.assertIn(expected_blank_rule, " ".join((blank / "AGENTS.md").read_text().split()))

    def test_the_test_rules_order_tests_with_a_per_test_executor_and_keeps_the_process_wide_one_to_bazel_only_views(self):
        expected_rule = ("give each test its own serial executor (Afluent): "
                         "`let executor: QueueExecutor = .queue(label: \"<test>\")`")
        expected_conditions = ("only while the suite, the test and the reader closures are nonisolated "
                               "(an actor, `@MainActor` included, beats the preference) and nothing suspends "
                               "between a reader's gate and its read")
        expected_ban = "Don't use swift-concurrency-extras' `withMainSerialExecutor` in a target `swift test` runs"
        expected_app_reason = "safe here because Package.swift leaves these targets out: only Bazel runs them"
        renders = {flag: self.render(self.scratch / f"executor{flag}", flag) for flag in ("--library", "--server", "--app")}

        actual = {flag: " ".join((directory / "docs" / "agents" / "tests.md").read_text().split())
                  for flag, directory in renders.items()}
        app = " ".join((renders["--app"] / "docs" / "agents" / "app.md").read_text().split())

        for flag, tests in actual.items():
            self.assertIn(expected_rule, tests, flag)
            self.assertIn(expected_conditions, tests, flag)
            self.assertIn(expected_ban, tests, flag)
            self.assertIn("Never use `withMainSerialExecutor` in a target `swift test` runs",
                          (renders[flag] / "AGENTS.md").read_text(), flag)
        self.assertIn(expected_app_reason, app)
        self.assertIn("one process per target, and one suite at a time within it (`SERIAL_SUITES_ENV` in `scripts/modules.py`)",
                      app)
        self.assertNotIn(expected_app_reason, actual["--library"])
        self.assertNotIn(expected_app_reason, actual["--server"])

    def test_update_brings_in_a_new_how_to_and_keeps_the_projects_own_agents_md_section(self):
        # The template before it shipped module-graph.md: its how-to written inline in AGENTS.md.
        agents_md = self.template / "AGENTS.md"
        how_to = self.template / "docs" / "agents" / "module-graph.md"
        stock = agents_md.read_text()
        pointer = "- `module-graph.md`: modules, test targets, executables, external packages, mocks.\n"
        self.assertIn(pointer, stock)
        git("checkout", "-q", "-b", "before-how-tos", cwd=self.template)
        agents_md.write_text(stock.replace(pointer, how_to.read_text().split("## Modules and test targets\n\n", 1)[1]))
        how_to.unlink()
        for added in ("code.md", "tests.md", "features.md", "commands.md"):
            (self.template / "docs" / "agents" / added).unlink()
        git("commit", "-q", "-am", "before docs/agents/module-graph.md", cwd=self.template)
        before = git("rev-parse", "HEAD", cwd=self.template)
        result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--library", NAME,
                     str(self.scratch / "own-agents"), cwd=self.scratch)
        git("checkout", "-q", "main", cwd=self.template)
        self.assertEqual(result.returncode, 0, result.stderr)
        project = self.scratch / "own-agents"
        (project / ".template.json").write_text(json.dumps({"commit": before, "name": NAME, "type": "library"}) + "\n")
        own_section = "## Deploying\n\nThe owner deploys by hand; never deploy from an agent session.\n"
        project_agents = project / "AGENTS.md"
        project_agents.write_text(project_agents.read_text().replace(PLACEHOLDER, DESCRIPTION) + "\n" + own_section)
        git("init", "-q", "-b", "main", cwd=project)
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "project", cwd=project)
        expected = self.render(self.scratch / "own-agents-expected", "--library")

        result = self.template_py("update", str(project), "--to", self.commit)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual = project_agents.read_text()
        self.assertEqual((project / "docs" / "agents" / "module-graph.md").read_bytes(),
                         (expected / "docs" / "agents" / "module-graph.md").read_bytes())
        for added in ("code.md", "tests.md", "features.md", "commands.md"):
            self.assertEqual((project / "docs" / "agents" / added).read_bytes(),
                             (expected / "docs" / "agents" / added).read_bytes())
        self.assertIn("docs/agents/code.md", actual)
        self.assertIn(pointer, actual)
        self.assertNotIn("- Add a module: a row in `MODULES`", actual)
        self.assertTrue(actual.endswith(own_section), actual[-300:])
        self.assertIn(DESCRIPTION, actual)

    def test_a_missing_buildbuddy_key_warns_in_both_workflows_and_leaves_the_build_uncached(self):
        directory = self.render(self.scratch / "buildbuddy-warning", "--library")
        expected_warning = ("::warning::BUILDBUDDY_API_KEY is not set; Bazel runs without the remote cache "
                            "(run just ci-secrets)")

        for workflow in ("CI.yml", "docc.yml"):
            lines = (directory / ".github" / "workflows" / workflow).read_text().splitlines()
            start = lines.index("      - name: Configure the remote cache")
            run_line = next(i for i in range(start, len(lines)) if lines[i].strip() == "run: |")
            body = []
            for line in lines[run_line + 1:]:
                if line.strip() and not line.startswith(" " * 10):
                    break
                body.append(line[10:])
            script = "\n".join(body) + "\n"
            for key in ("", "secret-key"):
                with self.subTest(workflow=workflow, key=bool(key)):
                    home = pathlib.Path(tempfile.mkdtemp(dir=self.scratch))
                    environment = {**os.environ, "HOME": str(home), "BUILDBUDDY_API_KEY": key}

                    result = subprocess.run(["bash", "-e", "-c", script], cwd=home, env=environment,
                                            capture_output=True, text=True)

                    actual = (home / "user.bazelrc").read_text()
                    self.assertEqual(result.returncode, 0, result.stderr)
                    if key:
                        self.assertNotIn("::warning::", result.stdout)
                        self.assertIn("build --remote_cache=grpcs://remote.buildbuddy.io", actual)
                        self.assertIn("common --remote_header=x-buildbuddy-api-key=secret-key", actual)
                    else:
                        self.assertEqual(result.stdout.strip(), expected_warning)
                        self.assertNotIn("remote_cache=", actual)
                        self.assertNotIn("buildbuddy", actual)

    def test_the_docc_workflow_publishes_the_site_at_the_root_beside_a_docs_directory(self):
        directory = self.render(self.scratch / "docc-publish-dir", "--library")
        lines = (directory / ".github" / "workflows" / "docc.yml").read_text().splitlines()
        start = lines.index("      - name: Generate the combined documentation")
        body = []
        for line in lines[start + 2:]:
            if line.strip() and not line.startswith(" " * 10):
                break
            body.append(line[10:])
        script = "\n".join(body) + "\n"
        publish_dir = next(line.split(":", 1)[1].strip() for line in lines
                           if line.strip().startswith("publish_dir:"))
        workspace = pathlib.Path(tempfile.mkdtemp(dir=self.scratch))
        shutil.copytree(directory / "docs", workspace / "docs")
        (workspace / "bazel-bin" / "docs" / "documentation").mkdir(parents=True)
        (workspace / "bazel-bin" / "docs" / "documentation" / "index.html").write_text("site\n")
        tools = pathlib.Path(tempfile.mkdtemp(dir=self.scratch))
        (tools / "bazel").write_text("#!/bin/sh\nexit 0\n")
        (tools / "bazel").chmod(0o755)
        environment = {**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"}

        result = subprocess.run(["bash", "-e", "-c", script], cwd=workspace, env=environment,
                                capture_output=True, text=True)

        actual = sorted(path.name for path in (workspace / publish_dir).iterdir())
        self.assertTrue((directory / "docs" / "agents").is_dir())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(actual, ["documentation"])

    def test_a_render_without_ci_has_no_workflows(self):
        directory = self.render(self.scratch / "no-ci-workflows", "--library", "--no-ci")

        actual = tree(directory)

        self.assertEqual([path for path in actual if path.startswith(".github/workflows/")], [])

    def test_a_library_names_every_apple_sdk_once_and_other_types_name_none(self):
        expected_sdks = ["AppleTVOS", "AppleTVSimulator", "MacOSX", "WatchOS", "WatchSimulator", "XROS",
                         "XRSimulator", "iPhoneOS", "iPhoneSimulator"]
        found = {}

        for flags in (["--library"], ["--library", "--examples"], ["--server"], ["--mcp"], ["--embedded"], ["--app"]):
            directory = self.scratch / ("sdks" + "".join(flags))
            result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", *flags, NAME, str(directory),
                         cwd=self.scratch)
            self.assertEqual(result.returncode, 0, result.stderr)
            module = (directory / "MODULE.bazel").read_text()
            calls = re.findall(r"system_sdk\.configure_sdks\(names = \[(.*?)\]\)", module, re.DOTALL)
            found[" ".join(flags)] = [sorted(re.findall(r'"(\w+)"', call)) for call in calls]

        expected_library = [sorted(expected_sdks)]
        self.assertEqual(found, {"--library": expected_library, "--library --examples": expected_library,
                                 "--server": [], "--mcp": [], "--embedded": [], "--app": []})

    def test_a_render_leaves_out_the_template_only_ignore_line_and_ends_on_content(self):
        found = {}

        for flags in (["--library"], ["--library", "--explore", "--wasm"], ["--embedded"]):
            directory = self.scratch / ("ignore" + "".join(flags))
            result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", *flags, NAME, str(directory),
                         cwd=self.scratch)
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = (directory / ".bazelignore").read_text().split("\n")
            # (has the line, ends on a blank line), as split leaves "" after the final newline.
            found[" ".join(flags)] = ("templates" in lines, lines[-2] == "")

        self.assertEqual(found, {name: (False, False) for name in found})
        self.assertIn("templates", (self.template / ".bazelignore").read_text().split("\n"))

    def test_update_notes_template_changes_only_for_tracked_files(self):
        project = self.project("update-untracked", {}, "--library")
        untracked = self.template / ".kanban" / "board.json"
        readme = self.template / "README.md"
        original = readme.read_text()
        untracked.parent.mkdir(exist_ok=True)
        untracked.write_text("{}\n")
        note = "the template has uncommitted changes"
        try:
            with_untracked = self.template_py("update", str(project))
            readme.write_text(original + "\nA tracked change.\n")
            with_tracked = self.template_py("update", str(project))
        finally:
            readme.write_text(original)
            shutil.rmtree(untracked.parent)

        self.assertNotIn(note, with_untracked.stderr)
        self.assertIn(note, with_tracked.stderr)

    def test_update_notes_an_option_whose_files_the_project_has_but_its_stamp_lacks_and_still_updates(self):
        project = self.project("update-unstamped-fuzz", {}, "--library", "--fuzz")
        readme = self.template / "README.md"
        readme.write_text(readme.read_text() + "\nA later template change.\n")
        git("commit", "-q", "-am", "later", cwd=self.template)
        later = git("rev-parse", "HEAD", cwd=self.template)
        try:
            result = self.template_py("update", str(project))
        finally:
            git("reset", "-q", "--hard", self.commit, cwd=self.template)
        stamp = json.loads((project / ".template.json").read_text())

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("has the files of --fuzz, but its stamp has it off", result.stderr)
        self.assertIn(f"./template.py stamp {project.resolve()} --type library --fuzz --name {NAME} "
                      f"--commit {self.commit[:12]}", result.stderr)
        self.assertIn(f"./template.py add {project.resolve()} --fuzz", result.stderr)
        self.assertEqual(stamp["commit"], later)
        self.assertFalse(stamp["fuzz"])
        self.assertIn("A later template change.", (project / "README.md").read_text())
        self.assertTrue((project / "Fuzz").is_dir())

    def test_the_noted_stamp_command_records_the_option_and_status_flags_it_until_then(self):
        project = self.project("stamp-unstamped-ios", {"type": "server"}, "--server", "--ios")
        before = self.template_py("status", "--root", str(project.parent))

        restamp = self.template_py("stamp", str(project), "--type", "server", "--ios", "--name", NAME,
                                   "--commit", self.commit)
        after = self.template_py("status", "--root", str(project.parent))
        stamp = json.loads((project / ".template.json").read_text())

        self.assertEqual(restamp.returncode, 0, restamp.stderr)
        self.assertRegex(before.stdout, r"stamp-unstamped-ios .*has --ios --simulator's files, stamped without")
        self.assertNotRegex(after.stdout, r"stamp-unstamped-ios .*stamped without")
        self.assertTrue(stamp["ios"])

    def test_no_option_is_noted_for_a_fresh_render_of_any_type_stamped_as_rendered(self):
        spec = importlib.util.spec_from_file_location("template_under_test", self.template / "template.py")
        template = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(template)
        everywhere = ["benchmarks", "mutation", "fuzz", "differential", "architecture"]
        every_option = {
            "library": everywhere + ["wasm", "explore", "views", "examples", "ios", "simulator", "performance", "trunk", "windows"],
            "server": everywhere + ["ios", "simulator", "performance", "fly", "database", "trunk"],
            "embedded": everywhere + ["wasm", "trunk"],
            "mcp": everywhere + ["trunk"],
            "app": everywhere,
        }
        found = {}

        for kind, chosen in every_option.items():
            for label, on in (("plain", []), ("every-option", chosen)):
                directory = self.scratch / f"fresh-{kind}-{label}"
                result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", f"--{kind}",
                             *(f"--{feature}" for feature in on), NAME, str(directory), cwd=self.scratch)
                self.assertEqual(result.returncode, 0, result.stderr)
                stamp = {"commit": self.commit, "name": NAME, "type": kind,
                         **{feature: feature in on for feature in template.FEATURES if feature not in template.ON_BY_DEFAULT},
                         "ci": kind != "app", "swiftpm": True}
                found[f"{kind} {label}"] = template.unstamped_options(directory, stamp)
        for kind in ("mcp", "app"):
            directory = self.scratch / f"fresh-{kind}-no-swiftpm"
            result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", f"--{kind}", "--no-swiftpm",
                         NAME, str(directory), cwd=self.scratch)
            self.assertEqual(result.returncode, 0, result.stderr)
            stamp = {"commit": self.commit, "name": NAME, "type": kind,
                     **{feature: False for feature in template.FEATURES}, "ci": kind != "app"}
            found[f"{kind} no-swiftpm"] = template.unstamped_options(directory, stamp)

        self.assertEqual(found, {name: [] for name in found})

    def test_an_own_file_spelled_like_an_options_in_another_case_or_an_own_directory_is_not_noted(self):
        spec = importlib.util.spec_from_file_location("template_under_test", self.template / "template.py")
        template = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(template)
        directory = self.scratch / "own-workflow"
        (directory / ".github" / "workflows").mkdir(parents=True)
        (directory / ".github" / "workflows" / "ci.yml").write_text("name: ci\n")
        (directory / "Examples" / "Bootstrap").mkdir(parents=True)
        stamp = {"commit": self.commit, "name": NAME, "type": "library", "ci": False}

        actual = template.unstamped_options(directory, stamp)

        self.assertEqual(actual, [])

    def test_an_unstamped_option_the_stamped_commit_lacks_is_noted_as_update_then_add_not_stamp(self):
        bootstrap = self.template / "bootstrap.sh"
        original = bootstrap.read_text()
        bootstrap.write_text(original.replace("--simulator)", "--simulator-not-yet)"))
        git("commit", "-q", "-am", "before --simulator", cwd=self.template)
        before = git("rev-parse", "HEAD", cwd=self.template)
        bootstrap.write_text(original)
        git("commit", "-q", "-am", "--simulator", cwd=self.template)
        arrived = git("rev-parse", "HEAD", cwd=self.template)
        project = self.project("unstamped-too-old", {"commit": before}, "--library", "--simulator")
        try:
            result = self.template_py("update", str(project), "--to", before)
        finally:
            git("reset", "-q", "--hard", self.commit, cwd=self.template)

        self.assertIn("has the files of --simulator", result.stderr)
        self.assertNotIn("template.py stamp", result.stderr)
        self.assertIn(f"has no --simulator (from {arrived[:12]})", result.stderr)
        self.assertIn(f"./template.py update {project.resolve()} --to {arrived[:12]}", result.stderr)
        self.assertIn(f"./template.py add {project.resolve()} --simulator", result.stderr)

    def test_an_unstamped_option_the_stamped_commit_has_is_still_noted_as_stamp_or_add(self):
        project = self.project("unstamped-known", {}, "--library", "--simulator")

        result = self.template_py("update", str(project))

        self.assertIn(f"./template.py stamp {project.resolve()} --type library --simulator --name {NAME} "
                      f"--commit {self.commit[:12]}", result.stderr)
        self.assertIn(f"./template.py add {project.resolve()} --simulator", result.stderr)
        self.assertNotIn("can't be stamped or added there", result.stderr)

    def bootstrap_stamp(self, label):
        """A full bootstrap.sh run of a library into the scratch directory, with a stand-in `just` so it
        neither resolves nor tests; returns the stamp it wrote."""
        stand_ins = self.scratch / "stand-ins"
        stand_ins.mkdir(exist_ok=True)
        just = stand_ins / "just"
        just.write_text("#!/bin/sh\nexit 0\n")
        just.chmod(0o755)
        destination = self.scratch / label
        environment = dict(os.environ, PATH=f"{stand_ins}{os.pathsep}{os.environ['PATH']}")
        result = subprocess.run(["bash", str(self.template / "bootstrap.sh"), "--library", "--yes", NAME, str(destination)],
                                cwd=self.scratch, capture_output=True, text=True, env=environment)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads((destination / ".template.json").read_text())

    def test_bootstrap_stamps_modified_for_changes_that_reach_the_project_alone(self):
        left_out = self.template / ".kanban" / "board.json"
        copied = self.template / "PROBE.md"
        readme = self.template / "README.md"
        original = readme.read_text()
        left_out.parent.mkdir(exist_ok=True)
        left_out.write_text("{}\n")
        try:
            with_left_out = self.bootstrap_stamp("stamp-left-out")
            copied.write_text("probe\n")
            with_copied = self.bootstrap_stamp("stamp-copied")
            copied.unlink()
            readme.write_text(original + "\nA tracked change.\n")
            with_tracked = self.bootstrap_stamp("stamp-tracked")
        finally:
            readme.write_text(original)
            copied.unlink(missing_ok=True)
            shutil.rmtree(left_out.parent)

        self.assertNotIn("modified", with_left_out)
        self.assertTrue(with_copied.get("modified"))
        self.assertTrue(with_tracked.get("modified"))

    def test_a_conflicted_modules_py_is_reported_as_markers_to_resolve_not_a_traceback(self):
        spec = importlib.util.spec_from_file_location("template_under_test", self.template / "template.py")
        template = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(template)
        report = {name: [] for name in ("updated", "added", "removed", "merged", "conflicted", "duplicated",
                                        "kept", "skipped", "regenerated")}
        report["conflicted"].append("scripts/modules.py")
        failed = subprocess.CompletedProcess([], 1, "", 'Traceback (most recent call last):\n  File "scripts/modules.py", line 9\n    <<<<<<< project\nSyntaxError: invalid syntax\n')
        printed = io.StringIO()

        with contextlib.redirect_stdout(printed):
            status = template.print_report(report, failed)

        self.assertEqual(status, 1)
        self.assertIn("scripts/modules.py still holds conflict markers", printed.getvalue())
        self.assertIn("`just modules`", printed.getvalue())
        self.assertNotIn("Traceback", printed.getvalue())
        self.assertNotIn("SyntaxError", printed.getvalue())

    def test_add_ios_refuses_a_type_it_doesnt_apply_to(self):
        project = self.project("add-ios-mcp", {"type": "mcp"}, "--mcp")

        result = self.template_py("add", str(project), "--ios")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--ios doesn't apply to the mcp type", result.stderr)
        self.assertEqual(git("status", "--porcelain", cwd=project), "")

    def test_modules_without_ios_refuses_ios_modules_and_simulator_tests(self):
        directory = self.render(self.scratch / "no-ios", "--server")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        cases = [
            (original.replace("IOS_MODULES = []", 'IOS_MODULES = ["Greetings"]', 1), "IOS_MODULES needs tools/ios.bzl"),
            (original.replace('    ("AppTests", ["App", "vapor/VaporTesting"]),',
                              '    ("AppTests", ["App", "vapor/VaporTesting", "//tools/snapshots:BazelSnapshotTesting"]),', 1),
             "AppTests run in the iOS simulator"),
        ]
        for text, expected_message in cases:
            self.assertNotEqual(text, original)
            modules.write_text(text)

            result = run(sys.executable, "scripts/modules.py", cwd=directory)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn(expected_message, result.stderr)
            self.assertIn("./template.py add <project>", result.stderr)
            self.assertIn("--simulator", result.stderr)

    def test_a_simulator_only_test_target_is_incompatible_off_macos(self):
        directory = self.render(self.scratch / "ios-library", "--library", "--ios")
        modules = directory / "scripts" / "modules.py"
        text = modules.read_text()
        modules.write_text(text.replace("IOS_MODULES = []", 'IOS_MODULES = ["Screens"]', 1)
                           .replace("MODULES = [\n", 'MODULES = [\n    ("Screens", "App", "Screens.", ["Greetings"]),\n', 1)
                           .replace("TEST_TARGETS = [\n", 'TEST_TARGETS = [\n    ("ScreensTests", ["Screens"]),\n', 1))
        for path in ("Sources/Screens/Screens.swift", "Tests/ScreensTests/ScreensTests.swift"):
            (directory / path).parent.mkdir(parents=True, exist_ok=True)
            (directory / path).write_text("import Foundation\n")

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (directory / "Tests" / "ScreensTests" / "BUILD.bazel").read_text()
        self.assertIn('"@platforms//os:macos": [],', build.split("ios_unit_test(")[1])
        self.assertIn('"Sources/Screens"', (directory / "tools" / "ios.bzl").read_text())
        self.assertIn('"Tests/ScreensTests"', (directory / "tools" / "ios.bzl").read_text())

    def test_a_simulator_test_target_in_performance_tests_takes_only_its_debug_tests_into_the_simulator(self):
        directory = self.render(self.scratch / "simulator-performance", "--library", "--simulator")
        modules = directory / "scripts" / "modules.py"
        performance = directory / "Tests" / "GreetingsTests" / "Performance"
        performance.mkdir()
        (performance / "GreetingSpeedTests.swift").write_text("import Testing\n")
        modules.write_text(modules.read_text()
                           .replace("SIMULATOR_TESTS = []", 'SIMULATOR_TESTS = ["GreetingsTests"]', 1)
                           .replace("PERFORMANCE_TESTS = [\n", 'PERFORMANCE_TESTS = [\n    "GreetingsTests",\n', 1))
        expected_debug_srcs = 'glob(["**/*.swift"], exclude = ["Performance/**"])'

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        debug, speed = build.split("# The speed-reliant tests")
        self.assertIn(expected_debug_srcs, debug)
        self.assertIn('name = "GreetingsTestsSimulator",', debug)
        self.assertIn("ios_unit_test(", debug)
        self.assertIn('glob(["Performance/**/*.swift"])', speed)
        self.assertIn('name = "GreetingsPerformanceTests",', speed)
        self.assertNotIn("ios_unit_test(", speed)
        self.assertNotIn("Simulator", speed)

    def test_add_watchos_to_a_library_gives_a_fresh_render_with_it_plus_the_project_edits(self):
        project = self.project("add-watchos", {}, "--library")
        self.own_edits(project)
        expected = self.render(self.scratch / "expected-watchos", "--library", "--watchos")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")

        result = self.template_py("add", str(project), "--watchos")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)
        self.assertIn("tools/watchos/BUILD.bazel", actual)
        self.assertIn("tools/apple_simulator/test_runner.bzl", actual)
        self.assertNotIn("tools/tvos/BUILD.bazel", actual)
        self.assertNotIn("tools/test_host/BUILD.bazel", actual)
        self.assertIn(b"--local_resources=simulator=1", actual[".bazelrc"])
        self.assertIn(b'WATCH_SIMULATOR_TESTS = ["GreetingsTests"]', actual["scripts/modules.py"])
        self.assertTrue(json.loads((project / ".template.json").read_text())["watchos"])

    def test_android_renders_an_app_whose_jni_names_match_its_kotlin_and_its_library(self):
        directory = self.render(self.scratch / "android-library", "--library", "--android")
        lower = NAME.lower()

        kotlin = directory / "Android" / "app" / "src" / "main" / "kotlin" / "com" / "example" / lower
        greetings = (kotlin / "Greetings.kt").read_text()
        swift = (directory / "Android" / "Swift" / "Sources" / f"{NAME}Android" / "Greet.swift").read_text()
        gradle = (directory / "Android" / "app" / "build.gradle.kts").read_text()

        self.assertIn(f"package com.example.{lower}\n", greetings)
        self.assertIn(f'System.loadLibrary("{NAME}Android")', greetings)
        self.assertIn(f'@_cdecl("Java_com_example_{lower}_Greetings_greet")', swift)
        self.assertIn(f'namespace = "com.example.{lower}"', gradle)
        self.assertIn(f'.library(name: "{NAME}Android", type: .dynamic',
                      (directory / "Android" / "Swift" / "Package.swift").read_text())
        self.assertIn(f'PROJECT = "{NAME}"', (directory / "scripts" / "android.py").read_text())
        self.assertTrue((directory / "Android" / "app" / "src" / "androidTest" / "kotlin" / "com" / "example" / lower
                         / "GreetingsTest.kt").is_file())
        self.assertTrue(os.access(directory / "Android" / "gradlew", os.X_OK))
        # The wrapper's jar is copied as it is, never through the renaming.
        self.assertEqual((directory / "Android" / "gradle" / "wrapper" / "gradle-wrapper.jar").read_bytes(),
                         (self.template / "templates" / "android" / "Android" / "gradle" / "wrapper" / "gradle-wrapper.jar").read_bytes())
        self.assertIn("distributionSha256Sum=", (directory / "Android" / "gradle" / "wrapper" / "gradle-wrapper.properties").read_text())
        self.assertIn("\nAndroid\n", (directory / ".bazelignore").read_text())
        self.assertIn("/Android/app/build/", (directory / ".gitignore").read_text())
        # JNI's types come from the Swift SDK's own `jni` module, and the Swift half's pins aren't committed.
        self.assertIn("import jni\n", swift)
        self.assertFalse((directory / "Android" / "Swift" / "Sources" / "CJNI").exists())
        self.assertNotIn("CJNI", (directory / "Android" / "Swift" / "Package.swift").read_text())
        self.assertIn("\n/Android/Swift/Package.resolved\n", (directory / ".gitignore").read_text())
        self.assertIn("android-test *args", (directory / "justfile").read_text())
        self.assertIn("Android/", (directory / "AGENTS.md").read_text())
        self.assertTrue((directory / "docs" / "agents" / "android.md").is_file())

    def test_a_library_without_android_renders_none_of_it(self):
        directory = self.render(self.scratch / "no-android-library", "--library")

        rendered = tree(directory)

        self.assertFalse([path for path in rendered if path.startswith("Android/") or "android" in path.lower()])
        for path in ["justfile", "AGENTS.md", ".gitignore", ".bazelignore"]:
            self.assertNotIn(b"android", rendered[path].lower(), path)

    def test_a_library_for_other_apple_platforms_documents_each_ones_symbol_graph_on_macos(self):
        directory = self.render(self.scratch / "apple-docs-library", "--library", "--simulator", "--watchos")

        build = (directory / "Sources" / "Greetings" / "BUILD.bazel").read_text()
        modules = (directory / "scripts" / "modules.py").read_text()
        docc = (directory / "tools" / "docc.bzl").read_text()
        workflow = (directory / ".github" / "workflows" / "docc.yml").read_text()

        self.assertIn('load("//tools:docc.bzl", "docc_archive", "docc_symbol_graph")\n', build)
        self.assertIn(
            "    platform_symbol_graphs = select({\n"
            '        "@platforms//os:macos": [\n'
            '            ":GreetingsIOSSymbolGraph",\n'
            '            ":GreetingsWatchOSSymbolGraph",\n'
            "        ],\n"
            '        "//conditions:default": [],\n'
            "    }),\n", build)
        self.assertIn(
            "docc_symbol_graph(\n"
            '    name = "GreetingsIOSSymbolGraph",\n'
            '    module = ":Greetings",\n'
            '    platform = "ios",\n'
            '    minimum_os_version = "18.0",\n'
            '    tags = ["manual"],\n'
            ")\n", build)
        self.assertIn('    name = "GreetingsWatchOSSymbolGraph",\n', build)
        self.assertIn(
            "DOCS_PLATFORMS = [\n"
            '    ("ios", "IOS", IOS_MINIMUM),\n'
            '    ("watchos", "WatchOS", WATCHOS_MINIMUM),\n'
            "]\n", modules)
        self.assertIn("\ndocc_symbol_graph = rule(\n", docc)
        self.assertIn('    args.add("--additional-symbol-graph-dir", symbol_graph_dirs.path)\n', docc)
        self.assertNotIn("#|", docc)
        self.assertTrue((directory / "tools" / "docc_platforms" / "docc_platforms_test.py").is_file())
        self.assertIn("    runs-on: xcode-27\n", workflow)
        self.assertIn("      - name: Select Xcode\n", workflow)
        self.assertNotIn("swift-bazel", workflow)

    def test_a_visionos_symbol_graph_takes_visionos_minimum_and_every_platform_graph_its_platform_type(self):
        directory = self.render(self.scratch / "apple-docs-visionos", "--library", "--visionos")

        build = (directory / "Sources" / "Greetings" / "BUILD.bazel").read_text()
        modules = (directory / "scripts" / "modules.py").read_text()
        docc = (directory / "tools" / "docc.bzl").read_text()

        self.assertIn(
            "docc_symbol_graph(\n"
            '    name = "GreetingsVisionOSSymbolGraph",\n'
            '    module = ":Greetings",\n'
            '    platform = "visionos",\n'
            '    minimum_os_version = "2.0",\n'
            '    tags = ["manual"],\n'
            ")\n", build)
        self.assertNotIn("GreetingsIOSSymbolGraph", build)
        self.assertIn('    ("visionos", "VisionOS", VISIONOS_MINIMUM),\n', modules)
        self.assertIn('    "visionos": ("visionos_arm64", "//command_line_option:minimum_os_version"),\n', docc)
        self.assertIn('    result["//command_line_option:apple_platform_type"] = attr.platform\n', docc)
        self.assertIn('    outputs = ["//command_line_option:apple_platform_type", "//command_line_option:platforms"] + _MINIMUM_OS_FLAGS,\n', docc)
        self.assertNotIn("takes no minimum_os_version", docc)

    def test_a_mac_only_library_and_a_server_document_the_host_alone_on_linux(self):
        for label, flags in [("host-docs-library", ["--library"]), ("host-docs-server", ["--server", "--simulator"])]:
            directory = self.render(self.scratch / label, *flags)

            rendered = tree(directory)
            workflow = rendered[".github/workflows/docc.yml"].decode()

            self.assertFalse([path for path in rendered if path.startswith("tools/docc_platforms/")], label)
            for path, text in rendered.items():
                self.assertNotIn(b"platform_symbol_graphs", text, f"{label}: {path}")
                self.assertNotIn(b"DoccSymbolGraphInfo", text, f"{label}: {path}")
                self.assertNotIn(b"DOCS_PLATFORMS", text, f"{label}: {path}")
            self.assertIn("    runs-on: ubuntu-26.04-arm\n    # Swift with Bazel", workflow, label)
            self.assertNotIn("xcode-27", workflow, label)
            self.assertNotIn("Check the toolchain's Swift", workflow, label)

    def test_the_macos_docs_job_runs_where_xcode_has_swift_and_fails_early_below_it(self):
        found = {}
        for label, flags in [("swift-check-views", ["--library", "--views"]), ("swift-check-simulator", ["--library", "--simulator"])]:
            directory = self.render(self.scratch / label, *flags)
            workflow = (directory / ".github" / "workflows" / "docc.yml").read_text()
            self.assertIn("    runs-on: xcode-27\n", workflow, label)
            self.assertIn("      - name: Check the toolchain's Swift\n", workflow, label)
            self.assertLess(workflow.index("Check the toolchain's Swift"), workflow.index("bazel test //:package_swift_test"), label)
            script = re.search(r"python3 - <<'PY'\n(.*?)\n *PY\n", workflow, re.DOTALL).group(1)
            script = "\n".join(line.removeprefix("          ") for line in script.splitlines())
            for swift in ["6.4.2", "6.3.3", "7.0", None]:
                tools = self.scratch / label / f"tools-{swift}"
                tools.mkdir()
                version = f"Apple Swift version {swift} (swiftlang-1)" if swift else "swift-driver version: 1.0"
                (tools / "xcrun").write_text(f"#!/bin/bash\necho 'swift-driver version: 1.168.6 {version}'\n")
                (tools / "xcodebuild").write_text("#!/bin/bash\necho 'Xcode 26.6'\necho 'Build version 17F113'\n")
                for tool in ["xcrun", "xcodebuild"]:
                    (tools / tool).chmod(0o755)
                found[(label, swift)] = subprocess.run([sys.executable, "-c", script], cwd=directory, capture_output=True, text=True,
                                                       env={**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"})

        for (label, swift), result in found.items():
            if swift in ("6.4.2", "7.0"):
                self.assertEqual(result.returncode, 0, f"{label} {swift}: {result.stdout}{result.stderr}")
                self.assertIn(f"Xcode 26.6: Swift {swift}, SWIFT 6.4", result.stdout)
            else:
                self.assertEqual(result.returncode, 1, f"{label} {swift}: {result.stdout}{result.stderr}")
                installed = swift or "(none in `swift --version`)"
                self.assertIn(f"::error::Xcode 26.6 has Swift {installed}, below SWIFT 6.4", result.stdout)

    def test_add_android_to_a_library_gives_a_fresh_render_with_it_plus_the_project_edits(self):
        project = self.project("add-android", {}, "--library")
        self.own_edits(project)
        expected = self.render(self.scratch / "expected-android", "--library", "--android")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")

        result = self.template_py("add", str(project), "--android")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)
        self.assertIn(f"Android/app/src/main/kotlin/com/example/{NAME.lower()}/MainActivity.kt", actual)
        self.assertTrue(json.loads((project / ".template.json").read_text())["android"])

    def test_android_refuses_a_type_it_doesnt_apply_to(self):
        result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--server", "--android", NAME,
                     str(self.scratch / "android-server"), cwd=self.scratch)
        project = self.project("add-android-server", {"type": "server"}, "--server")

        added = self.template_py("add", str(project), "--android")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--android applies to the library type only", result.stderr)
        self.assertNotEqual(added.returncode, 0)
        self.assertIn("--android doesn't apply to the server type", added.stderr)

    def android_script(self, directory, libraries):
        """The rendered scripts/android.py against stand-ins: swiftly and swift, each noting its call in
        `directory`/calls, whose build writes `libraries`
        ({name: [what it loads]}) with the app's library among them, an NDK whose llvm-readelf reads
        what each loads from a file beside it, and a Swift SDK holding the rest. Returns the script
        and its environment."""
        rendered = self.render(directory / "project", "--library", "--android")
        home, products = directory / "home", directory / "products"
        runtime = (home / ".swiftpm" / "swift-sdks" / "swift-6.4.3-RELEASE_android.artifactbundle" / "swift-android"
                   / "swift-resources" / "usr" / "lib" / "swift-aarch64" / "android")
        ndk = directory / "ndk"
        prebuilt = ndk / "toolchains" / "llvm" / "prebuilt" / "darwin-x86_64"
        sysroot = prebuilt / "sysroot" / "usr" / "lib" / "aarch64-linux-android"
        bin_directory = directory / "bin"
        for folder in [runtime, products, sysroot, prebuilt / "bin", bin_directory]:
            folder.mkdir(parents=True, exist_ok=True)
        for name, loads in libraries.items():
            folder = products if name == f"lib{NAME}Android.so" else sysroot if name == "libc++_shared.so" else runtime
            (folder / name).write_text(name)
            (folder / f"{name}.needed").write_text("".join(f"{load}\n" for load in loads))
        (prebuilt / "bin" / "llvm-readelf").write_text(
            "#!/bin/bash\nwhile read -r name; do echo \" 0x01 (NEEDED) Shared library: [$name]\"; done < \"$2.needed\"\n")
        for tool in ["swiftly", "swift"]:
            (bin_directory / tool).write_text(
                f"#!/bin/bash\necho {tool} >> '{directory / 'calls'}'\n"
                f"case \"$*\" in *--show-bin-path*) echo '{products}' ;; *) echo built ;; esac\n")
        for tool in [prebuilt / "bin" / "llvm-readelf", bin_directory / "swiftly", bin_directory / "swift"]:
            tool.chmod(0o755)
        environment = {**os.environ, "HOME": str(home), "ANDROID_NDK_HOME": str(ndk),
                       "PATH": f"{bin_directory}:{os.environ['PATH']}"}
        return rendered / "scripts" / "android.py", environment

    def test_the_swift_half_carries_what_its_library_loads_transitively_but_not_androids_own(self):
        directory = self.scratch / "android-swift"
        script, environment = self.android_script(directory, {
            f"lib{NAME}Android.so": ["libswiftCore.so", "libswift_Concurrency.so", "libc.so", "liblog.so"],
            "libswiftCore.so": ["libc++_shared.so", "libm.so"],
            "libswift_Concurrency.so": ["libswiftCore.so", "libdispatch.so"],
            "libdispatch.so": ["libBlocksRuntime.so"],
            "libBlocksRuntime.so": [],
            "libc++_shared.so": [],
        })
        output = directory / "jniLibs"

        result = subprocess.run([sys.executable, str(script), "swift", str(output)], capture_output=True, text=True, env=environment)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        expected = sorted([f"lib{NAME}Android.so", "libswiftCore.so", "libswift_Concurrency.so", "libdispatch.so",
                           "libBlocksRuntime.so", "libc++_shared.so"])
        self.assertEqual(sorted(path.name for path in (output / "arm64-v8a").iterdir()), expected)

    def test_the_swift_half_names_a_library_it_loads_that_nothing_has(self):
        directory = self.scratch / "android-swift-missing"
        script, environment = self.android_script(directory, {
            f"lib{NAME}Android.so": ["libswiftCore.so", "libFoundationEssentials.so"],
            "libswiftCore.so": [],
        })

        result = subprocess.run([sys.executable, str(script), "swift", str(directory / "jniLibs")],
                                capture_output=True, text=True, env=environment)

        self.assertEqual(result.returncode, 1)
        self.assertIn("libFoundationEssentials.so, which the app loads, is in neither", result.stderr)

    def test_the_swift_half_builds_with_the_swift_on_the_path_without_swiftly(self):
        directory = self.scratch / "android-swift-no-swiftly"
        script, environment = self.android_script(directory, {
            f"lib{NAME}Android.so": ["libswiftCore.so"],
            "libswiftCore.so": [],
        })
        output = directory / "jniLibs"

        result = subprocess.run([sys.executable, str(script), "swift", "--no-swiftly", str(output)],
                                capture_output=True, text=True, env=environment)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(sorted(path.name for path in (output / "arm64-v8a").iterdir()),
                         sorted([f"lib{NAME}Android.so", "libswiftCore.so"]))
        self.assertEqual((directory / "calls").read_text().split(), ["swift", "swift"])

    def test_android_with_ci_renders_a_job_building_the_swift_half_that_ci_calls_and_trunk_requires(self):
        directory = self.render(self.scratch / "android-ci-library", "--library", "--android", "--trunk")
        modules = (directory / "scripts" / "modules.py").read_text()
        swift = re.search(r'^SWIFT_TOOLCHAIN = "([^"]*)"$', modules, re.MULTILINE).group(1)

        workflow = (directory / ".github" / "workflows" / "Android.yml").read_text()
        ci = (directory / ".github" / "workflows" / "CI.yml").read_text()

        # The NDK's Linux build is x86_64 alone, so the job isn't on the arm runners the others use.
        self.assertIn("    runs-on: ubuntu-26.04\n", workflow)
        self.assertIn(f"    container: swift:{swift}\n", workflow)
        self.assertIn(f"/swift-{swift}-RELEASE_android.artifactbundle.tar.gz\n", workflow)
        self.assertEqual(len(re.search(r"ANDROID_SDK_SHA256: (\w+)", workflow).group(1)), 64)
        self.assertEqual(len(re.search(r"NDK_SHA256: (\w+)", workflow).group(1)), 64)
        self.assertIn('echo "$NDK_SHA256  /tmp/ndk.zip" | sha256sum -c -\n', workflow)
        self.assertIn("setup-android-sdk.sh", workflow)
        # A container job's HOME (/github/home) isn't the passwd home SwiftPM installs under, so
        # $HOME/.swiftpm is linked to it before the SDK is installed.
        link = ('          SWIFTPM_HOME="$(getent passwd "$(id -u)" | cut -d: -f6)/.swiftpm"\n'
                '          mkdir -p "$SWIFTPM_HOME"\n'
                '          [ "$HOME/.swiftpm" -ef "$SWIFTPM_HOME" ] || ln -sfn "$SWIFTPM_HOME" "$HOME/.swiftpm"\n')
        self.assertIn(link, workflow)
        self.assertLess(workflow.index(link), workflow.index("swift sdk install"))
        self.assertIn("        run: python3 -u scripts/android.py swift --no-swiftly .build/android/jniLibs\n", workflow)
        self.assertIn("  android:\n    name: Android\n    uses: ./.github/workflows/Android.yml\n", ci)
        self.assertIn("    - Android / Swift for Android\n", (directory / ".trunk" / "trunk.yaml").read_text())
        self.assertIn('    "scripts/android.py",\n', modules)
        self.assertIn(".github/workflows/Android.yml", (directory / "docs" / "agents" / "android.md").read_text())
        self.assertIn(".github/workflows/Android.yml", (directory / "docs" / "agents" / "commands.md").read_text())
        self.assertIn("ANDROID_SDK_SHA256", (directory / "docs" / "agents" / "swift-version.md").read_text())

    def test_android_without_ci_renders_no_workflow_and_no_mention_of_one(self):
        directory = self.render(self.scratch / "android-no-ci-library", "--library", "--android", "--no-ci")

        rendered = tree(directory)

        self.assertFalse([path for path in rendered if path.startswith(".github/")])
        for path, text in rendered.items():
            self.assertNotIn(b"Android.yml", text, path)
            self.assertNotIn(b"ANDROID_SDK_SHA256", text, path)

    def test_android_tests_without_a_device_or_the_emulator_say_how_to_make_one(self):
        directory = self.scratch / "android-no-device"
        rendered = self.render(directory / "project", "--library", "--android")
        sdk = directory / "sdk"
        for tool, body in [("platform-tools/adb", "echo 'List of devices attached'"),
                           ("emulator/emulator", "echo other")]:
            (sdk / tool).parent.mkdir(parents=True, exist_ok=True)
            (sdk / tool).write_text(f"#!/bin/bash\n{body}\n")
            (sdk / tool).chmod(0o755)

        result = subprocess.run([sys.executable, str(rendered / "scripts" / "android.py"), "test"], capture_output=True,
                                text=True, env={**os.environ, "ANDROID_HOME": str(sdk)})

        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"No device on adb and no emulator '{NAME.lower()}' (emulator -list-avds: other)", result.stderr)

    def bootstrap_blank(self, label):
        """A full bootstrap.sh run of the blank type into the scratch directory; returns its directory."""
        destination = self.scratch / label
        result = run("bash", str(self.template / "bootstrap.sh"), "--blank", "--yes", NAME, str(destination),
                     cwd=self.scratch)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return destination

    def test_blank_renders_the_agent_setup_alone_with_no_marker_and_no_swift(self):
        expected_files = [".claude/settings.json", ".gitignore", ".template.json", "AGENTS.md", "CLAUDE.md", "LICENSE",
                          "README.md", "justfile", "scripts/building_blocks.py", "tools/load-gate"]
        marker = re.compile(r"(?:#|//|<!--)\s*!?\w+:(?:begin|end|line)\b|^\s*(?:#|//)\|", re.MULTILINE)
        swift = re.compile(r"swift|bazel|package\.swift|modules\.py|greeting", re.IGNORECASE)

        directory = self.bootstrap_blank("blank")

        actual_files = sorted(path.relative_to(directory).as_posix() for path in directory.rglob("*")
                              if path.is_file() and ".git" not in path.relative_to(directory).parts)
        self.assertEqual(actual_files, expected_files)
        for relative in expected_files:
            self.assertIsNone(marker.search((directory / relative).read_text()), relative)
        for relative in ["AGENTS.md", "CLAUDE.md", "README.md", "justfile", ".gitignore", ".claude/settings.json"]:
            self.assertIsNone(swift.search((directory / relative).read_text()), relative)
        self.assertTrue((directory / ".git").is_dir())

    def test_blank_agents_md_keeps_the_language_neutral_rules(self):
        expected_sections = ["## Making decisions (*default*)", "Every shell command gets a timeout.",
                             "`tools/load-gate` (a Claude Code hook)", "## Building blocks", "### Pushing",
                             "### Code (*default*)", "### Tests (*default*)", "### Docs (*default*)",
                             "### Git (*default*)", "Commit message style: `[main] - <summary>`.",
                             "`humanizer` skill", "No history (\"previously\", \"renamed\")"]
        swift_only = ["## Module graph", "## API conventions", "### Seams and composition", "### What to run",
                      "### Adding a feature", "Mockable", "DocC", "just test"]

        directory = self.render_blank("blank-agents")

        actual = (directory / "AGENTS.md").read_text()
        for section in expected_sections:
            self.assertIn(section, actual)
        for section in swift_only:
            self.assertNotIn(section, actual)
        self.assertNotIn("docs/agents", actual)

    def render_blank(self, label):
        directory = self.scratch / label
        result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--blank", NAME, str(directory),
                     cwd=self.scratch)
        self.assertEqual(result.returncode, 0, result.stderr)
        return directory

    @unittest.skipUnless(shutil.which("just"), "just isn't installed")
    def test_the_templates_own_justfile_parses(self):
        result = run("just", "--justfile", str(TEMPLATE / "justfile"), "--list", cwd=TEMPLATE)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"(?m)^ +modules +# Regenerate Package.swift and every BUILD.bazel")

    def test_blank_settings_keep_the_hooks_and_drop_the_swift_builds_permissions(self):
        template_settings = json.loads((self.template / ".claude" / "settings.json").read_text())
        expected_allow = ["Bash(just *)", "Bash(git status *)", "Bash(git diff *)", "Bash(git log *)",
                          "Bash(tools/load-gate --wait *)"]

        directory = self.render_blank("blank-settings")

        actual = json.loads((directory / ".claude" / "settings.json").read_text())
        self.assertEqual(actual["permissions"]["allow"], expected_allow)
        self.assertEqual(actual["hooks"], template_settings["hooks"])
        self.assertNotIn("attribution", actual)

    def test_blank_hooks_run_in_the_project(self):
        directory = self.render_blank("blank-hooks")
        # No gh on the path, so the building-blocks hook can't reach GitHub and falls back to its cache.
        environment = dict(os.environ, PATH="/usr/bin:/bin", CLAUDE_PROJECT_DIR=str(directory),
                           XDG_CACHE_HOME=str(self.scratch / "blank-hooks-cache"),
                           LOAD_GATE_STATE=str(self.scratch / "blank-hooks-gate"))
        settings = json.loads((directory / ".claude" / "settings.json").read_text())
        commands = {event: entries[0]["hooks"][0]["command"] for event, entries in settings["hooks"].items()}
        hook_input = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls -la"}})

        building_blocks = subprocess.run(["bash", "-c", commands["SessionStart"]], cwd=directory, capture_output=True,
                                         text=True, env=environment, timeout=60)
        load_gate = subprocess.run(["bash", "-c", commands["PreToolUse"]], cwd=directory, input=hook_input,
                                   capture_output=True, text=True, env=environment, timeout=60)

        self.assertEqual(building_blocks.returncode, 0, building_blocks.stderr)
        self.assertEqual(load_gate.returncode, 0, load_gate.stderr)
        self.assertEqual(load_gate.stdout, "")

    def test_blank_takes_no_option(self):
        for option in ["--benchmarks", "--mutation", "--fuzz", "--differential", "--compilation", "--architecture", "--ci", "--trunk",
                       "--performance", "--ios"]:
            destination = self.scratch / f"blank-refused{option}"

            result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--blank", option, NAME,
                         str(destination), cwd=self.scratch)

            self.assertNotEqual(result.returncode, 0, option)
            self.assertIn(f"{option} doesn't apply to the blank type", result.stderr)

    def test_a_fresh_blank_project_notes_no_option_and_template_py_refuses_options_and_retyping(self):
        spec = importlib.util.spec_from_file_location("template_under_test", self.template / "template.py")
        template = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(template)
        project = self.bootstrap_blank("blank-refusals")
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "project", cwd=project)
        stamp = json.loads((project / ".template.json").read_text())

        unstamped = template.unstamped_options(project, stamp)
        add = self.template_py("add", str(project), "--benchmarks")
        retype = self.template_py("retype", str(project), "--type", "library")

        self.assertEqual(stamp["type"], "blank")
        self.assertEqual(stamp["commit"], self.commit)
        self.assertEqual(unstamped, [])
        self.assertNotEqual(add.returncode, 0)
        self.assertIn("--benchmarks doesn't apply to the blank type", add.stderr)
        self.assertNotEqual(retype.returncode, 0)
        self.assertIn("can't be retyped", retype.stderr)
        self.assertEqual(git("status", "--porcelain", cwd=project), "")

    def test_update_merges_a_later_change_to_a_shared_file_into_a_blank_project(self):
        project = self.bootstrap_blank("blank-update")
        agents = project / "AGENTS.md"
        own_description = agents.read_text().replace(
            "<One paragraph: what Demo is, what it is built with, who uses it.>", DESCRIPTION)
        agents.write_text(own_description)
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "project", cwd=project)
        gate = self.template / "tools" / "load-gate"
        stock = gate.read_text()
        git("checkout", "-q", "-b", "blank-gate-change", cwd=self.template)
        gate.write_text(stock.replace("LOAD_GATE_SPACING=20     seconds", "LOAD_GATE_SPACING=20     whole seconds"))
        git("commit", "-q", "-am", "a change to the load gate", cwd=self.template)
        later = git("rev-parse", "HEAD", cwd=self.template)
        expected_gate = gate.read_text()
        git("checkout", "-q", "main", cwd=self.template)

        result = self.template_py("update", str(project), "--to", later)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((project / "tools" / "load-gate").read_text(), expected_gate)
        self.assertEqual(agents.read_text(), own_description)
        self.assertIn("run the project's checks", result.stdout)
        self.assertNotIn("just modules", result.stdout)
        self.assertEqual(json.loads((project / ".template.json").read_text())["commit"], later)

    def test_an_app_without_swiftpm_renders_bazel_as_its_only_build(self):
        expected_absent = ["Package.swift", "tools/swiftpm.bzl", "docs/agents/plugins.md"]
        expected_present = ["swift/Package.swift", "swift/Package.resolved", "swift/BUILD.bazel"]
        swiftpm_text = ["just spm", "spm-test", "package_swift_test", "SwiftPM is the published package",
                        "just verify", "both build systems"]
        marker = re.compile(r"(?:#|//|<!--)\s*!?\w+:(?:begin|end|line)\b|^\s*(?:#|//)\|", re.MULTILINE)

        directory = self.render(self.scratch / "app-no-swiftpm", "--app", "--no-swiftpm")

        actual = tree(directory)
        for relative in expected_absent:
            self.assertNotIn(relative, actual)
        for relative in expected_present:
            self.assertIn(relative, actual)
        justfile = actual["justfile"].decode()
        for recipe in ["spm:", "spm-test ", "verify:"]:
            self.assertIsNone(re.search(rf"^{re.escape(recipe)}", justfile, re.MULTILINE), recipe)
        self.assertRegex(justfile, r"(?m)^resolve:")
        self.assertRegex(justfile, r"(?m)^sources:")
        build = actual["BUILD.bazel"].decode()
        self.assertNotIn("swiftpm", build)
        self.assertNotIn("package_swift_test", build)
        for relative in [path for path in actual if path.startswith("Tests/") and path.endswith("BUILD.bazel")]:
            self.assertNotIn("//:__pkg__", actual[relative].decode(), relative)
        docs = ["AGENTS.md", "README.md"] + [path for path in actual if path.startswith("docs/agents/")]
        for relative in docs:
            for text in swiftpm_text:
                self.assertNotIn(text, actual[relative].decode(), f"{relative}: {text}")
        self.assertIn("Bazel is the only build", actual["AGENTS.md"].decode())
        self.assertIn("Bazel is the only build", actual["README.md"].decode())
        for relative in [path for path in actual if path.endswith((".md", ".bazel", ".bzl", ".swift"))
                         or path in ("justfile", ".bazelrc", "scripts/modules.py", "scripts/mutate.py")]:
            self.assertIsNone(marker.search(actual[relative].decode()), relative)

    def test_an_mcp_server_without_swiftpm_runs_no_swiftpm_job_and_installs_through_bazel(self):
        directory = self.render(self.scratch / "mcp-no-swiftpm", "--mcp", "--no-swiftpm", "--trunk")

        actual = tree(directory)

        self.assertNotIn("Package.swift", actual)
        ci = actual[".github/workflows/CI.yml"].decode()
        self.assertIn("Bazel tests", ci)
        self.assertNotIn("swift test", ci)
        self.assertNotIn("SwiftPM", ci)
        self.assertNotIn("package_swift_test", actual[".github/workflows/docc.yml"].decode())
        self.assertNotIn("SwiftPM tests", actual[".trunk/trunk.yaml"].decode())
        self.assertIn("Bazel tests", actual[".trunk/trunk.yaml"].decode())
        install = actual["justfile"].decode().split("\ninstall:\n", 1)[1].split("\n\n", 1)[0]
        self.assertIn("{{BAZEL_RELEASE}} build --config=release //Sources/DemoMCP", install)
        self.assertNotIn("{{SWIFT}}", install)
        self.assertIn("`just install`", actual["docs/agents/mcp.md"].decode())

    def test_no_swiftpm_is_refused_for_the_types_that_need_it_and_with_the_options_that_build_with_it(self):
        expected_types = {"--library": "a library publishes its Package.swift",
                          "--server": "the server's Docker image builds with SwiftPM",
                          "--embedded": "the embedded type tests its firmware modules through SwiftPM",
                          "--blank": "--no-swiftpm doesn't apply to the blank type"}
        expected_options = ["--benchmarks", "--compilation", "--fuzz", "--differential"]

        for flag, reason in expected_types.items():
            result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", flag, "--no-swiftpm", NAME,
                         str(self.scratch / f"no-swiftpm{flag}"), cwd=self.scratch)

            self.assertNotEqual(result.returncode, 0, flag)
            self.assertIn(reason, result.stderr)
        for kind in ["--app", "--mcp"]:
            for option in expected_options:
                result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", kind, "--no-swiftpm", option,
                             NAME, str(self.scratch / f"no-swiftpm{kind}{option}"), cwd=self.scratch)

                self.assertNotEqual(result.returncode, 0, f"{kind} {option}")
                self.assertIn(f"{option} builds with SwiftPM, which --no-swiftpm leaves out", result.stderr)
        wasm = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--mcp", "--no-swiftpm", "--wasm", NAME,
                   str(self.scratch / "no-swiftpm-mcp-wasm"), cwd=self.scratch)
        self.assertNotEqual(wasm.returncode, 0)
        self.assertIn("--wasm", wasm.stderr)

    def test_bootstrap_stamps_swiftpm_off_for_an_app_without_it_and_leaves_it_out_for_blank(self):
        stand_ins = self.scratch / "stand-ins"
        stand_ins.mkdir(exist_ok=True)
        just = stand_ins / "just"
        just.write_text("#!/bin/sh\nexit 0\n")
        just.chmod(0o755)
        destination = self.scratch / "bootstrap-no-swiftpm"
        environment = dict(os.environ, PATH=f"{stand_ins}{os.pathsep}{os.environ['PATH']}")

        result = subprocess.run(["bash", str(self.template / "bootstrap.sh"), "--app", "--no-swiftpm", "--yes", NAME,
                                 str(destination)], cwd=self.scratch, capture_output=True, text=True, env=environment)
        blank = json.loads((self.bootstrap_blank("bootstrap-blank-swiftpm") / ".template.json").read_text())

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIs(json.loads((destination / ".template.json").read_text())["swiftpm"], False)
        self.assertFalse((destination / "Package.swift").exists())
        self.assertTrue((destination / "swift" / "Package.swift").exists())
        self.assertNotIn("swiftpm", blank)

    def test_check_refuses_a_command_plugin_without_swiftpm(self):
        directory = self.render(self.scratch / "no-swiftpm-plugin", "--app", "--no-swiftpm")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text().replace(
            "PLUGINS = []", 'PLUGINS = [("Format", "format", "Formats the sources.", None)]', 1))
        (directory / "Plugins" / "Format").mkdir(parents=True)
        (directory / "Plugins" / "Format" / "Format.swift").write_text("import PackagePlugin\n")

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PLUGINS lists command plugins, which are SwiftPM's", result.stderr)
        self.assertFalse((directory / "Package.swift").exists())

    def test_mutate_without_swiftpm_skips_a_speed_reliant_targets_timed_tests_and_says_so(self):
        directory = self.render(self.scratch / "mutate-no-swiftpm", "--app", "--no-swiftpm", "--mutation")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text().replace(
            "PERFORMANCE_TESTS = [\n", 'PERFORMANCE_TESTS = [\n    "GreetingsTests",\n', 1))
        (directory / "scripts" / "mutants" / "Greetings.py").write_text(
            'TESTS = ["GreetingsTests"]\n'
            'MUTANTS = [Mutant("caught", "Greeting.swift", "a", "b"), Mutant("missed", "Greeting.swift", "c", "d")]\n')
        work = self.scratch / "mutate-no-swiftpm-work"
        # Bazel and the copy it runs in are replaced: one mutant is caught by the debug tests, one is not.
        program = (
            "import runpy, subprocess, sys\n"
            "sys.argv = ['scripts/mutate.py', 'Greetings']\n"
            "mutate = runpy.run_path('scripts/mutate.py', run_name='mutate')\n"
            "scope = mutate['main'].__globals__\n"
            "def unexpected(*arguments):\n"
            "    raise AssertionError('the timed tests ran')\n"
            "scope.update(\n"
            "    sync_bazel_workspace=lambda *a: None, apply_schemata=lambda *a: None,\n"
            "    write_targets=lambda *a: print('bundles:', a[2]), save_pins=lambda *a: None,\n"
            "    bazel=lambda *a, **k: subprocess.CompletedProcess(a, 0, '', ''), bazel_shutdown=lambda: None,\n"
            "    run_targets=lambda *a: {'caught': ('PASSED', False), 'missed': ('FAILED', False)},\n"
            "    sync_workspace=unexpected, build=unexpected, run_timed=unexpected)\n"
            "mutate['main']()\n")

        result = subprocess.run([sys.executable, "-c", program], cwd=directory, capture_output=True, text=True, timeout=120,
                                env={**os.environ, f"{NAME.upper()}_MUTATION_DIR": str(work)})
        documentation = subprocess.run([sys.executable, "scripts/mutate.py", "--help"], cwd=directory,
                                       capture_output=True, text=True, timeout=120).stdout

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("bundles: ['//Tests/GreetingsTests']", result.stdout)
        self.assertIn("Not running the performance tests (GreetingsPerformanceTests)", result.stdout)
        self.assertRegex(result.stdout, r"(?m)^caught +caught ")
        self.assertRegex(result.stdout, r"(?m)^missed +SURVIVED .*every test passed; not run: GreetingsPerformanceTests")
        self.assertIn("1 of 2 caught", result.stdout)
        self.assertIn("The\nrun says which bundles it skipped", documentation)
        self.assertNotIn("second copy (WORK)", documentation)

    def test_remove_and_add_swiftpm_switch_an_app_between_bazel_alone_and_both_builds(self):
        project = self.project("swiftpm-round-trip", {"type": "app", "ci": False}, "--app")
        own = project / "Sources" / "Greetings" / "Farewell.swift"
        own.write_text("public let farewell = \"Goodbye\"\n")
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "own edits", cwd=project)
        bazel_only = self.render(self.scratch / "expected-app-no-swiftpm", "--app", "--no-swiftpm")
        (bazel_only / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")
        both = self.render(self.scratch / "expected-app-swiftpm", "--app")
        (both / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")

        removed = self.template_py("remove", str(project), "--swiftpm")
        after_remove, removed_stamp = tree(project), json.loads((project / ".template.json").read_text())
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "without swiftpm", cwd=project)
        added = self.template_py("add", str(project), "--swiftpm")
        after_add, added_stamp = tree(project), json.loads((project / ".template.json").read_text())

        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        wanted = tree(bazel_only)
        self.assertEqual(sorted(after_remove), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(after_remove[path], wanted[path], path)
        self.assertFalse(removed_stamp["swiftpm"])
        self.assertEqual(added.returncode, 0, added.stdout + added.stderr)
        wanted = tree(both)
        self.assertEqual(sorted(after_add), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(after_add[path], wanted[path], path)
        self.assertTrue(added_stamp["swiftpm"])

    def test_template_py_refuses_swiftpm_off_for_other_types_with_options_that_build_with_it_and_on_retype(self):
        library = self.project("swiftpm-library", {}, "--library")
        benchmarks = self.project("swiftpm-benchmarks", {"type": "app", "ci": False, "benchmarks": True}, "--app",
                                  "--benchmarks")
        bazel_only = self.project("swiftpm-off", {"type": "mcp", "swiftpm": False}, "--mcp", "--no-swiftpm")

        removed_library = self.template_py("remove", str(library), "--swiftpm")
        removed_benchmarks = self.template_py("remove", str(benchmarks), "--swiftpm")
        added_fuzz = self.template_py("add", str(bazel_only), "--fuzz")
        retyped = self.template_py("retype", str(bazel_only), "--type", "library")
        stamped = self.template_py("stamp", str(library), "--type", "server", "--no-swiftpm")

        self.assertNotEqual(removed_library.returncode, 0)
        self.assertIn("--swiftpm stays on in the library type: a library publishes its Package.swift",
                      removed_library.stderr)
        self.assertNotEqual(removed_benchmarks.returncode, 0)
        self.assertIn("--benchmarks builds with SwiftPM; remove it with --swiftpm", removed_benchmarks.stderr)
        self.assertNotEqual(added_fuzz.returncode, 0)
        self.assertIn("--fuzz builds with SwiftPM, which swiftpm-off has off (--no-swiftpm); add --swiftpm with it",
                      added_fuzz.stderr)
        self.assertNotEqual(retyped.returncode, 0)
        self.assertIn("The library type needs SwiftPM", retyped.stderr)
        self.assertIn("--swiftpm` first", retyped.stderr)
        self.assertNotEqual(stamped.returncode, 0)
        self.assertIn("--swiftpm stays on in the server type", stamped.stderr)
        for project in (library, benchmarks, bazel_only):
            self.assertEqual(git("status", "--porcelain", cwd=project), "")

    def test_windows_renders_a_swiftpm_job_on_the_swift_toolchain_release_that_ci_calls(self):
        directory = self.render(self.scratch / "windows-library", "--library", "--windows", "--trunk")
        modules = (directory / "scripts" / "modules.py").read_text()
        floor = re.search(r'^SWIFT = "([^"]*)"$', modules, re.MULTILINE).group(1)
        swift = re.search(r'^SWIFT_TOOLCHAIN = "([^"]*)"$', modules, re.MULTILINE).group(1)
        install = f"          swift-version: swift-{swift}-release\n          swift-build: {swift}-RELEASE\n"

        workflow = (directory / ".github" / "workflows" / "Windows.yml").read_text()
        ci = (directory / ".github" / "workflows" / "CI.yml").read_text()

        self.assertIn("    runs-on: windows-2025\n", workflow)
        self.assertEqual(workflow.count(install), 2, workflow)
        self.assertNotIn(f"swift-{floor}-release", workflow)
        self.assertIn("      - id: setup-swift\n        uses: compnerd/gha-setup-swift@v0.5.1\n        continue-on-error: true\n",
                      workflow)
        self.assertEqual(workflow.count("      - if: steps.setup-swift.outcome == 'failure'\n"), 2, workflow)
        self.assertIn("      - name: Test\n        run: swift test --build-system native\n", workflow)
        self.assertIn("      - uses: actions/cache@v6\n        with:\n          path: .build/repositories\n", workflow)
        self.assertNotIn("path: .build\n", workflow)
        self.assertIn("  push:\n    branches:\n      - 'windows-check/**'\n  workflow_dispatch:\n  workflow_call:\n", workflow)
        self.assertIn("      - '!main'\n      - '!windows-check/**'\n", ci)
        self.assertIn("  windows:\n    name: Windows\n    uses: ./.github/workflows/Windows.yml\n", ci)
        self.assertIn("    - SwiftPM tests\n    - Windows / SwiftPM tests\n", (directory / ".trunk" / "trunk.yaml").read_text())
        self.assertIn("windows *args=\"\":\n    python3 -u {{PROJECT_ROOT}}/scripts/windows_ci.py {{args}}\n",
                      (directory / "justfile").read_text())
        self.assertTrue((directory / "scripts" / "windows_ci.py").is_file())
        self.assertTrue((directory / "docs" / "agents" / "windows.md").is_file())
        self.assertIn("NON_WINDOWS_TARGETS = []\n", (directory / "scripts" / "modules.py").read_text())
        self.assertIn("rules_swift's Windows support", (directory / "docs" / "agents" / "commands.md").read_text())

    def test_a_library_without_windows_renders_none_of_it(self):
        directory = self.render(self.scratch / "no-windows-library", "--library", "--trunk", "--wasm")

        rendered = tree(directory)

        self.assertFalse([path for path in rendered if "windows" in path.lower()])
        for path, text in rendered.items():
            self.assertNotIn(b"NON_WINDOWS", text, path)
            self.assertNotIn(b"windows-check", text, path)
            self.assertNotIn(b"nonWindows", text, path)

    def test_windows_refuses_a_type_it_doesnt_apply_to_and_a_project_without_ci(self):
        server = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--server", "--windows", NAME,
                     str(self.scratch / "windows-server"), cwd=self.scratch)
        no_ci = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--library", "--no-ci", "--windows", NAME,
                    str(self.scratch / "windows-no-ci"), cwd=self.scratch)
        project = self.project("add-windows-no-ci", {"ci": False}, "--library", "--no-ci")
        with_windows = self.project("remove-ci-windows", {"windows": True}, "--library", "--windows")

        added = self.template_py("add", str(project), "--windows")
        removed = self.template_py("remove", str(with_windows), "--ci")

        self.assertNotEqual(server.returncode, 0)
        self.assertIn("--windows applies to the library type only", server.stderr)
        self.assertNotEqual(no_ci.returncode, 0)
        self.assertIn("--windows needs CI", no_ci.stderr)
        self.assertNotEqual(added.returncode, 0)
        self.assertIn("--windows needs CI", added.stderr)
        self.assertNotEqual(removed.returncode, 0)
        self.assertIn("remove --windows with it", removed.stderr)

    def test_add_windows_to_a_library_gives_a_fresh_render_with_it_plus_the_project_edits(self):
        project = self.project("add-windows", {}, "--library")
        self.own_edits(project)
        expected = self.render(self.scratch / "expected-windows", "--library", "--windows")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")

        result = self.template_py("add", str(project), "--windows")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)
        self.assertIn(".github/workflows/Windows.yml", actual)
        self.assertTrue(json.loads((project / ".template.json").read_text())["windows"])

    def test_non_wasi_targets_leave_targets_and_products_out_of_the_webassembly_run_alone(self):
        directory = self.render(self.scratch / "non-wasi-targets", "--library", "--wasm", "--windows")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text()
                           .replace("NON_WASI_TARGETS = []\n", 'NON_WASI_TARGETS = ["Greetings", "GreetingsTests"]\n')
                           .replace("NON_WINDOWS_TARGETS = []\n", 'NON_WINDOWS_TARGETS = ["Greetings", "GreetingsTests"]\n')
                           .replace("PERFORMANCE_TESTS = [\n", 'PERFORMANCE_TESTS = [\n    "GreetingsTests",\n', 1))
        (directory / "Tests" / "GreetingsTests" / "Performance").mkdir(exist_ok=True)
        (directory / "Tests" / "GreetingsTests" / "Performance" / "Speed.swift").write_text("import Testing\n")
        script = ("import sys\nsys.path.insert(0, 'scripts')\nimport wasi_test\n"
                  "print(','.join(wasi_test.all_targets()))\n"
                  "sys.argv = ['wasi_test.py', '--targets', 'GreetingsTests']\nsys.exit(wasi_test.main())\n")

        generated = run(sys.executable, "scripts/modules.py", cwd=directory)
        targets = subprocess.run([sys.executable, "-c", script], cwd=directory, capture_output=True, text=True)

        self.assertEqual(generated.returncode, 0, generated.stderr)
        manifest = (directory / "Package.swift").read_text()
        umbrella = (directory / "Sources" / NAME / f"{NAME}.swift").read_text()
        self.assertIn('let nonWASITargets: Set<String> = wasiTests == nil ? [] : '
                      '["Greetings", "GreetingsTests", "GreetingsPerformanceTests"]\n', manifest)
        self.assertIn("    products: products.filter { !nonWASITargets.contains($0.name) && "
                      "!nonWindowsTargets.contains($0.name) },\n", manifest)
        self.assertIn("    targets: targets.filter { ($0.type != .test || wasiTests?.contains($0.name) ?? true) && "
                      "(!nonWASITargets.contains($0.name)) && (!nonWindowsTargets.contains($0.name)) }\n", manifest)
        self.assertIn(f'    .target(name: "{NAME}", dependencies: ["Greetings"].filter {{ !nonWASITargets.contains($0) && '
                      "!nonWindowsTargets.contains($0) }.map { Target.Dependency.target(name: $0) }, exclude: bazelFiles),\n",
                      manifest)
        self.assertIn("#if !os(WASI) && !os(Windows)\n@_exported import Greetings\n#endif\n", umbrella)
        self.assertEqual(targets.stdout.splitlines()[0], f"{NAME}Tests")
        self.assertEqual(targets.returncode, 2)
        self.assertIn("NON_WASI_TARGETS in scripts/modules.py leaves out GreetingsTests", targets.stdout)

    def test_non_wasi_targets_refuses_unknown_names_a_dependent_left_in_and_an_executable_wasi_runs(self):
        cases = [
            ('NON_WASI_TARGETS = ["Nope"]\n', "NON_WASI_TARGETS names Nope, which is no module"),
            ('NON_WASI_TARGETS = ["Greetings"]\n', "depends on Greetings, which NON_WASI_TARGETS leaves out of WASI: list"),
            ('NON_WASI_TARGETS = ["Greeter"]\n', "WASI_EXECUTABLES runs Greeter, which NON_WASI_TARGETS leaves out of WASI"),
        ]
        directory = self.render(self.scratch / "wasi-refusals", "--library", "--wasm")
        modules = directory / "scripts" / "modules.py"
        original = (modules.read_text().replace("EXECUTABLES = [\n", 'EXECUTABLES = [\n    ("Greeter", "Greets.", ["Greetings"]),\n', 1)
                    .replace("WASI_EXECUTABLES = {}\n", 'WASI_EXECUTABLES = {"Greeter": ("Hi\\n", 0)}\n', 1))
        (directory / "Sources" / "Greeter").mkdir()
        (directory / "Sources" / "Greeter" / "main.swift").write_text("import Greetings\n")
        found = {}

        for row, _ in cases:
            modules.write_text(original.replace("NON_WASI_TARGETS = []\n", row))
            found[row] = run(sys.executable, "scripts/modules.py", cwd=directory)

        for row, message in cases:
            self.assertNotEqual(found[row].returncode, 0, row)
            self.assertIn(message, found[row].stderr, row)

    def test_a_live_test_runs_only_by_name_and_only_under_bazel(self):
        directory = self.render(self.scratch / "live-tests", "--library", "--wasm", "--windows")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text()
                           .replace("\nTEST_TARGETS = [\n", '\nTEST_TARGETS = [\n    ("GreetingsLiveTests", ["Greetings"]),\n', 1)
                           .replace("\nLIVE_TESTS = []\n", '\nLIVE_TESTS = ["GreetingsLiveTests"]\n', 1)
                           .replace("\nTEST_ENVIRONMENT = {}\n", '\nTEST_ENVIRONMENT = {"GreetingsLiveTests": ["GREETINGS_TOKEN"]}\n', 1))
        (directory / "Tests" / "GreetingsLiveTests").mkdir()
        (directory / "Tests" / "GreetingsLiveTests" / "LiveTests.swift").write_text("import Testing\n")
        script = ("import sys\nsys.path.insert(0, 'scripts')\nimport wasi_test\n"
                  "print(','.join(wasi_test.all_targets()))\n"
                  "sys.argv = ['wasi_test.py', '--targets', 'GreetingsLiveTests']\nsys.exit(wasi_test.main())\n")

        generated = run(sys.executable, "scripts/modules.py", cwd=directory)
        targets = subprocess.run([sys.executable, "-c", script], cwd=directory, capture_output=True, text=True)

        self.assertEqual(generated.returncode, 0, generated.stderr)
        build = (directory / "Tests" / "GreetingsLiveTests" / "BUILD.bazel").read_text()
        library = build[build.index("swift_library(\n"):build.index("swift_test(\n")]
        runner = build[build.index("swift_test(\n"):build.index("macos_unit_test(\n")]
        self.assertIn('    tags = ["debug-only"],\n', library)
        self.assertIn('    tags = ["debug-only", "manual", "requires-network", "external", "no-remote", "no-cache"],\n', runner)
        self.assertIn('    env_inherit = ["GREETINGS_TOKEN"],\n', runner)
        other = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        self.assertIn('    tags = ["debug-only"],\n', other[other.index("swift_test(\n"):other.index("macos_unit_test(\n")])
        self.assertNotIn("GreetingsLiveTests", (directory / "Package.swift").read_text())
        self.assertIn('LIVE_TEST_PACKAGES = [\n    "Tests/GreetingsLiveTests",\n]\n',
                      (directory / "tools" / "live_tests.bzl").read_text())
        self.assertIn('if package not in SIMULATOR_TEST_PACKAGES and package not in LIVE_TEST_PACKAGES\n',
                      (directory / "BUILD.bazel").read_text())
        self.assertNotIn("GreetingsLiveTests", targets.stdout.splitlines()[0])
        self.assertEqual(targets.returncode, 2)
        self.assertIn("LIVE_TESTS in scripts/modules.py lists GreetingsLiveTests", targets.stdout)

    def test_live_tests_refuses_an_unknown_target_a_performance_target_and_every_simulator_test(self):
        row = '    ("GreetingsLiveTests", ["Greetings"]),\n'
        live = '\nLIVE_TESTS = ["GreetingsLiveTests"]\n'
        cases = [
            ({live: '\nLIVE_TESTS = ["Nope"]\n'}, "LIVE_TESTS names unknown test target Nope"),
            ({live: '\nLIVE_TESTS = ["GreetingsLiveTests", "GreetingsLiveTests"]\n'},
             "LIVE_TESTS lists GreetingsLiveTests more than once"),
            ({"\nPERFORMANCE_TESTS = [\n": '\nPERFORMANCE_TESTS = [\n    "GreetingsLiveTests",\n'},
             "GreetingsLiveTests is a live test, whose speed depends on a service: leave it out of PERFORMANCE_TESTS"),
            ({"\nSIMULATOR_TESTS = []\n": '\nSIMULATOR_TESTS = ["GreetingsLiveTests"]\n'},
             "GreetingsLiveTests is a live test, which only its swift_test runs: leave it out of the simulator tests"),
            ({'\nWATCH_SIMULATOR_TESTS = ["GreetingsTests"]\n': '\nWATCH_SIMULATOR_TESTS = ["GreetingsTests", "GreetingsLiveTests"]\n'},
             "GreetingsLiveTests is a live test, which only its swift_test runs"),
            ({'\nTVOS_SIMULATOR_TESTS = ["GreetingsTests"]\n': '\nTVOS_SIMULATOR_TESTS = ["GreetingsTests", "GreetingsLiveTests"]\n'},
             "GreetingsLiveTests is a live test, which only its swift_test runs"),
            ({'\nVISIONOS_SIMULATOR_TESTS = ["GreetingsTests"]\n': '\nVISIONOS_SIMULATOR_TESTS = ["GreetingsTests", "GreetingsLiveTests"]\n'},
             "GreetingsLiveTests is a live test, which only its swift_test runs"),
            ({row: '    ("GreetingsLiveTests", ["Greetings", "//tools/test_host:TestHostLibrary"]),\n'},
             "GreetingsLiveTests is a live test, which only its swift_test runs"),
        ]
        directory = self.render(self.scratch / "live-refusals", "--library", "--simulator", "--watchos", "--tvos", "--visionos")
        modules = directory / "scripts" / "modules.py"
        original = (modules.read_text().replace("\nTEST_TARGETS = [\n", "\nTEST_TARGETS = [\n" + row, 1)
                    .replace("\nLIVE_TESTS = []\n", live, 1))
        (directory / "Tests" / "GreetingsLiveTests").mkdir()
        (directory / "Tests" / "GreetingsLiveTests" / "LiveTests.swift").write_text("import Testing\n")
        found = {}

        modules.write_text(original)
        accepted = run(sys.executable, "scripts/modules.py", cwd=directory)

        for replacements, message in cases:
            text = original
            for old, new in replacements.items():
                self.assertIn(old, text, message)
                text = text.replace(old, new, 1)
            modules.write_text(text)
            found[message + repr(replacements)] = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        for replacements, message in cases:
            result = found[message + repr(replacements)]
            self.assertNotEqual(result.returncode, 0, replacements)
            self.assertIn(message, result.stderr, replacements)

    def test_a_library_without_wasm_carries_no_non_wasi_targets(self):
        directory = self.render(self.scratch / "no-wasm-targets", "--library", "--windows")

        text = (directory / "scripts" / "modules.py").read_text()

        self.assertNotIn("NON_WASI_TARGETS", text)
        self.assertNotIn("nonWASITargets", text)
        self.assertNotIn("nonWASITargets", (directory / "Package.swift").read_text())

    def test_the_windows_tables_leave_targets_and_products_out_of_the_manifest_on_windows_alone(self):
        directory = self.render(self.scratch / "windows-tables", "--library", "--windows")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text()
                           .replace("NON_WINDOWS_TARGETS = []\n", 'NON_WINDOWS_TARGETS = ["Greetings", "GreetingsTests"]\n')
                           .replace("NON_WINDOWS_PACKAGES = []\n", 'NON_WINDOWS_PACKAGES = ["swiftprng"]\n'))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = (directory / "Package.swift").read_text()
        umbrella = (directory / "Sources" / NAME / f"{NAME}.swift").read_text()
        self.assertIn('#if os(Windows)\nlet nonWindowsTargets: Set<String> = ["Greetings", "GreetingsTests"]\n'
                      "#else\nlet nonWindowsTargets: Set<String> = []\n#endif\n", manifest)
        self.assertIn("    products: products.filter { !nonWindowsTargets.contains($0.name) },\n", manifest)
        self.assertIn("    targets: targets.filter { !nonWindowsTargets.contains($0.name) }\n", manifest)
        self.assertIn(f'    .target(name: "{NAME}", dependencies: ["Greetings"].filter {{ !nonWindowsTargets.contains($0) }}'
                      ".map { Target.Dependency.target(name: $0) }, exclude: bazelFiles),\n", manifest)
        self.assertIn('.product(name: "Sampling", package: "swiftprng", condition: .when(platforms: nonWindowsPlatforms))', manifest)
        self.assertIn("    .linux, .android, .wasi, .openbsd,\n", manifest)
        self.assertIn("#if !os(Windows)\n@_exported import Greetings\n#endif\n", umbrella)

    def test_the_windows_tables_refuse_unknown_names_and_a_dependent_left_in(self):
        cases = [
            ('NON_WINDOWS_TARGETS = ["Nope"]\n', "NON_WINDOWS_TARGETS names Nope, which is no module"),
            ('NON_WINDOWS_TARGETS = ["Greetings"]\n', "GreetingsTests depends on Greetings, which NON_WINDOWS_TARGETS leaves out"),
            ('NON_WINDOWS_PACKAGES = ["nope"]\n', "NON_WINDOWS_PACKAGES names unknown package nope"),
        ]
        directory = self.render(self.scratch / "windows-refusals", "--library", "--windows")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        found = {}

        for row, _ in cases:
            table = row.split(" = ")[0]
            modules.write_text(original.replace(f"{table} = []\n", row))
            found[row] = run(sys.executable, "scripts/modules.py", cwd=directory)

        for row, message in cases:
            self.assertNotEqual(found[row].returncode, 0, row)
            self.assertIn(message, found[row].stderr, row)

    def test_non_android_targets_leave_modules_out_of_the_umbrella_on_android_alone(self):
        directory = self.render(self.scratch / "android-tables", "--library", "--android", "--windows")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text()
                           .replace("NON_ANDROID_TARGETS = []\n", 'NON_ANDROID_TARGETS = ["Greetings"]\n')
                           .replace("NON_WINDOWS_TARGETS = []\n", 'NON_WINDOWS_TARGETS = ["Greetings", "GreetingsTests"]\n'))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = (directory / "Package.swift").read_text()
        umbrella = (directory / "Sources" / NAME / f"{NAME}.swift").read_text()
        self.assertIn('let nonAndroidTargets: Set<String> = ["Greetings"]\n', manifest)
        self.assertIn("    .linux, .windows, .wasi, .openbsd,\n", manifest)
        self.assertIn(f'    .target(name: "{NAME}", dependencies: ["Greetings"].filter {{ !nonWindowsTargets.contains($0) }}'
                      ".map { Target.Dependency.target(name: $0, condition: nonAndroidTargets.contains($0) "
                      "? .when(platforms: nonAndroidPlatforms) : nil) }, exclude: bazelFiles),\n", manifest)
        self.assertIn("    products: products.filter { !nonWindowsTargets.contains($0.name) },\n", manifest)
        self.assertIn("#if !os(Windows) && !os(Android)\n@_exported import Greetings\n#endif\n", umbrella)

    def test_non_android_targets_refuses_unknown_names_test_targets_and_a_dependent_left_in(self):
        cases = [
            ('NON_ANDROID_TARGETS = ["Nope"]\n', "NON_ANDROID_TARGETS names Nope, which is no module or executable"),
            ('NON_ANDROID_TARGETS = ["GreetingsTests"]\n', "NON_ANDROID_TARGETS names GreetingsTests, which is no module or executable"),
            ('NON_ANDROID_TARGETS = ["Greetings"]\n', "Greeter depends on Greetings, which NON_ANDROID_TARGETS leaves out of Android: list"),
        ]
        directory = self.render(self.scratch / "android-refusals", "--library", "--android")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text().replace("EXECUTABLES = [\n", 'EXECUTABLES = [\n    ("Greeter", "Greets.", ["Greetings"]),\n', 1)
        (directory / "Sources" / "Greeter").mkdir()
        (directory / "Sources" / "Greeter" / "main.swift").write_text("import Greetings\n")
        found = {}

        for row, _ in cases:
            modules.write_text(original.replace("NON_ANDROID_TARGETS = []\n", row))
            found[row] = run(sys.executable, "scripts/modules.py", cwd=directory)

        for row, message in cases:
            self.assertNotEqual(found[row].returncode, 0, row)
            self.assertIn(message, found[row].stderr, row)

    def test_a_library_without_android_carries_no_non_android_targets(self):
        directory = self.render(self.scratch / "no-android-targets", "--library", "--windows", "--wasm")

        text = (directory / "scripts" / "modules.py").read_text()

        self.assertNotIn("NON_ANDROID_TARGETS", text)
        self.assertNotIn("nonAndroid", (directory / "Package.swift").read_text())
        self.assertNotIn("NON_ANDROID_TARGETS", (directory / "docs" / "agents" / "module-graph.md").read_text())

    def test_the_webassembly_run_compiles_alone_the_modules_whose_tests_it_leaves_out(self):
        directory = self.render(self.scratch / "wasi-untested", "--library", "--wasm")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text()
                           .replace("NON_WASI_TARGETS = []\n", f'NON_WASI_TARGETS = ["GreetingsTests", "{NAME}Tests"]\n'))
        script = ("import sys\nsys.path.insert(0, 'scripts')\nimport wasi_test\n"
                  "print(','.join(wasi_test.untested_modules(wasi_test.all_targets())))\n"
                  "print(','.join(wasi_test.untested_modules(['GreetingsTests'])))\n"
                  "calls = []\n"
                  "wasi_test.build_untested_modules = lambda args, env, logs, names: calls.append(names) or []\n"
                  "wasi_test.run_executables = lambda args, env, logs, names: []\n"
                  "for argv in (['--executables'], ['--targets', 'nope'], []):\n"
                  "    sys.argv = ['wasi_test.py', *argv]\n"
                  "    wasi_test.main()\n"
                  "print(calls)\n")
        generated = run(sys.executable, "scripts/modules.py", cwd=directory)

        actual = subprocess.run([sys.executable, "-c", script], cwd=directory, capture_output=True, text=True)

        self.assertEqual(generated.returncode, 0, generated.stderr)
        self.assertEqual(actual.returncode, 0, actual.stderr)
        lines = actual.stdout.splitlines()
        self.assertEqual(lines[0], "Greetings")
        self.assertEqual(lines[1], "")
        self.assertEqual(lines[-1], "[['Greetings']]")

    def windows_ci(self, directory, *, dirty=False, passes=True, before="", after="echo 42"):
        """The rendered scripts/windows_ci.py run against stand-in git and gh that log their arguments.
        `gh run list` runs `before` until git pushes the check branch, then `after`, with $count the
        number of lists since the push. Returns the result and the log."""
        rendered = self.render(directory / "project", "--library", "--windows")
        bin_directory, log, pushed, lists = directory / "bin", directory / "log", directory / "pushed", directory / "lists"
        bin_directory.mkdir(parents=True)
        status = " M Sources/Greetings/Greeting.swift" if dirty else ""
        (bin_directory / "git").write_text(
            f"#!/bin/bash\necho \"git $*\" >> '{log}'\n"
            f"case \"$1\" in status) echo '{status}' | sed '/^$/d' ;; rev-parse) echo 0123456789abcdef0123 ;; "
            f"push) touch '{pushed}' ;; esac\n")
        (bin_directory / "gh").write_text(
            f"#!/bin/bash\necho \"gh $*\" >> '{log}'\n"
            f"case \"$1 $2\" in\n"
            f"  'run list')\n"
            f"    if [ ! -e '{pushed}' ]; then {before or ':'}; exit; fi\n"
            f"    count=$(( $(cat '{lists}' 2>/dev/null || echo 0) + 1 )); echo $count > '{lists}'\n"
            f"    {after} ;;\n"
            f"  'run watch') exit {0 if passes else 1} ;;\n"
            f"  'run view') echo 'failed step log' ;;\n"
            f"esac\n")
        for tool in ["git", "gh"]:
            (bin_directory / tool).chmod(0o755)
        result = subprocess.run([sys.executable, str(rendered / "scripts" / "windows_ci.py")], capture_output=True, text=True,
                                env={**os.environ, "PATH": f"{bin_directory}:{os.environ['PATH']}"})
        return result, log.read_text() if log.exists() else ""

    def test_just_windows_pushes_head_to_a_check_branch_watches_its_run_and_deletes_the_branch(self):
        result, log = self.windows_ci(self.scratch / "windows-ci-pass")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("git push --quiet origin 0123456789abcdef0123:refs/heads/windows-check/0123456789ab\n", log)
        self.assertIn("gh run list --workflow Windows.yml --branch windows-check/0123456789ab --commit 0123456789abcdef0123", log)
        self.assertIn("gh run watch 42 --exit-status\n", log)
        self.assertTrue(log.endswith("git push --quiet origin --delete windows-check/0123456789ab\n"), log)

    def test_just_windows_prints_the_failed_log_fails_and_still_deletes_the_branch(self):
        result, log = self.windows_ci(self.scratch / "windows-ci-fail", passes=False)

        self.assertEqual(result.returncode, 1)
        self.assertIn("failed step log", result.stdout)
        self.assertTrue(log.endswith("git push --quiet origin --delete windows-check/0123456789ab\n"), log)

    def test_just_windows_waits_while_gh_run_list_fails_for_a_workflow_github_has_not_registered(self):
        result, log = self.windows_ci(self.scratch / "windows-ci-unregistered", before="exit 1",
                                      after="[ $count -eq 1 ] && exit 1; echo 42")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(log.count("gh run list "), 3, log)
        self.assertIn("gh run watch 42 --exit-status\n", log)

    def test_just_windows_ignores_an_earlier_run_of_the_same_commit(self):
        result, log = self.windows_ci(self.scratch / "windows-ci-rerun", passes=True, before="echo 41",
                                      after="[ $count -gt 1 ] && echo 43; echo 41")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("gh run watch 43 --exit-status\n", log)
        self.assertNotIn("gh run watch 41", log)
        self.assertEqual(log.count("gh run list "), 3, log)

    def test_just_windows_refuses_uncommitted_changes_and_pushes_nothing(self):
        result, log = self.windows_ci(self.scratch / "windows-ci-dirty", dirty=True)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Uncommitted changes", result.stderr)
        self.assertNotIn("push", log)

    def fuzz_script(self, directory, *arguments, corpus=(), seeds=None):
        """The rendered scripts/fuzz.py run with `arguments` against a stand-in swiftly that builds nothing and a
        stand-in FuzzGreetings that logs each invocation's arguments on a line. `corpus` names files written to
        Fuzz/Corpus/FuzzGreetings, `seeds` (when not None) files written to Fuzz/Seeds/FuzzGreetings.
        Returns the result, the log's lines and the project."""
        rendered = self.render(directory / "project", "--library", "--fuzz")
        bin_directory, log = directory / "bin", directory / "log"
        bin_directory.mkdir(parents=True)
        (bin_directory / "swiftly").write_text("#!/bin/bash\nexit 0\n")
        (bin_directory / "swiftly").chmod(0o755)
        binary = rendered / "Fuzz" / ".build" / "release" / "FuzzGreetings"
        binary.parent.mkdir(parents=True)
        binary.write_text(f"#!/bin/bash\necho \"$*\" >> '{log}'\n")
        binary.chmod(0o755)
        for kind, names in [("Corpus", corpus), ("Seeds", seeds)]:
            if names is not None:
                (rendered / "Fuzz" / kind / "FuzzGreetings").mkdir(parents=True)
                for name in names:
                    (rendered / "Fuzz" / kind / "FuzzGreetings" / name).write_text(name)
        result = subprocess.run([sys.executable, str(rendered / "scripts" / "fuzz.py"), *arguments], capture_output=True,
                                text=True, env={**os.environ, "PATH": f"{bin_directory}:{os.environ['PATH']}"})
        return result, log.read_text().splitlines() if log.exists() else [], rendered

    def test_fuzz_regress_replays_the_sorted_corpus_and_seed_files(self):
        result, log, rendered = self.fuzz_script(self.scratch / "fuzz-regress-seeds", "regress",
                                                 corpus=["b", "d"], seeds=["c", "a"])
        corpus, seeds = rendered / "Fuzz" / "Corpus" / "FuzzGreetings", rendered / "Fuzz" / "Seeds" / "FuzzGreetings"
        expected = [str(corpus / "b"), str(corpus / "d"), str(seeds / "a"), str(seeds / "c")]

        actual = log[0].split()[-4:]

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(log), 1, log)
        self.assertEqual(actual, expected)
        self.assertIn("4 inputs  ok", result.stdout)

    def test_fuzz_regress_replays_seeds_alone_on_a_fresh_clone(self):
        result, log, rendered = self.fuzz_script(self.scratch / "fuzz-regress-fresh", "regress", corpus=None, seeds=["a"])
        expected = str(rendered / "Fuzz" / "Seeds" / "FuzzGreetings" / "a")

        actual = log[0].split()[-1]

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(actual, expected)
        self.assertIn("1 inputs  ok", result.stdout)

    def test_fuzz_regress_says_no_corpus_or_seeds_when_both_are_empty(self):
        result, log, _ = self.fuzz_script(self.scratch / "fuzz-regress-empty", "regress", corpus=None)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("FuzzGreetings", result.stdout)
        self.assertIn("no corpus or seeds", result.stdout)
        self.assertEqual(log, [])

    def test_fuzz_run_reads_the_seeds_after_the_corpus_and_leaves_them_out_of_the_merge(self):
        result, log, rendered = self.fuzz_script(self.scratch / "fuzz-run-seeds", "run", "-t", "1", "-j", "1",
                                                 seeds=["a"])
        corpus, seeds = rendered / "Fuzz" / "Corpus" / "FuzzGreetings", rendered / "Fuzz" / "Seeds" / "FuzzGreetings"

        fork, merge = log

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(fork.startswith("-fork=1 "), fork)
        self.assertTrue(fork.endswith(f" {corpus} {seeds}"), fork)
        self.assertTrue(merge.startswith("-merge=1 "), merge)
        self.assertNotIn(str(seeds), merge)
        self.assertEqual(sorted(p.name for p in seeds.iterdir()), ["a"])

    def test_fuzz_run_passes_no_seed_directory_when_the_target_has_none(self):
        result, log, rendered = self.fuzz_script(self.scratch / "fuzz-run-no-seeds", "run", "-t", "1", "-j", "1")
        corpus = rendered / "Fuzz" / "Corpus" / "FuzzGreetings"

        fork = log[0]

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(fork.endswith(f" {corpus}"), fork)
        self.assertNotIn("Seeds", fork)

    def test_add_watchos_refuses_a_type_it_doesnt_apply_to(self):
        project = self.project("add-watchos-server", {"type": "server"}, "--server")

        result = self.template_py("add", str(project), "--watchos")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--watchos doesn't apply to the server type", result.stderr)

    def test_add_watchos_to_an_app_gives_a_fresh_render_with_the_watch_app_plus_the_project_edits(self):
        project = self.project("add-watchos-app", {"type": "app", "ci": False}, "--app")
        self.own_edits(project)
        expected = self.render(self.scratch / "expected-watchos-app", "--app", "--watchos")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")

        result = self.template_py("add", str(project), "--watchos")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)
        self.assertIn("tools/watchos/BUILD.bazel", actual)
        self.assertIn("tools/apple_simulator/test_host/BUILD.bazel", actual)
        self.assertIn(f"Apps/{NAME}Watch/BUILD.bazel", actual)
        self.assertIn(b'WATCH_SIMULATOR_TESTS = ["GreetingServiceTests"]', actual["scripts/modules.py"])
        self.assertTrue(json.loads((project / ".template.json").read_text())["watchos"])

    def test_an_app_with_watchos_embeds_a_companion_watch_app_and_tests_its_service_in_the_watch_simulator(self):
        directory = self.render(self.scratch / "watchos-app", "--app", "--watchos")
        lower = NAME.lower()

        watch = (directory / "Apps" / f"{NAME}Watch" / "BUILD.bazel").read_text()
        plist = (directory / "Apps" / f"{NAME}Watch" / "Info.plist").read_text()
        iphone = (directory / "Apps" / NAME / "BUILD.bazel").read_text()
        launch = (directory / "Apps" / f"{NAME}WatchLaunchTests" / "BUILD.bazel").read_text()
        service = (directory / "Tests" / "GreetingServiceTests" / "BUILD.bazel").read_text()
        modules = (directory / "scripts" / "modules.py").read_text()

        self.assertIn(f'bundle_id = "com.example.{lower}.watchkitapp",', watch)
        self.assertIn('minimum_os_version = "11.0",', watch)
        self.assertIn(f"<key>WKCompanionAppBundleIdentifier</key>\n\t<string>com.example.{lower}</string>", plist)
        self.assertIn(f'bundle_id = "com.example.{lower}",', iphone)
        self.assertIn(f'watch_application = "//Apps/{NAME}Watch",', iphone)
        self.assertIn(f'test_host = "//Apps/{NAME}Watch",', launch)
        self.assertIn('runner = "//tools/watchos:runner",', launch)
        self.assertIn('name = "GreetingServiceTestsWatchSimulator",', service)
        self.assertIn('name = "GreetingServiceTestsWatchDevice",', service)
        self.assertIn("PLATFORMS = '[.macOS(.v15), .iOS(.v18), .watchOS(.v11)]'", modules)
        self.assertIn('"WatchSimulator",', (directory / "MODULE.bazel").read_text())
        self.assertIn(f"run-watch:\n    {{{{BAZEL}}}} run //Apps/{NAME}Watch", (directory / "justfile").read_text())
        self.assertIn(f"watch-smoke:\n    {{{{BAZEL}}}} test //Apps/{NAME}WatchLaunchTests",
                      (directory / "justfile").read_text())

    def test_an_app_with_watchos_provisions_and_picks_the_watch_apps_own_profile_before_building(self):
        directory = self.render(self.scratch / "watchos-app-phone", "--app", "--watchos")

        justfile = (directory / "justfile").read_text()
        watch = (directory / "Apps" / f"{NAME}Watch" / "BUILD.bazel").read_text()
        iphone = (directory / "Apps" / NAME / "BUILD.bazel").read_text()

        self.assertIn('{{PHONE_BUNDLE_ID}} "{{udid}}" {{PHONE_BUNDLE_ID}}.watchkitapp\n', justfile)
        picked = 'watch_profile=$(bash {{PROJECT_ROOT}}/tools/iphone/signing-profile.sh {{PHONE_BUNDLE_ID}}.watchkitapp "$udid")\n'
        self.assertEqual(justfile.count(picked), 2)
        for recipe in ["phone-install udid", "phone-install-release udid"]:
            body = justfile[justfile.index(recipe):]
            self.assertLess(body.index(picked), body.index("build "), recipe)
            self.assertLess(body.index('--define=watch_signing_profile="$watch_profile"'), body.index("build "), recipe)
        self.assertIn('":device_wildcard_profile": "//Apps/' + NAME + ':wildcard_provisioning_profile",', watch)
        self.assertIn('define_values = {"watch_signing_profile": "wildcard"},', watch)
        self.assertNotIn("visibility", iphone.split('name = "device_wildcard_profile",')[1])

    def test_an_apps_phone_install_recipes_become_the_install_script_so_killing_just_ends_it(self):
        directory = self.render(self.scratch / "app-phone-exec", "--app")

        justfile = (directory / "justfile").read_text()

        for recipe in ["phone-install udid", "phone-install-release udid"]:
            body = justfile[justfile.index(recipe):].split("\n\n")[0]
            last = body.splitlines()[-1]
            self.assertEqual(last, '    exec bash {{PROJECT_ROOT}}/tools/iphone/install-iphone-app.sh "$ipa" "$udid"', recipe)

    def test_only_an_app_with_watchos_gets_the_watch_app(self):
        cases = [("watch-app-plain", ["--app"]), ("watch-app-library", ["--library", "--watchos"])]
        for label, flags in cases:
            directory = self.render(self.scratch / label, *flags)

            self.assertFalse((directory / "Apps" / f"{NAME}Watch").exists(), flags)
            self.assertNotIn("watchkitapp", (directory / "AGENTS.md").read_text(), flags)
            self.assertNotIn("run-watch", (directory / "justfile").read_text(), flags)
            self.assertNotIn("watch_signing_profile", (directory / "justfile").read_text(), flags)
            self.assertNotIn("WATCH_MODULES", (directory / "scripts" / "modules.py").read_text(), flags)
            self.assertNotIn("os(watchOS)", (directory / "Sources" / "DesignSystem" / "Colors.swift").read_text()
                             if (directory / "Sources" / "DesignSystem").exists() else "", flags)
            self.assertNotIn("watchkitapp", (directory / "justfile").read_text(), flags)

    def test_check_refuses_a_watch_app_out_of_step_with_watchos_minimum(self):
        directory = self.render(self.scratch / "watch-app-minimum", "--app", "--watchos")
        build = directory / "Apps" / f"{NAME}Watch" / "BUILD.bazel"
        build.write_text(build.read_text().replace('minimum_os_version = "11.0"', 'minimum_os_version = "12.0"'))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"//Apps/{NAME}Watch:{NAME}Watch's minimum_os_version is 12.0 but WATCHOS_MINIMUM is 11.0",
                      result.stderr)

    def test_an_app_with_watchos_builds_design_system_for_watchos_too_and_the_watch_app_draws_with_it(self):
        directory = self.render(self.scratch / "watch-app-design", "--app", "--watchos")

        design = (directory / "Sources" / "DesignSystem" / "BUILD.bazel").read_text()
        feature = (directory / "Sources" / "GreetingFeature" / "BUILD.bazel").read_text()
        watch = (directory / "Apps" / f"{NAME}Watch" / "BUILD.bazel").read_text()
        view = (directory / "Apps" / f"{NAME}Watch" / "WatchGreetingView.swift").read_text()
        colors = (directory / "Sources" / "DesignSystem" / "Colors.swift").read_text()
        package = (directory / "Package.swift").read_text()
        umbrella = "".join(path.read_text() for path in (directory / "Sources" / NAME).glob("*.swift"))
        root = (directory / "BUILD.bazel").read_text()

        self.assertIn('        "@platforms//os:ios": [],\n        "@platforms//os:watchos": [],\n'
                      '        "//conditions:default": ["@platforms//:incompatible"],\n', design)
        self.assertIn('target_compatible_with = ["@platforms//os:ios"],', feature)
        self.assertIn('"//Sources/DesignSystem",', watch)
        self.assertIn("import DesignSystem", view)
        self.assertIn(".font(.titleBold)", view)
        self.assertIn("#if os(watchOS)\n        // watchOS draws every app dark", colors)
        self.assertNotIn("DesignSystem", package)
        self.assertNotIn("DesignSystem", umbrella)
        self.assertNotIn("DesignSystem", root)

    def test_check_refuses_a_watch_target_on_an_ios_only_module_naming_it(self):
        directory = self.render(self.scratch / "watch-app-ios-only", "--app", "--watchos")
        build = directory / "Apps" / f"{NAME}Watch" / "BUILD.bazel"
        build.write_text(build.read_text().replace('"//Sources/DesignSystem",', '"//Sources/DesignSystem",\n        "//Sources/GreetingFeature",'))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"//Apps/{NAME}Watch:{NAME}WatchAppLibrary builds for watchOS but depends on GreetingFeature, "
                      "which IOS_MODULES builds for iOS alone: add GreetingFeature to WATCH_MODULES", result.stderr)

    def test_check_refuses_a_watch_module_outside_ios_modules_or_on_an_ios_only_module(self):
        directory = self.render(self.scratch / "watch-module-tables", "--app", "--watchos")
        modules = directory / "scripts" / "modules.py"
        build = directory / "Apps" / f"{NAME}Watch" / "BUILD.bazel"
        original = modules.read_text()
        # The watch app leaves DesignSystem, so only the table's own rule can refuse it.
        build.write_text(build.read_text().replace('        "//Sources/DesignSystem",\n', ""))
        cases = [
            ('WATCH_MODULES = ["DesignSystem", "GreetingService"]', "WATCH_MODULES names GreetingService, which isn't in IOS_MODULES"),
            ('WATCH_MODULES = ["GreetingFeature"]',
             "GreetingFeature is in WATCH_MODULES and depends on the iOS module DesignSystem, so DesignSystem must be in WATCH_MODULES too"),
        ]
        for table, expected in cases:
            modules.write_text(original.replace('WATCH_MODULES = ["DesignSystem"]', table))

            result = run(sys.executable, "scripts/modules.py", cwd=directory)

            self.assertNotEqual(result.returncode, 0, table)
            self.assertIn(expected, result.stderr)

    def test_bootstrap_takes_watchos_for_the_library_and_app_types_alone(self):
        cases = [(["--app", "--tvos"], "--tvos applies to the library type only"),
                 (["--app", "--visionos"], "--visionos applies to the library type only"),
                 (["--mcp", "--watchos"], "--watchos applies to the library and app types only"),
                 (["--server", "--watchos"], "--watchos applies to the library and app types only")]
        for flags, expected_message in cases:
            result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--yes", *flags, NAME,
                         str(self.scratch / f"refused{''.join(flags)}"), cwd=self.scratch)

            self.assertNotEqual(result.returncode, 0, flags)
            self.assertIn(expected_message, result.stderr)

    def test_add_names_template_update_when_the_stamped_bootstrap_refuses_the_option(self):
        project = self.project("add-refused-by-stamp", {"type": "app", "ci": False}, "--app")
        # A commit beside the template's HEAD whose bootstrap.sh refuses --watchos for an app, as the
        # template's did before the app type took it.
        script = (self.template / "bootstrap.sh").read_text().replace(
            '[ "$TYPE" != library ] && [ "$TYPE" != app ] && [ "$WATCHOS" = true ]',
            '[ "$TYPE" != library ] && [ "$WATCHOS" = true ]', 1)
        blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.template, input=script,
                              capture_output=True, text=True, check=True).stdout.strip()
        index = {**os.environ, "GIT_INDEX_FILE": str(self.scratch / "older-index")}
        for command in (["read-tree", "HEAD"], ["update-index", "--cacheinfo", f"100755,{blob},bootstrap.sh"]):
            subprocess.run(["git", *command], cwd=self.template, env=index, check=True)
        older_tree = subprocess.run(["git", "write-tree"], cwd=self.template, env=index, capture_output=True,
                                    text=True, check=True).stdout.strip()
        stamp = json.loads((project / ".template.json").read_text())
        stamp["commit"] = git("commit-tree", older_tree, "-p", "HEAD", "-m", "older", cwd=self.template)
        (project / ".template.json").write_text(json.dumps(stamp, indent=2) + "\n")
        git("commit", "-q", "-am", "stamp", cwd=project)

        result = self.template_py("add", str(project), "--watchos")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--watchos applies to the library and app types only", result.stderr)
        self.assertIn("run ./template.py update", result.stderr)

    def test_a_watch_simulator_test_target_gets_a_watch_simulator_test_and_a_linked_device_build(self):
        directory = self.render(self.scratch / "watchos-library", "--library", "--watchos", "--simulator")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text().replace("SIMULATOR_TESTS = []", 'SIMULATOR_TESTS = ["GreetingsTests"]', 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)
        table = runpy.run_path(str(modules))

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        simulator = build.split("watchos_unit_test(\n")[1].split("\n)\n")[0]
        device = build.split("apple_device_build_test(\n")[1].split("\n)\n")[0]
        self.assertIn('load("@rules_apple//apple:watchos.bzl", "watchos_unit_test")', build)
        self.assertIn('name = "GreetingsTestsWatchSimulator",', simulator)
        self.assertIn('runner = "//tools/watchos:runner",', simulator)
        self.assertIn('minimum_os_version = "11.0",', simulator)
        self.assertIn('"resources:simulator:1",', simulator)
        self.assertIn('deps = [":GreetingsTestsWatchLibrary"],', simulator)
        # The device build builds the bundle, which links, rather than the library, which compiles.
        self.assertIn('targets = [":GreetingsTestsWatchSimulator"],', device)
        self.assertIn('platform = "watchos",', device)
        self.assertIn('"@platforms//os:macos": [],', device)
        self.assertIn('name = "GreetingsTestsSimulator",', build.split("ios_unit_test(\n")[1])
        self.assertEqual(table["simulator_labels"]("GreetingsTests"),
                         ["//Tests/GreetingsTests:GreetingsTestsSimulator", "//Tests/GreetingsTests:GreetingsTestsWatchSimulator"])

    def test_ios_simulator_tests_take_the_shared_runner_with_the_module_named(self):
        directory = self.render(self.scratch / "ios-runner-library", "--library", "--simulator")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text().replace("SIMULATOR_TESTS = []", 'SIMULATOR_TESTS = ["GreetingsTests"]', 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        simulator = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text().split("ios_unit_test(\n")[1].split("\n)\n")[0]
        self.assertIn('runner = "//tools/test_host:runner",', simulator)
        self.assertIn('env = {"PRODUCT_MODULE_NAME": "GreetingsTests", "SWT_EXPERIMENTAL_MAXIMUM_PARALLELIZATION_WIDTH": "1"},', simulator)
        self.assertIn('platform = "ios",', (directory / "tools" / "test_host" / "BUILD.bazel").read_text())
        self.assertTrue((directory / "tools" / "apple_simulator" / "test_runner.bzl").is_file())
        # The tvOS and visionOS hosts' code comes with those options alone.
        self.assertFalse((directory / "tools" / "apple_simulator" / "test_host").exists())

    def test_a_runner_without_a_device_fails_naming_the_device_type_attribute_and_the_flag(self):
        directory = self.render(self.scratch / "ios-runner-device", "--library", "--simulator")

        rule = (directory / "tools" / "apple_simulator" / "test_runner.bzl").read_text()
        host = (directory / "tools" / "test_host" / "BUILD.bazel").read_text()
        guide = (directory / "docs" / "agents" / "module-graph.md").read_text()

        expected = ('fail(("{} names no simulator device: set `device_type` on it, as `xcrun simctl list devicetypes` " +\n'
                    '              "names one (device_type = \\"iPhone 16 Pro\\"), or --ios_simulator_device in .bazelrc").format(ctx.label))')
        self.assertIn(expected, rule)
        self.assertIn('`device_type = "iPhone 16 Pro"`', host)
        self.assertIn("sets `device_type` on the runner in `tools/test_host/BUILD.bazel`", guide)

    def test_every_generated_simulator_test_runs_its_suites_one_at_a_time(self):
        app = self.render(self.scratch / "serial-suites-app", "--app")
        library = self.render(self.scratch / "serial-suites-library", "--library", "--simulator", "--watchos", "--tvos", "--visionos")
        modules = library / "scripts" / "modules.py"
        modules.write_text(modules.read_text().replace("\nSIMULATOR_TESTS = []", '\nSIMULATOR_TESTS = ["GreetingsTests"]', 1))
        result = run(sys.executable, "scripts/modules.py", cwd=library)
        self.assertEqual(result.returncode, 0, result.stderr)
        expected_width = '"SWT_EXPERIMENTAL_MAXIMUM_PARALLELIZATION_WIDTH": "1"'
        expected_rules = {"GreetingFeatureTests", "GreetingsTestsSimulator", "GreetingsTestsWatchSimulator",
                          "GreetingsTestsTVSimulator", "GreetingsTestsVisionSimulator"}

        rules = {}
        for directory in (app, library):
            for build in (directory / "Tests").rglob("BUILD.bazel"):
                for rule in re.findall(r"^(?:ios|watchos|tvos|visionos)_unit_test\(\n.*?^\)", build.read_text(), re.M | re.S):
                    rules[re.search(r'name = "([^"]+)"', rule).group(1)] = rule

        self.assertLessEqual(expected_rules, set(rules))
        for name, rule in rules.items():
            environment = re.search(r"^    env = \{(.*)\},$", rule, re.M)
            self.assertIsNotNone(environment, rule)
            self.assertIn(expected_width, environment.group(1), name)

    def test_an_app_types_simulator_tests_take_the_shared_runner(self):
        directory = self.render(self.scratch / "ios-runner-app", "--app")

        build = (directory / "Tests" / "GreetingFeatureTests" / "BUILD.bazel").read_text()

        self.assertIn('runner = "//tools/test_host:runner",', build.split("ios_unit_test(\n")[1].split("\n)\n")[0])
        self.assertTrue((directory / "tools" / "apple_simulator" / "test_runner.template.sh").is_file())

    def test_every_xcode_test_bundle_takes_the_runner_that_archives_its_result_bundle(self):
        directory = self.render(self.scratch / "xcresult-archive", "--library", "--simulator")

        bundle = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text().split("macos_unit_test(\n")[1].split("\n)\n")[0]
        tools = (directory / "tools" / "BUILD.bazel").read_text()
        runner = tools.split("macos_test_runner(\n")[1].split("\n)\n")[0]
        module = (directory / "MODULE.bazel").read_text()
        simulator = (directory / "tools" / "apple_simulator" / "test_runner.template.sh").read_text()

        self.assertIn('runner = "//tools:macos_test_runner",', bundle)
        self.assertIn('post_action = ":archive_result_bundle",', runner)
        self.assertIn("post_action_determines_exit_code = False,", runner)
        self.assertIn('tags = ["manual"],', runner)
        self.assertIn('srcs = ["archive_result_bundle.sh"],', tools)
        self.assertTrue(os.access(directory / "tools" / "archive_result_bundle.sh", os.X_OK))
        self.assertIn('\nbazel_dep(name = "rules_shell", version = ', module)
        self.assertIn('/usr/bin/ditto -c -k --keepParent "$result_bundle" "$result_bundle.zip"', simulator)

    @unittest.skipUnless(sys.platform == "darwin", "ditto is macOS's")
    def test_the_post_action_leaves_one_archive_in_place_of_the_bundle_and_never_fails(self):
        directory = self.render(self.scratch / "xcresult-post-action", "--library")
        script = directory / "tools" / "archive_result_bundle.sh"
        outputs = self.scratch / "xcresult-outputs"
        bundle = outputs / "tests.xcresult"
        (bundle / "Data").mkdir(parents=True)
        for index in range(50):
            (bundle / "Data" / f"data.{index}").write_text(f"{index}\n")

        environment = {k: v for k, v in os.environ.items() if k != "TEST_XCRESULT_BUNDLE_PATH"}

        archived = subprocess.run(["bash", str(script)], cwd=outputs, capture_output=True, text=True,
                                  env={**environment, "TEST_XCRESULT_BUNDLE_PATH": str(bundle)})
        missing = subprocess.run(["bash", str(script)], cwd=outputs, capture_output=True, text=True,
                                 env={**environment, "TEST_XCRESULT_BUNDLE_PATH": str(outputs / "absent.xcresult")})
        unset = subprocess.run(["bash", str(script)], cwd=outputs, capture_output=True, text=True, env=environment)

        self.assertEqual(archived.returncode, 0, archived.stderr)
        self.assertEqual(sorted(path.name for path in outputs.iterdir()), ["tests.xcresult.zip"])
        listing = subprocess.run(["unzip", "-Z1", str(outputs / "tests.xcresult.zip")], capture_output=True, text=True,
                                 check=True).stdout.split()
        self.assertEqual(len([name for name in listing if name.startswith("tests.xcresult/Data/data.")]), 50)
        self.assertEqual((missing.returncode, unset.returncode), (0, 0))

    def test_tvos_and_visionos_simulator_test_targets_get_their_own_simulator_tests_and_device_builds(self):
        directory = self.render(self.scratch / "tvos-visionos-library", "--library", "--tvos", "--visionos")
        modules = directory / "scripts" / "modules.py"

        result = run(sys.executable, "scripts/modules.py", cwd=directory)
        table = runpy.run_path(str(modules))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((directory / "tools" / "apple_simulator" / "test_runner.bzl").is_file())
        self.assertFalse((directory / "tools" / "watchos").exists())
        self.assertIn("--local_resources=simulator=1", (directory / ".bazelrc").read_text())
        build = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        self.assertNotIn("watchos_unit_test", build)
        cases = [
            ("tvos", "TV", "18.0"),
            ("visionos", "Vision", "2.0"),
        ]
        for platform, stem, minimum in cases:
            simulator = build.split(f"{platform}_unit_test(\n")[1].split("\n)\n")[0]
            device = [block for block in build.split("apple_device_build_test(\n")[1:]
                      if f'platform = "{platform}",' in block][0].split("\n)\n")[0]
            self.assertIn(f'load("@rules_apple//apple:{platform}.bzl", "{platform}_unit_test")', build)
            self.assertIn(f'name = "GreetingsTests{stem}Simulator",', simulator)
            self.assertIn(f'runner = "//tools/{platform}:runner",', simulator)
            self.assertIn(f'minimum_os_version = "{minimum}",', simulator)
            self.assertIn(f'deps = [":GreetingsTests{stem}Library"],', simulator)
            self.assertIn(f'targets = [":GreetingsTests{stem}Simulator"],', device)
        self.assertEqual(table["simulator_labels"]("GreetingsTests"),
                         ["//Tests/GreetingsTests:GreetingsTestsTVSimulator", "//Tests/GreetingsTests:GreetingsTestsVisionSimulator"])
        for platform, device_type in [("tvos", "Apple TV 4K (3rd generation)"), ("visionos", "Apple Vision Pro")]:
            runner = (directory / "tools" / platform / "BUILD.bazel").read_text()
            self.assertIn(f'platform = "{platform}",', runner)
            self.assertIn(f'device_type = "{device_type}",', runner)

    def test_a_hosted_target_runs_inside_each_platforms_host_and_builds_a_hostless_copy_for_devices(self):
        directory = self.render(self.scratch / "hosted-library", "--library", "--watchos", "--tvos", "--visionos")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text().replace("HOSTED_SIMULATOR_TESTS = []", 'HOSTED_SIMULATOR_TESTS = ["GreetingsTests"]', 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        for platform, stem in [("watchos", "Watch"), ("tvos", "TV"), ("visionos", "Vision")]:
            simulator = build.split(f"{platform}_unit_test(\n    name = \"GreetingsTests{stem}Simulator\"")[1].split("\n)\n")[0]
            device_bundle = build.split(f"{platform}_unit_test(\n    name = \"GreetingsTests{stem}DeviceBundle\"")[1].split("\n)\n")[0]
            device = [block for block in build.split("apple_device_build_test(\n")[1:]
                      if f'platform = "{platform}",' in block][0].split("\n)\n")[0]
            self.assertIn(f'test_host = "//tools/{platform}:test_host",', simulator)
            self.assertIn('env = {"PRODUCT_MODULE_NAME": "GreetingsTests", "SWT_EXPERIMENTAL_MAXIMUM_PARALLELIZATION_WIDTH": "1"},', simulator)
            self.assertNotIn("test_host", device_bundle)
            self.assertIn('"manual"', device_bundle)
            self.assertIn(f'deps = [":GreetingsTests{stem}Library"],', device_bundle)
            self.assertIn(f'targets = [":GreetingsTests{stem}DeviceBundle"],', device)
        for platform in ("watchos", "tvos", "visionos"):
            self.assertIn('name = "test_host",', (directory / "tools" / platform / "BUILD.bazel").read_text())
        # The watch host is a watch-only app whose delegate holds the views ViewInspector hosts.
        self.assertIn("WKWatchOnly", (directory / "tools" / "watchos" / "Info.plist").read_text())
        self.assertIn("let testViewSubject",
                      (directory / "tools" / "apple_simulator" / "test_host" / "TestHostDelegate.swift").read_text())

    def test_check_refuses_a_hosted_target_with_no_platform_run_or_a_host_out_of_step(self):
        cases = [
            ([], None, "only watchOS, tvOS and visionOS simulator tests run hosted"),
            (["--watchos"], ("watchos", 'minimum_os_version = "11.0"', 'minimum_os_version = "10.0"'),
             "tools/watchos:test_host's minimum_os_version is 10.0 but WATCHOS_MINIMUM is 11.0"),
            (["--tvos"], ("tvos", 'minimum_os_version = "18.0"', 'minimum_os_version = "17.0"'),
             "tools/tvos:test_host's minimum_os_version is 17.0 but TVOS_MINIMUM is 18.0"),
        ]
        for options, host_edit, expected_message in cases:
            directory = self.render(self.scratch / f"hosted-check{''.join(options)}", "--library", *options)
            modules = directory / "scripts" / "modules.py"
            modules.write_text(modules.read_text().replace("HOSTED_SIMULATOR_TESTS = []", 'HOSTED_SIMULATOR_TESTS = ["GreetingsTests"]', 1))
            if host_edit:
                platform, *host_edit = host_edit
                host = directory / "tools" / platform / "BUILD.bazel"
                self.assertIn(host_edit[0], host.read_text())
                host.write_text(host.read_text().replace(*host_edit))

            result = run(sys.executable, "scripts/modules.py", cwd=directory)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn(expected_message, result.stderr)

    def test_simulator_test_minimums_raise_one_targets_deployment_target_on_one_platform(self):
        directory = self.render(self.scratch / "minimums-library", "--library", "--watchos", "--visionos")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text().replace(
            "SIMULATOR_TEST_MINIMUMS = {}", 'SIMULATOR_TEST_MINIMUMS = {"GreetingsTests": {"visionos": "26.0"}}', 1)
            .replace("HOSTED_SIMULATOR_TESTS = []", 'HOSTED_SIMULATOR_TESTS = ["GreetingsTests"]', 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        for name, expected in [("GreetingsTestsVisionSimulator", "26.0"), ("GreetingsTestsVisionDeviceBundle", "26.0"),
                               ("GreetingsTestsWatchSimulator", "11.0"), ("GreetingsTestsWatchDeviceBundle", "11.0")]:
            block = build.split(f'    name = "{name}",\n')[1].split("\n)\n")[0]
            self.assertIn(f'minimum_os_version = "{expected}",', block, name)

    def test_check_refuses_a_simulator_test_minimum_for_an_unknown_platform_an_unlisted_target_or_no_higher_version(self):
        cases = [
            ('{"GreetingsTests": {"ios": "26.0"}}', "a minimum for ios, which isn't watchos, tvos or visionos"),
            ('{"GreetingsTests": {"tvos": "26.0"}}', "a tvos minimum, but TVOS_SIMULATOR_TESTS doesn't list it"),
            ('{"GreetingsTests": {"visionos": "2.0"}}', "which isn't a version above VISIONOS_MINIMUM (2.0)"),
            ('{"GreetingsTests": {"visionos": "latest"}}', "'latest' for visionos, which isn't a version above"),
            ('{"GreetingsTests": {"visionos": "26"}}', None),
        ]
        directory = self.render(self.scratch / "minimums-check", "--library", "--visionos")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        for table, expected_message in cases:
            modules.write_text(original.replace("SIMULATOR_TEST_MINIMUMS = {}", f"SIMULATOR_TEST_MINIMUMS = {table}", 1))

            result = run(sys.executable, "scripts/modules.py", cwd=directory)

            if expected_message is None:
                self.assertEqual(result.returncode, 0, result.stderr)
            else:
                self.assertNotEqual(result.returncode, 0, table)
                self.assertIn(expected_message, result.stderr)

    def test_simulator_view_tests_leave_snapshot_testing_out_and_modules_on_apple_only_packages_get_no_platform_docs(self):
        directory = self.render(self.scratch / "views-simulators", "--library", "--views", "--simulator", "--watchos",
                                "--visionos")
        modules = directory / "scripts" / "modules.py"
        text = modules.read_text()
        for table in ("SIMULATOR_TESTS", "WATCH_SIMULATOR_TESTS", "VISIONOS_SIMULATOR_TESTS"):
            text = re.sub(rf"^{table} = \[[^\]]*\]", f'{table} = ["GreetingsTests", "GreetingsUITests"]', text,
                          count=1, flags=re.M)
        row = 'Replace with the first real view module.", ["Greetings"'
        self.assertIn(row, text)
        text = text.replace(row, row + ', "viewinspector/ViewInspector"', 1)
        modules.write_text(text.replace("HOSTED_SIMULATOR_TESTS = []", 'HOSTED_SIMULATOR_TESTS = ["GreetingsUITests"]', 1)
                           .replace("SIMULATOR_TEST_MINIMUMS = {}",
                                    'SIMULATOR_TEST_MINIMUMS = {"GreetingsUITests": {"visionos": "26.0"}}', 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (directory / "Tests" / "GreetingsUITests" / "BUILD.bazel").read_text()
        mac = build.split('    name = "GreetingsUITestsLibrary",\n')[1].split("\n)\n")[0]
        self.assertIn("SnapshotTesting", mac)
        self.assertIn("__Snapshots__", build)
        for stem in ("Simulator", "Watch", "Vision"):
            library = build.split(f'    name = "GreetingsUITests{stem}Library",\n')[1].split("\n)\n")[0]
            self.assertIn("ViewInspector", library, stem)
            self.assertNotIn("SnapshotTesting", library, stem)
        self.assertIn('test_host = "//tools/watchos:test_host",', build)
        self.assertNotIn("SymbolGraph", (directory / "Sources" / "GreetingsUI" / "BUILD.bazel").read_text())
        # The umbrella reaches ViewInspector through GreetingsUI.
        self.assertNotIn("SymbolGraph", (directory / "Sources" / NAME / "BUILD.bazel").read_text())
        greetings = (directory / "Sources" / "Greetings" / "BUILD.bazel").read_text()
        self.assertIn('":GreetingsWatchOSSymbolGraph"', greetings)
        self.assertIn('":GreetingsVisionOSSymbolGraph"', greetings)
        self.assertIn('"@swiftpkg_viewinspector//:ViewInspector.rspm"', (directory / "MODULE.bazel").read_text())

    def test_add_tvos_to_a_watchos_library_keeps_the_shared_runner_and_adds_its_own(self):
        project = self.project("add-tvos", {"watchos": True}, "--library", "--watchos")
        self.own_edits(project)
        expected = self.render(self.scratch / "expected-tvos", "--library", "--watchos", "--tvos")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")

        result = self.template_py("add", str(project), "--tvos")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)
        self.assertIn(b'TVOS_SIMULATOR_TESTS = ["GreetingsTests"]', actual["scripts/modules.py"])
        self.assertIn(b'WATCH_SIMULATOR_TESTS = ["GreetingsTests"]', actual["scripts/modules.py"])
        self.assertEqual(actual[".bazelrc"].count(b"--local_resources=simulator=1"), 1)
        stamp = json.loads((project / ".template.json").read_text())
        self.assertTrue(stamp["tvos"])
        self.assertFalse(stamp.get("visionos", False))

    def test_add_tvos_and_visionos_refuse_a_type_they_dont_apply_to(self):
        project = self.project("add-tvos-server", {"type": "server"}, "--server")

        for option in ("--tvos", "--visionos"):
            result = self.template_py("add", str(project), option)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn(f"{option} doesn't apply to the server type", result.stderr)

    def test_check_refuses_tvos_and_visionos_simulator_tests_without_their_tools_or_out_of_step_with_platforms(self):
        directory = self.render(self.scratch / "no-tvos", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        cases = []
        for table, platform, minimum, wrong in [("TVOS_SIMULATOR_TESTS", "tvos", 'TVOS_MINIMUM = "18.0"', 'TVOS_MINIMUM = "17.0"'),
                                                ("VISIONOS_SIMULATOR_TESTS", "visionos", 'VISIONOS_MINIMUM = "2.0"', 'VISIONOS_MINIMUM = "1.0"')]:
            listed = original.replace(f"{table} = []", f'{table} = ["GreetingsTests"]', 1)
            cases += [
                (listed, f"needs tools/{platform}", f"./template.py add <project> --{platform}"),
                (listed.replace(minimum, wrong, 1), "keep the two in step", minimum.split(" ")[0]),
                (original.replace(f"{table} = []", f'{table} = ["NoSuchTests"]', 1),
                 f"{table} names unknown test target NoSuchTests", "NoSuchTests"),
            ]
        for text, expected_message, expected_hint in cases:
            self.assertNotEqual(text, original)
            modules.write_text(text)

            result = run(sys.executable, "scripts/modules.py", cwd=directory)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn(expected_message, result.stderr)
            self.assertIn(expected_hint, result.stderr)

    def test_check_refuses_watch_simulator_tests_without_tools_watchos_or_out_of_step_with_platforms(self):
        directory = self.render(self.scratch / "no-watchos", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        listed = original.replace("WATCH_SIMULATOR_TESTS = []", 'WATCH_SIMULATOR_TESTS = ["GreetingsTests"]', 1)
        cases = [
            (listed, "needs tools/watchos", "./template.py add <project> --watchos"),
            (listed.replace('WATCHOS_MINIMUM = "11.0"', 'WATCHOS_MINIMUM = "10.0"', 1), "keep the two in step", "WATCHOS_MINIMUM"),
            (original.replace("WATCH_SIMULATOR_TESTS = []", 'WATCH_SIMULATOR_TESTS = ["NoSuchTests"]', 1),
             "WATCH_SIMULATOR_TESTS names unknown test target NoSuchTests", "NoSuchTests"),
        ]
        for text, expected_message, expected_hint in cases:
            self.assertNotEqual(text, original)
            modules.write_text(text)

            result = run(sys.executable, "scripts/modules.py", cwd=directory)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn(expected_message, result.stderr)
            self.assertIn(expected_hint, result.stderr)

    def test_mutate_adds_the_mutant_to_an_ios_simulator_tests_own_environment_list_once(self):
        directory = self.render(self.scratch / "mutate-ios-environment", "--library", "--simulator", "--mutation")
        modules = directory / "scripts" / "modules.py"
        text = modules.read_text().replace("SIMULATOR_TESTS = []", 'SIMULATOR_TESTS = ["GreetingsTests"]', 1)
        modules.write_text(text.replace("TEST_ENVIRONMENT = {}", 'TEST_ENVIRONMENT = {"GreetingsTests": ["GREETING"]}', 1))
        self.assertEqual(run(sys.executable, "scripts/modules.py", cwd=directory).returncode, 0)
        git("init", "-q", "-b", "main", cwd=directory)
        git("add", "-A", cwd=directory)
        work = self.scratch / "mutate-ios-environment-work"
        script = (
            "import runpy, sys\n"
            "sys.argv = ['scripts/mutate.py', 'Greetings']\n"
            "mutate = runpy.run_path('scripts/mutate.py', run_name='mutate')\n"
            "mutate['sync_bazel_workspace'](['Greetings'], ['GreetingsTests'])\n"
            "print(mutate['BAZEL_WORK'])\n"
        )

        result = subprocess.run([sys.executable, "-c", script], cwd=directory, capture_output=True, text=True,
                                env={**os.environ, f"{NAME.upper()}_MUTATION_DIR": str(work)})

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (pathlib.Path(result.stdout.strip()) / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        simulator = build.split("ios_unit_test(\n")[1].split("\n)\n")[0]
        self.assertEqual(simulator.count("env_inherit"), 1, simulator)
        self.assertIn(f'env_inherit = ["{NAME.upper()}_MUTANT", "GREETING"],', simulator)

    def test_mutate_adds_the_mutant_to_an_apps_simulator_only_tests(self):
        directory = self.render(self.scratch / "mutate-app", "--app", "--mutation")
        git("init", "-q", "-b", "main", cwd=directory)
        git("add", "-A", cwd=directory)
        work = self.scratch / "mutate-app-work"
        script = (
            "import runpy, sys\n"
            "sys.argv = ['scripts/mutate.py', 'GreetingFeature']\n"
            "mutate = runpy.run_path('scripts/mutate.py', run_name='mutate')\n"
            "mutate['sync_bazel_workspace'](['GreetingFeature'], ['GreetingFeatureTests'])\n"
            "print(mutate['BAZEL_WORK'])\n"
        )

        result = subprocess.run([sys.executable, "-c", script], cwd=directory, capture_output=True, text=True,
                                env={**os.environ, f"{NAME.upper()}_MUTATION_DIR": str(work)})

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (pathlib.Path(result.stdout.strip()) / "Tests" / "GreetingFeatureTests" / "BUILD.bazel").read_text()
        simulator = build.split("ios_unit_test(\n")[1].split("\n)\n")[0]
        self.assertIn(f'env_inherit = ["{NAME.upper()}_MUTANT"],', simulator)
        self.assertIn('"SWT_EXPERIMENTAL_MAXIMUM_PARALLELIZATION_WIDTH": "1"', simulator)

    def test_mutate_passes_the_mutant_into_the_watch_and_tvos_simulator_tests(self):
        for platform, stem in [("watchos", "Watch"), ("tvos", "TV")]:
            directory = self.render(self.scratch / f"mutate-{platform}", "--library", f"--{platform}", "--mutation")
            git("init", "-q", "-b", "main", cwd=directory)
            git("add", "-A", cwd=directory)
            work = self.scratch / f"mutate-{platform}-work"
            script = (
                "import runpy, sys\n"
                "sys.argv = ['scripts/mutate.py', 'Greetings']\n"
                "mutate = runpy.run_path('scripts/mutate.py', run_name='mutate')\n"
                "print(mutate['TABLE']['simulator_labels']('GreetingsTests'))\n"
                "mutate['sync_bazel_workspace'](['Greetings'], ['GreetingsTests'])\n"
                "print(mutate['BAZEL_WORK'])\n"
            )

            result = subprocess.run([sys.executable, "-c", script], cwd=directory, capture_output=True, text=True,
                                    env={**os.environ, f"{NAME.upper()}_MUTATION_DIR": str(work)})

            self.assertEqual(result.returncode, 0, result.stderr)
            labels, bazel_work = result.stdout.splitlines()
            self.assertEqual(labels, f"['//Tests/GreetingsTests:GreetingsTests{stem}Simulator']")
            build = (pathlib.Path(bazel_work) / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
            simulator = build.split(f"{platform}_unit_test(\n")[1].split("\n)\n")[0]
            self.assertIn(f'env_inherit = ["{NAME.upper()}_MUTANT"],', simulator)
            self.assertNotIn("_MUTANT", (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text())

    def watch_runner(self, directory, device_type, runtimes, spawn_log, spawn_status=0,
                     platform=("watchos", "watchOS", "watchOS", "WatchSimulator"), host=False, test_env="",
                     test_filter=""):
        """The shared simulator runner's script with `platform`'s placeholders filled (watchOS's unless
        given: the platform, its name, its runtime prefix, its simulator directory), and a stand-in `xcrun` on PATH that
        records each call in `calls` and plays a simulator: `runtimes` is what `simctl list runtimes`
        prints. A stand-in `xcodebuild` copies each xctestrun file it is given to `xctestrun.<n>`,
        records `overlap` when two runs are inside it at once, then prints `spawn_log` and exits
        `spawn_status`. With `host`, the test names a host app."""
        bazel_name, name, runtime_prefix, simulator_directory = platform
        rendered = self.render(directory, "--library", "--simulator" if bazel_name == "ios" else f"--{bazel_name}")
        template = (rendered / "tools" / "apple_simulator" / "test_runner.template.sh").read_text()
        bundle = directory / "Demo.xctest"
        bundle.mkdir()
        host_app = directory / "Host.app"
        if host:
            host_app.mkdir()
            (host_app / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.example.host"}))
        script = directory / "runner.sh"
        script.write_text(template.replace("%(device_type)s", device_type).replace("%(os_version)s", "27.2")
                          .replace("%(platform)s", bazel_name).replace("%(platform_name)s", name)
                          .replace("%(runtime_prefix)s", runtime_prefix).replace("%(simulator_directory)s", simulator_directory)
                          .replace("%(test_bundle_path)s", str(bundle))
                          .replace("%(test_host_path)s", str(host_app) if host else "")
                          .replace("%(test_env)s", test_env)
                          .replace("%(test_env_inherit)s", "()").replace("%(test_filter)s", test_filter))
        bin_directory = directory / "bin"
        bin_directory.mkdir()
        (directory / "spawn.log").write_text(spawn_log)
        xcrun = bin_directory / "xcrun"
        xcrun.write_text(
            "#!/bin/bash\n"
            f'state="{directory}"\n'
            'echo "$*" >> "$state/calls"\n'
            'case "$1 $2" in\n'
            f'  "simctl list") if [ "$3" = runtimes ]; then printf "%s\\n" {json.dumps(runtimes)}; '
            'elif [ -f "$state/device" ]; then echo "    $(cat "$state/device")"; fi ;;\n'
            '  "simctl create") sleep 1; udid=0A1B2C3D-0000-0000-0000-00000000000$(ls "$state" | grep -c created); '
            'touch "$state/created.$$"; echo "$3 ($udid) (Shutdown)" > "$state/device"; echo "$udid" ;;\n'
            '  "simctl bootstatus") ;;\n'
            '  "simctl uninstall") echo "uninstall $3 $4" >> "$state/order"; exit "$(cat "$state/uninstall_status")" ;;\n'
            '  *) ;;\n'
            "esac\n")
        xcrun.chmod(0o755)
        xcodebuild = bin_directory / "xcodebuild"
        xcodebuild.write_text(
            "#!/bin/bash\n"
            f'state="{directory}"\n'
            'echo "xcodebuild $*" >> "$state/calls"\n'
            'echo "xcodebuild starts" >> "$state/order"\n'
            'while [ $# -gt 0 ]; do if [ "$1" = -xctestrun ]; then cp "$2" "$state/xctestrun.$$"; fi; shift; done\n'
            # mkdir is atomic: a second run inside at once can't miss the first.
            'mkdir "$state/running" 2>/dev/null || touch "$state/overlap"\n'
            'sleep 1; rmdir "$state/running" 2>/dev/null\n'
            'echo "xcodebuild ends" >> "$state/order"\n'
            'cat "$state/spawn.log"; exit "$(cat "$state/status")"\n')
        xcodebuild.chmod(0o755)
        (directory / "status").write_text(str(spawn_status))
        (directory / "uninstall_status").write_text("0")
        simulator = f"/tmp/bazel-{bazel_name}-test-{re.sub('[^A-Za-z0-9]', '-', device_type)}-27.2"
        self.addCleanup(lambda: pathlib.Path(f"{simulator}.lock").unlink(missing_ok=True))
        self.addCleanup(lambda: pathlib.Path(f"{simulator}.run.lock").unlink(missing_ok=True))
        environment = {**os.environ, "PATH": f"{bin_directory}:{os.environ['PATH']}", "TEST_TMPDIR": str(directory),
                       "DEVELOPER_DIR": str(directory / "Developer")}
        return script, environment

    def test_the_watch_runner_fails_a_failed_swift_testing_run_that_exits_zero(self):
        device_type = f"Watch Fails {os.getpid()}"
        script, environment = self.watch_runner(
            self.scratch / "watch-runner-fails", device_type, "watchOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.watchOS-27-2",
            '✘ Test "fails" recorded an issue\n✘ Test run with 3 tests in 1 suite failed after 0.002 seconds with 1 issue.\n')

        result = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=environment)

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("error: tests failed", result.stderr)

    def test_the_watch_runner_reuses_one_simulator_made_under_a_lock_and_never_shuts_it_down(self):
        directory = self.scratch / "watch-runner-shared"
        device_type = f"Watch Shared {os.getpid()}"
        script, environment = self.watch_runner(
            directory, device_type, "watchOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.watchOS-27-2",
            "✔ Test run with 3 tests in 1 suite passed after 0.002 seconds.\n")

        # Two at once, as two Bazel servers would run them, then a third once both are done.
        first, second = (subprocess.Popen(["bash", str(script)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          text=True, env=environment) for _ in range(2))
        outputs = [process.communicate() + (process.returncode,) for process in (first, second)]
        third = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=environment)

        for stdout, stderr, status in outputs + [(third.stdout, third.stderr, third.returncode)]:
            self.assertEqual(status, 0, stdout + stderr)
        calls = (directory / "calls").read_text().splitlines()
        self.assertEqual(sum(call.startswith("simctl create") for call in calls), 1, calls)
        self.assertIn(f"simctl create bazel-watchos-test-{device_type.replace(' ', '-')}-27.2 {device_type} "
                      "com.apple.CoreSimulator.SimRuntime.watchOS-27-2", calls)
        self.assertEqual(sum(call.startswith("xcodebuild test-without-building") for call in calls), 3, calls)
        self.assertFalse(any(call.startswith("simctl shutdown") for call in calls), calls)

    def test_the_watch_runner_says_how_to_install_a_missing_runtime(self):
        directory = self.scratch / "watch-runner-no-runtime"
        script, environment = self.watch_runner(
            directory, f"Watch Missing {os.getpid()}", "iOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.iOS-27-2",
            "✔ Test run with 3 tests in 1 suite passed after 0.002 seconds.\n")

        result = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=environment)

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("the watchOS 27.2 simulator runtime", result.stderr)
        self.assertIn("xcodebuild -downloadPlatform watchOS", result.stderr)
        self.assertFalse(any(call.startswith("simctl create") for call in (directory / "calls").read_text().splitlines()))

    def test_the_runner_uses_visionos_own_runtime_name_and_simulator_platform(self):
        directory = self.scratch / "vision-runner"
        device_type = f"Vision Shared {os.getpid()}"
        script, environment = self.watch_runner(
            directory, device_type, "visionOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.xrOS-27-2",
            "✔ Test run with 3 tests in 1 suite passed after 0.002 seconds.\n",
            platform=("visionos", "visionOS", "xrOS", "XRSimulator"))

        result = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=environment)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = (directory / "calls").read_text().splitlines()
        self.assertIn(f"simctl create bazel-visionos-test-{device_type.replace(' ', '-')}-27.2 {device_type} "
                      "com.apple.CoreSimulator.SimRuntime.xrOS-27-2", calls)
        self.assertIn("simctl list devices visionOS 27.2", calls)
        xctestrun = plistlib.loads(next(directory.glob("xctestrun.*")).read_bytes())["Demo"]
        self.assertEqual(xctestrun["TestHostPath"], "__PLATFORMS__/XRSimulator.platform/Developer/Library/Xcode/Agents/xctest")
        self.assertEqual(xctestrun["TestingEnvironmentVariables"]["DYLD_FALLBACK_FRAMEWORK_PATH"],
                         str(directory / "Developer" / "Platforms" / "XRSimulator.platform" / "Developer" / "Library"
                             / "Frameworks"))

    def test_a_hosted_run_writes_an_xctestrun_with_the_module_the_environment_and_grouped_filters(self):
        directory = self.scratch / "hosted-runner"
        script, environment = self.watch_runner(
            directory, f"TV Hosted {os.getpid()}", "tvOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.tvOS-27-2",
            "✔ Test run with 2 tests in 1 suite passed after 0.002 seconds.\n",
            platform=("tvos", "tvOS", "tvOS", "AppleTVSimulator"), host=True,
            test_env="PRODUCT_MODULE_NAME=DemoTests,GREETING=a<b")
        outputs = directory / "outputs"
        outputs.mkdir()
        environment = {**environment, "TEST_UNDECLARED_OUTPUTS_DIR": str(outputs),
                       "TESTBRIDGE_TEST_ONLY": "DemoTests.Suite/one(),Suite/two(),Other,-Skipped/three()"}

        result = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=environment)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        xctestrun = plistlib.loads(next(directory.glob("xctestrun.*")).read_bytes())["Demo"]
        self.assertEqual(xctestrun["ProductModuleName"], "DemoTests")
        self.assertEqual(xctestrun["TestHostPath"], "__TESTROOT__/Host.app")
        self.assertTrue(xctestrun["IsAppHostedTestBundle"])
        variables = xctestrun["TestingEnvironmentVariables"]
        self.assertEqual(variables["GREETING"], "a<b")
        self.assertNotIn("PRODUCT_MODULE_NAME", variables)
        self.assertEqual(variables["XCInjectBundleInto"], "__TESTHOST__/Host.app/Host")
        self.assertEqual(xctestrun["OnlyTestingIdentifiers"]["suites"],
                         [{"name": "Suite", "testFunctions": ["one()", "two()"]}, {"name": "Other"}])
        self.assertEqual(xctestrun["OnlyTestingIdentifiers"]["xctestClasses"],
                         [{"name": "Suite", "xctestMethods": ["one()", "two()"]}, {"name": "Other"}])
        self.assertEqual(xctestrun["SkipTestingIdentifiers"]["suites"], [{"name": "Skipped", "testFunctions": ["three()"]}])
        call = [line for line in (directory / "calls").read_text().splitlines() if line.startswith("xcodebuild")][0]
        self.assertIn(f"-resultBundlePath {outputs}/Demo.xcresult", call)

    def test_an_ios_run_filters_swift_testing_by_the_module_and_passes_bazels_outputs_directory(self):
        directory = self.scratch / "ios-runner"
        script, environment = self.watch_runner(
            directory, f"iPhone Filter {os.getpid()}", "iOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.iOS-27-2",
            "✔ Test run with 3 tests in 1 suite passed after 0.002 seconds.\n",
            platform=("ios", "iOS", "iOS", "iPhoneSimulator"), host=True,
            test_env="PRODUCT_MODULE_NAME=GreetingsTests", test_filter="-Slow")
        outputs = directory / "outputs"
        outputs.mkdir()
        environment = {**environment, "TEST_UNDECLARED_OUTPUTS_DIR": str(outputs),
                       "TESTBRIDGE_TEST_ONLY": "GreetingsTests.GreetingPropertyTests"}

        result = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=environment)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        xctestrun = plistlib.loads(next(directory.glob("xctestrun.*")).read_bytes())["Demo"]
        self.assertEqual(xctestrun["ProductModuleName"], "GreetingsTests")
        self.assertEqual(xctestrun["OnlyTestingIdentifiers"]["suites"], [{"name": "GreetingPropertyTests"}])
        # The test rule's own test_filter joins --test_filter's.
        self.assertEqual(xctestrun["SkipTestingIdentifiers"]["suites"], [{"name": "Slow"}])
        self.assertEqual(xctestrun["TestingEnvironmentVariables"]["TEST_UNDECLARED_OUTPUTS_DIR"], str(outputs))
        self.assertIn("iPhoneSimulator.platform/Developer/usr/lib/libXCTestBundleInject.dylib",
                      xctestrun["TestingEnvironmentVariables"]["DYLD_INSERT_LIBRARIES"])
        calls = (directory / "calls").read_text().splitlines()
        self.assertIn("simctl list devices iOS 27.2", calls)

    def test_a_hostless_run_has_the_agent_host_it_and_leaves_a_result_bundle_in_bazels_outputs(self):
        directory = self.scratch / "hostless-outputs"
        script, environment = self.watch_runner(
            directory, f"Watch Outputs {os.getpid()}", "watchOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.watchOS-27-2",
            "✔ Test run with 1 test in 1 suite passed after 0.002 seconds.\n")
        outputs = directory / "outputs"
        outputs.mkdir()

        result = subprocess.run(["bash", str(script)], capture_output=True, text=True,
                                env={**environment, "TEST_UNDECLARED_OUTPUTS_DIR": str(outputs)})

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        xctestrun = plistlib.loads(next(directory.glob("xctestrun.*")).read_bytes())["Demo"]
        self.assertEqual(xctestrun["TestHostPath"], "__PLATFORMS__/WatchSimulator.platform/Developer/Library/Xcode/Agents/xctest")
        self.assertFalse(xctestrun["IsAppHostedTestBundle"])
        variables = xctestrun["TestingEnvironmentVariables"]
        self.assertEqual(variables["TEST_UNDECLARED_OUTPUTS_DIR"], str(outputs))
        self.assertNotIn("DYLD_INSERT_LIBRARIES", variables)
        self.assertNotIn("XCInjectBundleInto", variables)
        call = [line for line in (directory / "calls").read_text().splitlines() if line.startswith("xcodebuild")][0]
        self.assertIn(f"-resultBundlePath {outputs}/Demo.xcresult", call)

    def test_hosted_runs_on_one_simulator_take_turns_for_the_whole_run(self):
        directory = self.scratch / "hosted-runner-turns"
        script, environment = self.watch_runner(
            directory, f"TV Turns {os.getpid()}", "tvOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.tvOS-27-2",
            "✔ Test run with 2 tests in 1 suite passed after 0.002 seconds.\n",
            platform=("tvos", "tvOS", "tvOS", "AppleTVSimulator"), host=True)

        processes = [subprocess.Popen(["bash", str(script)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, env=environment) for _ in range(3)]
        outputs = [process.communicate() + (process.returncode,) for process in processes]

        for stdout, stderr, status in outputs:
            self.assertEqual(status, 0, stdout + stderr)
        self.assertEqual(sum(line.startswith("xcodebuild") for line in (directory / "calls").read_text().splitlines()), 3)
        self.assertFalse((directory / "overlap").exists())

    def test_each_hosted_run_uninstalls_its_host_from_its_simulator_within_its_turn(self):
        directory = self.scratch / "hosted-runner-uninstall"
        script, environment = self.watch_runner(
            directory, f"TV Uninstall {os.getpid()}", "tvOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.tvOS-27-2",
            "✔ Test run with 2 tests in 1 suite passed after 0.002 seconds.\n",
            platform=("tvos", "tvOS", "tvOS", "AppleTVSimulator"), host=True)

        # Two at once, as two Bazel servers would run them.
        processes = [subprocess.Popen(["bash", str(script)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, env=environment) for _ in range(2)]
        outputs = [process.communicate() + (process.returncode,) for process in processes]

        for stdout, stderr, status in outputs:
            self.assertEqual(status, 0, stdout + stderr)
        udid = re.search(r"\((.+?)\)", (directory / "device").read_text()).group(1)
        turn = [f"uninstall {udid} com.example.host", "xcodebuild starts", "xcodebuild ends"]
        self.assertEqual((directory / "order").read_text().splitlines(), turn * 2)

    def test_a_hosted_run_fails_before_its_tests_when_the_earlier_host_cant_be_uninstalled(self):
        directory = self.scratch / "hosted-runner-uninstall-fails"
        script, environment = self.watch_runner(
            directory, f"TV Stuck {os.getpid()}", "tvOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.tvOS-27-2",
            "✔ Test run with 2 tests in 1 suite passed after 0.002 seconds.\n",
            platform=("tvos", "tvOS", "tvOS", "AppleTVSimulator"), host=True)
        (directory / "uninstall_status").write_text("1")

        result = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=environment)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("could not uninstall the earlier test host com.example.host", result.stdout + result.stderr)
        self.assertNotIn("xcodebuild starts", (directory / "order").read_text())

    def test_a_hostless_run_uninstalls_nothing(self):
        directory = self.scratch / "hostless-runner-uninstall"
        script, environment = self.watch_runner(
            directory, f"Watch Hostless {os.getpid()}", "watchOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.watchOS-27-2",
            "✔ Test run with 3 tests in 1 suite passed after 0.002 seconds.\n")

        result = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=environment)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((directory / "order").read_text().splitlines(), ["xcodebuild starts", "xcodebuild ends"])

    def test_a_runner_script_that_stops_before_its_end_fails(self):
        # macOS's bash 3.2, the runner's shebang, exits 0 after either error when an EXIT trap is set.
        breakages = {"a syntax error": ("  # Suite name =>", "  # the host's\n  # Suite name =>"),
                     "an unset variable": ('log="$work/test.log"\n', 'log="$nowhere/test.log"\n')}
        for label, (line, broken) in breakages.items():
            with self.subTest(label):
                directory = self.scratch / f"broken-runner-{label.split()[-1]}"
                script, environment = self.watch_runner(
                    directory, f"Watch Broken {os.getpid()}",
                    "watchOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.watchOS-27-2",
                    "✔ Test run with 3 tests in 1 suite passed after 0.002 seconds.\n")
                text = script.read_text()
                self.assertEqual(text.count(line), 1)
                script.write_text(text.replace(line, broken))

                # In the test's directory: a comment run as code can redirect to a file.
                result = subprocess.run(["/bin/bash", str(script)], capture_output=True, text=True, env=environment,
                                        cwd=directory)

                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertFalse((directory / "order").exists())

    def test_a_hosted_run_that_cant_get_the_simulator_says_so_within_the_test_timeout(self):
        directory = self.scratch / "hosted-runner-wait"
        device_type = f"TV Wait {os.getpid()}"
        script, environment = self.watch_runner(
            directory, device_type, "tvOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.tvOS-27-2",
            "✔ Test run with 2 tests in 1 suite passed after 0.002 seconds.\n",
            platform=("tvos", "tvOS", "tvOS", "AppleTVSimulator"), host=True)
        lock = f"/tmp/bazel-tvos-test-{device_type.replace(' ', '-')}-27.2.run.lock"
        holder = subprocess.Popen(["/usr/bin/perl", "-MFcntl=:flock", "-e",
                                   'open(my $h, ">>", $ARGV[0]) or die; flock($h, LOCK_EX); print "held\n"; $| = 1; sleep 30',
                                   lock], stdout=subprocess.PIPE, text=True)
        self.addCleanup(holder.stdout.close)
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        self.assertEqual(holder.stdout.readline(), "held\n")

        result = subprocess.run(["bash", str(script)], capture_output=True, text=True,
                                env={**environment, "TEST_TIMEOUT": "4"}, timeout=20)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("waited 2s", result.stdout + result.stderr)
        self.assertFalse(any(line.startswith("xcodebuild") for line in (directory / "calls").read_text().splitlines()))

    def test_a_hostless_run_filters_and_skips_through_its_xctestrun(self):
        directory = self.scratch / "hostless-filter"
        script, environment = self.watch_runner(
            directory, f"Watch Filter {os.getpid()}", "watchOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.watchOS-27-2",
            "✔ Test run with 1 test in 1 suite passed after 0.002 seconds.\n")

        result = subprocess.run(["bash", str(script)], capture_output=True, text=True,
                                env={**environment, "TESTBRIDGE_TEST_ONLY": "Suite/one(),-Other"})

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        xctestrun = plistlib.loads(next(directory.glob("xctestrun.*")).read_bytes())["Demo"]
        self.assertEqual(xctestrun["OnlyTestingIdentifiers"]["suites"], [{"name": "Suite", "testFunctions": ["one()"]}])
        self.assertEqual(xctestrun["SkipTestingIdentifiers"]["suites"], [{"name": "Other"}])

    def test_the_tvos_runner_says_how_to_install_a_missing_runtime(self):
        directory = self.scratch / "tv-runner-no-runtime"
        script, environment = self.watch_runner(
            directory, f"TV Missing {os.getpid()}", "watchOS 27.2 (27.2) - com.apple.CoreSimulator.SimRuntime.watchOS-27-2",
            "✔ Test run with 3 tests in 1 suite passed after 0.002 seconds.\n",
            platform=("tvos", "tvOS", "tvOS", "AppleTVSimulator"))

        result = subprocess.run(["bash", str(script)], capture_output=True, text=True, env=environment)

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("the tvOS 27.2 simulator runtime", result.stderr)
        self.assertIn("xcodebuild -downloadPlatform tvOS", result.stderr)

    def test_a_test_target_in_test_executables_gets_each_executable_in_its_runfiles_and_environment(self):
        directory = self.render(self.scratch / "test-executables", "--library")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text()
                           .replace("EXECUTABLES = [\n", 'EXECUTABLES = [\n    ("Greeter", "Greets.", ["Greetings"]),\n    ("Waver", "Waves.", ["Greetings"]),\n', 1)
                           .replace("TEST_EXECUTABLES = {}", 'TEST_EXECUTABLES = {"GreetingsTests": ["Greeter", "Waver"]}', 1))
        for executable in ("Greeter", "Waver"):
            (directory / "Sources" / executable).mkdir()
            (directory / "Sources" / executable / "main.swift").write_text("import Greetings\n")

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        test = build.split("swift_test(\n")[1].split("\n)\n")[0]
        self.assertIn('    data = ["//Sources/Greeter", "//Sources/Waver"],\n', test)
        self.assertIn('    env = {\n        "Greeter": "$(rootpath //Sources/Greeter)",\n'
                      '        "Waver": "$(rootpath //Sources/Waver)",\n    },\n', test)
        library = build.split("swift_library(\n")[1].split("\n)\n")[0]
        self.assertNotIn("Sources/Greeter", library)
        umbrella = (directory / "Tests" / f"{NAME}Tests" / "BUILD.bazel").read_text()
        self.assertNotIn("rootpath", umbrella)

    def test_check_refuses_test_executables_for_an_unknown_target_an_unknown_executable_or_a_simulator_only_target(self):
        directory = self.render(self.scratch / "test-executables-refusals", "--library", "--ios")
        modules = directory / "scripts" / "modules.py"
        original = (modules.read_text()
                    .replace("EXECUTABLES = [\n", 'EXECUTABLES = [\n    ("Greeter", "Greets.", ["Greetings"]),\n', 1)
                    .replace("IOS_MODULES = []", 'IOS_MODULES = ["Screens"]', 1)
                    .replace("MODULES = [\n", 'MODULES = [\n    ("Screens", "App", "Screens.", ["Greetings"]),\n', 1)
                    .replace("TEST_TARGETS = [\n", 'TEST_TARGETS = [\n    ("ScreensTests", ["Screens"]),\n', 1))
        for path in ("Sources/Greeter/main.swift", "Sources/Screens/Screens.swift", "Tests/ScreensTests/ScreensTests.swift"):
            (directory / path).parent.mkdir(parents=True, exist_ok=True)
            (directory / path).write_text("import Foundation\n")
        cases = [
            ('{"MissingTests": ["Greeter"]}', "TEST_EXECUTABLES names unknown test target MissingTests"),
            ('{"GreetingsTests": ["Missing"]}', "TEST_EXECUTABLES gives GreetingsTests the unknown executable Missing"),
            ('{"ScreensTests": ["Greeter"]}', "ScreensTests runs in the simulator alone, which can't start Greeter"),
        ]
        for table, expected_message in cases:
            modules.write_text(original.replace("TEST_EXECUTABLES = {}", f"TEST_EXECUTABLES = {table}", 1))

            result = run(sys.executable, "scripts/modules.py", cwd=directory)

            self.assertNotEqual(result.returncode, 0, table)
            self.assertIn(expected_message, result.stderr)

    def test_a_source_reading_test_gets_the_manifest_and_every_targets_and_tests_swift_files_in_its_runfiles(self):
        directory = self.render(self.scratch / "source-reading", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        (directory / "Sources" / "Greeter").mkdir()
        (directory / "Sources" / "Greeter" / "main.swift").write_text("import Greetings\n")
        expected = ('    data = [\n        "//Sources/Greeter",\n        "//:Package.swift",\n        "//Sources/Greetings:srcs",\n'
                    f'        "//Sources/Greeter:srcs",\n        "//Sources/{NAME}:srcs",\n        "//Tests/GreetingsTests:srcs",\n'
                    f'        "//Tests/{NAME}Tests:srcs",\n        "//Tests/{NAME}TestSupport:srcs",\n    ],\n'
                    '    env = {\n        "Greeter": "$(rootpath //Sources/Greeter)",\n    },\n')
        # The Swift files and the DocC pages, in a catalog's folders too.
        filegroup = ('filegroup(\n    name = "srcs",\n    srcs = glob(["**/*.swift"], exclude = ["*.docc/**"]) + '
                     'glob(["*.docc/**/*.md"], allow_empty = True),\n')
        # Performance/ has no BUILD.bazel of its own, so the glob reaches it; no target of the tables is
        # in Tests/CompileFailures, whose fixtures break on purpose.
        tests_filegroup = ('filegroup(\n    name = "srcs",\n    srcs = glob(["**/*.swift"]),\n'
                           '    visibility = ["//Tests:__subpackages__"],\n)\n')
        performance = directory / "Tests" / "GreetingsTests" / "Performance"
        performance.mkdir()
        (performance / "GreetingSpeedTests.swift").write_text("import Testing\n")
        (directory / "Tests" / "CompileFailures").mkdir()
        (directory / "Tests" / "CompileFailures" / "Broken.swift").write_text("let broken: Int = \"\"\n")
        original = original.replace("PERFORMANCE_TESTS = [\n]", 'PERFORMANCE_TESTS = [\n    "GreetingsTests",\n]', 1)

        modules.write_text(original
                           .replace("EXECUTABLES = [\n", 'EXECUTABLES = [\n    ("Greeter", "Greets.", ["Greetings"]),\n', 1)
                           .replace("TEST_EXECUTABLES = {}", 'TEST_EXECUTABLES = {"GreetingsTests": ["Greeter"]}', 1)
                           .replace("SOURCE_READING_TESTS = []", 'SOURCE_READING_TESTS = ["GreetingsTests"]', 1))
        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        self.assertIn(expected, build.split("swift_test(\n")[1].split("\n)\n")[0])
        self.assertNotIn(":srcs", build.split("swift_library(\n")[1].split("\n)\n")[0])
        # Xcode starts the bundle elsewhere, so it alone moves itself to the root.
        self.assertIn('    deps = [":GreetingsTestsLibrary", "//tools:run_from_workspace"],',
                      build.split("macos_unit_test(\n")[1].split("\n)\n")[0])
        self.assertEqual(build.count("run_from_workspace"), 1)
        other = (directory / "Tests" / f"{NAME}Tests" / "BUILD.bazel").read_text()
        self.assertIn(f'    deps = [":{NAME}TestsLibrary"],\n', other.split("macos_unit_test(\n")[1])
        self.assertNotIn("run_from_workspace", other)
        self.assertIn('    name = "run_from_workspace",\n    srcs = ["run_from_workspace.c"],\n',
                      (directory / "tools" / "BUILD.bazel").read_text())
        self.assertTrue((directory / "tools" / "run_from_workspace.c").is_file())
        # The Performance/ tests don't get the sources, and no other target does.
        self.assertEqual(build.count('"//:Package.swift"'), 1)
        self.assertNotIn(":srcs", (directory / "Tests" / f"{NAME}Tests" / "BUILD.bazel").read_text())
        self.assertNotIn("CompileFailures", build)
        self.assertFalse((performance / "BUILD.bazel").exists())
        for test in ("GreetingsTests", f"{NAME}Tests", f"{NAME}TestSupport"):
            self.assertEqual((directory / "Tests" / test / "BUILD.bazel").read_text().count(tests_filegroup), 1, test)
        for source in ("Greetings", "Greeter", NAME):
            self.assertIn(filegroup, (directory / "Sources" / source / "BUILD.bazel").read_text(), source)
        self.assertIn('exports_files(["Package.swift"])', (directory / "BUILD.bazel").read_text())

        modules.write_text(original)
        self.assertEqual(run(sys.executable, "scripts/modules.py", cwd=directory).returncode, 0)
        self.assertNotIn("filegroup(", (directory / "Sources" / "Greetings" / "BUILD.bazel").read_text())
        self.assertNotIn("filegroup(", (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text())

    def test_a_source_reading_test_gets_the_simulator_only_test_targets_swift_files_too(self):
        directory = self.render(self.scratch / "source-reading-app", "--app")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text().replace("SOURCE_READING_TESTS = []", 'SOURCE_READING_TESTS = ["GreetingsTests"]', 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"//Tests/GreetingFeatureTests:srcs"', (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text())
        self.assertIn('filegroup(\n    name = "srcs",\n', (directory / "Tests" / "GreetingFeatureTests" / "BUILD.bazel").read_text())

    def test_a_source_reading_test_leaves_a_compiler_plugins_filegroup_to_its_swift_files(self):
        directory = self.render(self.scratch / "source-reading-plugin", "--library")
        modules = directory / "scripts" / "modules.py"
        package = '    ("swift-syntax", "https://github.com/swiftlang/swift-syntax", "range:603.0.0..<605.0.0"),\n'
        plugin = '("DemoMacros", "Macros", "Expands #demo.", ["swift-syntax/SwiftCompilerPlugin"])'
        modules.write_text(modules.read_text()
                           .replace("PACKAGES = [\n", "PACKAGES = [\n" + package, 1)
                           .replace("MACROS = []", f"MACROS = [{plugin}]", 1)
                           .replace("SOURCE_READING_TESTS = []", 'SOURCE_READING_TESTS = ["GreetingsTests"]', 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (directory / "Sources" / "DemoMacros" / "BUILD.bazel").read_text()
        self.assertEqual(build.count("filegroup("), 1)
        self.assertNotIn(".md", build)
        self.assertIn('"//Sources/DemoMacros:srcs"', (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text())

    def test_a_source_reading_test_takes_module_bazel_as_the_roots_marker_in_a_project_without_swiftpm(self):
        directory = self.render(self.scratch / "source-reading-no-swiftpm", "--mcp", "--no-swiftpm")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text().replace("SOURCE_READING_TESTS = []", 'SOURCE_READING_TESTS = ["ToolsTests"]', 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        build = (directory / "Tests" / "ToolsTests" / "BUILD.bazel").read_text()
        test = build.split("swift_test(\n")[1].split("\n)\n")[0]
        self.assertIn('    data = [\n        "//:MODULE.bazel",\n        "//Sources/Greetings:srcs",\n', test)
        self.assertIn('"//Sources/Tools:srcs"', test)
        self.assertNotIn("Package.swift", test)
        root = (directory / "BUILD.bazel").read_text()
        self.assertIn('exports_files(["MODULE.bazel"])', root)
        self.assertNotIn("Package.swift", root.split("exports_files(")[-1])

    def test_check_refuses_source_reading_tests_for_an_unknown_a_repeated_or_a_simulator_only_target(self):
        directory = self.render(self.scratch / "source-reading-refusals", "--library", "--ios")
        modules = directory / "scripts" / "modules.py"
        original = (modules.read_text()
                    .replace("IOS_MODULES = []", 'IOS_MODULES = ["Screens"]', 1)
                    .replace("MODULES = [\n", 'MODULES = [\n    ("Screens", "App", "Screens.", ["Greetings"]),\n', 1)
                    .replace("TEST_TARGETS = [\n", 'TEST_TARGETS = [\n    ("ScreensTests", ["Screens"]),\n', 1))
        cases = [
            ('["MissingTests"]', "SOURCE_READING_TESTS names unknown test target MissingTests"),
            ('["GreetingsTests", "GreetingsTests"]', "SOURCE_READING_TESTS lists GreetingsTests more than once"),
            ('["ScreensTests"]', "ScreensTests runs in the simulator alone, which can't read the repository's sources"),
        ]
        for table, expected_message in cases:
            modules.write_text(original.replace("SOURCE_READING_TESTS = []", f"SOURCE_READING_TESTS = {table}", 1))

            result = run(sys.executable, "scripts/modules.py", cwd=directory)

            self.assertNotEqual(result.returncode, 0, table)
            self.assertIn(expected_message, result.stderr)

    def test_mutate_counts_a_bundles_executables_among_the_performance_runs_sources(self):
        directory = self.render(self.scratch / "mutate-test-executables", "--library", "--mutation")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text()
                           .replace("EXECUTABLES = [\n", 'EXECUTABLES = [\n    ("Greeter", "Greets.", ["Greetings"]),\n    ("Unused", "Unused.", []),\n', 1)
                           .replace("TEST_EXECUTABLES = {}", 'TEST_EXECUTABLES = {"GreetingsTests": ["Greeter"]}', 1))
        for executable in ("Greeter", "Unused"):
            (directory / "Sources" / executable).mkdir()
            (directory / "Sources" / executable / "main.swift").write_text("import Greetings\n")
        self.assertEqual(run(sys.executable, "scripts/modules.py", cwd=directory).returncode, 0)
        git("init", "-q", "-b", "main", cwd=directory)
        git("add", "-A", cwd=directory)
        work = self.scratch / "mutate-test-executables-work"
        script = (
            "import runpy, sys\n"
            "sys.argv = ['scripts/mutate.py', 'Greetings']\n"
            "mutate = runpy.run_path('scripts/mutate.py', run_name='mutate')\n"
            "print(mutate['source_dirs'](['GreetingsTests']))\n"
            "mutate['sync_workspace'](['Greetings'], ['GreetingsTests'])\n"
            "print(mutate['WORK'])\n"
        )

        result = subprocess.run([sys.executable, "-c", script], cwd=directory, capture_output=True, text=True,
                                env={**os.environ, f"{NAME.upper()}_MUTATION_DIR": str(work)})

        self.assertEqual(result.returncode, 0, result.stderr)
        dirs, workspace = result.stdout.splitlines()
        self.assertIn("'Sources/Greeter'", dirs)
        self.assertNotIn("'Sources/Unused'", dirs)
        manifest = (pathlib.Path(workspace) / "Package.swift").read_text()
        self.assertIn('.executableTarget(name: "Greeter"', manifest)
        self.assertNotIn('.executableTarget(name: "Unused"', manifest)

    def test_a_mutant_test_runs_its_pinned_tests_then_every_test_and_passes_only_when_a_bundle_fails(self):
        directory = self.render(self.scratch / "mutant-test", "--library", "--mutation")
        rule = (directory / "tools" / "mutant_test.bzl").read_text()
        script = re.search(r'_SCRIPT = """(.*?)"""', rule, re.S).group(1)
        calls = directory / "calls"
        pinned = r"^(Suite/t\(\))(/|$)"
        # Stands in for a test bundle: records the mutant and the filter it ran with, then writes a
        # JUnit report and fails when its filter is FAIL_WHEN ("all" for an unfiltered run). It hangs
        # first when HANG is set, and with STALE fails a filtered run without a report, as a runner
        # does when the filter matches no test.
        bundle = directory / "bundle"
        bundle.write_text(
            "#!/bin/bash\n"
            f'echo "$DEMO_MUTANT $FROM_BUNDLE ${{TESTBRIDGE_TEST_ONLY:-all}}" >> "{calls}"\n'
            '[ -z "${HANG:-}" ] || sleep 30\n'
            '[ -z "${STALE:-}" ] || [ -z "${TESTBRIDGE_TEST_ONLY:-}" ] || exit 1\n'
            'if [ "${TESTBRIDGE_TEST_ONLY:-all}" = "$FAIL_WHEN" ]; then\n'
            "  echo '<testsuites><testsuite name=\"DemoTests.Suite\"><testcase name=\"t()\"><failure message=\"x\"/>"
            "</testcase></testsuite></testsuites>' > \"$XML_OUTPUT_FILE\"\n"
            "  exit 1\nfi\nexit 0\n")
        bundle.chmod(0o755)
        text = script.format(variable="DEMO_MUTANT", mutant=3, environment="export FROM_BUNDLE=env", limit=2,
                             bundles=f"//Tests/DemoTests:DemoTests\t./bundle\t{pinned}")
        cases = {"the pinned tests fail": {"FAIL_WHEN": pinned}, "only every test fails": {"FAIL_WHEN": "all"},
                 "every test passes": {"FAIL_WHEN": "none"}, "a bundle hangs": {"FAIL_WHEN": "none", "HANG": "1"},
                 "a stale pin matches no test": {"FAIL_WHEN": "none", "STALE": "1"}}
        expected = {"the pinned tests fail": (0, [f"3 env {pinned}"], True),
                    "only every test fails": (0, [f"3 env {pinned}", "3 env all"], True),
                    "every test passes": (1, [f"3 env {pinned}", "3 env all"], False),
                    "a bundle hangs": (0, [f"3 env {pinned}"], False),
                    "a stale pin matches no test": (1, [f"3 env {pinned}", "3 env all"], False)}
        actual = {}

        for name, variables in cases.items():
            calls.unlink(missing_ok=True)
            result = subprocess.run(["bash", "-c", text], cwd=directory, capture_output=True, text=True,
                                    env={**os.environ, "TEST_TMPDIR": str(directory), **variables})
            reported = "mutant_test: xml //Tests/DemoTests:DemoTests\n<testsuites>" in result.stdout
            actual[name] = (result.returncode, calls.read_text().splitlines(), reported)

        self.assertEqual(actual, expected)

    def test_a_mutant_test_runs_a_simulator_bundles_pinned_tests_by_identifier_and_counts_its_result_bundles_failures(self):
        directory = self.render(self.scratch / "mutant-test-simulator-pins", "--library", "--mutation")
        rule = (directory / "tools" / "mutant_test.bzl").read_text()
        script = re.search(r'_SCRIPT = """(.*?)"""', rule, re.S).group(1)
        # The simulator runner's filter form, run as Python: Starlark's join is Python's.
        identifiers = {}
        exec(re.search(r"^def _identifiers\(.*?^    return .*?$", rule, re.M | re.S).group(0), identifiers)
        pinned = identifiers["_identifiers"](["GreetingTests/defaults()", "GreetingTests/shown(colorScheme:)"])
        calls = directory / "calls"
        # Stands in for xcrun: a result bundle's tests, with one failed test case when the bundle
        # marked it failed.
        tools = directory / "tools-bin"
        tools.mkdir()
        (tools / "xcrun").write_text(
            '#!/bin/bash\nfor a in "$@"; do last="$a"; done\n'
            'result=Passed; [ "$(cat "$last/mark")" = failed ] && result=Failed\n'
            'echo "{\\"testNodes\\": [{\\"nodeType\\": \\"Test Suite\\", \\"children\\": [{\\"nodeType\\": \\"Test Case\\",'
            ' \\"nodeIdentifier\\": \\"GreetingTests/defaults()\\", \\"result\\": \\"$result\\"}]}]}"\n')
        (tools / "xcrun").chmod(0o755)
        # Stands in for a simulator bundle: records its filter, writes no JUnit XML, and fails with a
        # failed test in its result bundle when its filter is FAIL_WHEN ("all" for an unfiltered run).
        # With STALE a filtered run fails with no test failed, as the runner does when no test matches.
        bundle = directory / "bundle"
        bundle.write_text(
            "#!/bin/bash\n"
            f'echo "${{TESTBRIDGE_TEST_ONLY:-all}}" >> "{calls}"\n'
            'mkdir -p "$TEST_UNDECLARED_OUTPUTS_DIR/DemoTests.xcresult"\n'
            'if [ "${TESTBRIDGE_TEST_ONLY:-all}" = "$FAIL_WHEN" ]; then\n'
            '  echo failed > "$TEST_UNDECLARED_OUTPUTS_DIR/DemoTests.xcresult/mark"; exit 65\nfi\n'
            'echo passed > "$TEST_UNDECLARED_OUTPUTS_DIR/DemoTests.xcresult/mark"\n'
            '[ -z "${STALE:-}" ] || [ -z "${TESTBRIDGE_TEST_ONLY:-}" ] || exit 1\n'
            "exit 0\n")
        bundle.chmod(0o755)
        text = script.format(variable="DEMO_MUTANT", mutant=0, environment="", limit=10,
                             bundles=f"//Tests/DemoTests:DemoTestsSimulator\t./bundle\t{pinned}")
        cases = {"the pinned tests fail": {"FAIL_WHEN": pinned}, "only every test fails": {"FAIL_WHEN": "all"},
                 "a renamed pin matches no test": {"FAIL_WHEN": "all", "STALE": "1"},
                 "every test passes": {"FAIL_WHEN": "none"}}
        expected = {"the pinned tests fail": (0, [pinned], True),
                    "only every test fails": (0, [pinned, "all"], True),
                    "a renamed pin matches no test": (0, [pinned, "all"], True),
                    "every test passes": (1, [pinned, "all"], False)}
        actual = {}

        for name, variables in cases.items():
            calls.unlink(missing_ok=True)
            result = subprocess.run(["bash", "-c", text], cwd=directory, capture_output=True, text=True,
                                    env={**os.environ, "TEST_TMPDIR": str(directory),
                                         "PATH": f"{tools}:{os.environ['PATH']}", **variables})
            reported = ('mutant_test: xcresult //Tests/DemoTests:DemoTestsSimulator\n{"testNodes"' in result.stdout
                        and '"result": "Failed"' in result.stdout)
            actual[name] = (result.returncode, calls.read_text().splitlines(), reported)

        self.assertEqual(pinned, "GreetingTests/defaults(),GreetingTests/shown(colorScheme:)")
        self.assertEqual(actual, expected)

    def test_a_mutant_test_prints_the_tests_of_a_failing_bundles_result_bundle_zipped_or_not(self):
        directory = self.render(self.scratch / "mutant-test-xcresult", "--library", "--mutation")
        rule = (directory / "tools" / "mutant_test.bzl").read_text()
        script = re.search(r'_SCRIPT = """(.*?)"""', rule, re.S).group(1)
        # Stands in for xcrun: prints the result bundle it was given and its marker file.
        tools = directory / "tools-bin"
        tools.mkdir()
        (tools / "xcrun").write_text('#!/bin/bash\nfor a in "$@"; do last="$a"; done\n'
                                     'echo "{\\"bundle\\": \\"$(basename "$last")\\", \\"mark\\": \\"$(cat "$last/mark")\\"}"\n')
        (tools / "xcrun").chmod(0o755)
        # Stands in for a simulator bundle: writes no JUnit XML, leaves a result bundle among its
        # undeclared outputs (zipped when ZIPPED is set, as the runner leaves it), and fails.
        bundle = directory / "bundle"
        bundle.write_text(
            "#!/bin/bash\n"
            'mkdir -p "$TEST_UNDECLARED_OUTPUTS_DIR/DemoTests.xcresult"\n'
            'echo run > "$TEST_UNDECLARED_OUTPUTS_DIR/DemoTests.xcresult/mark"\n'
            'if [ -n "${ZIPPED:-}" ]; then\n'
            '  (cd "$TEST_UNDECLARED_OUTPUTS_DIR" && /usr/bin/ditto -c -k --keepParent DemoTests.xcresult DemoTests.xcresult.zip'
            ' && rm -rf DemoTests.xcresult)\n'
            "fi\n"
            "exit 1\n")
        bundle.chmod(0o755)
        text = script.format(variable="DEMO_MUTANT", mutant=0, environment="", limit=10,
                             bundles="//Tests/DemoTests:DemoTestsSimulator\t./bundle\t")
        cases = {"a directory": {}}
        if shutil.which("ditto"):
            cases["a zip"] = {"ZIPPED": "1"}
        expected = {name: (0, 'mutant_test: xcresult //Tests/DemoTests:DemoTestsSimulator\n'
                              '{"bundle": "DemoTests.xcresult", "mark": "run"}\nmutant_test: end\n')
                    for name in cases}
        actual = {}

        for name, variables in cases.items():
            result = subprocess.run(["bash", "-c", text], cwd=directory, capture_output=True, text=True,
                                    env={**os.environ, "TEST_TMPDIR": str(directory),
                                         "PATH": f"{tools}:{os.environ['PATH']}", **variables})
            block = re.search(r"^mutant_test: xcresult .*?^mutant_test: end\n", result.stdout, re.M | re.S)
            actual[name] = (result.returncode, block.group(0) if block else result.stdout)

        self.assertEqual(actual, expected)

    def test_mutate_reads_a_simulator_bundles_catching_tests_from_its_result_bundle(self):
        directory = self.render(self.scratch / "mutate-xcresult", "--library", "--mutation", "--simulator")
        work = self.scratch / "mutate-xcresult-work"
        logs = work / "modules" / "Greetings" / "bazel" / "bazel-testlogs" / "mutants" / "Greetings"
        label = "//Tests/GreetingsTests:GreetingsTestsSimulator"
        watch = "//Tests/GreetingsTests:GreetingsTestsWatchSimulator"
        # xcresulttool's shape, as a hosted iOS run prints it: a parameterized test fails through its
        # arguments, a plain one with a failure message, and passing cases and suites are left out.
        tests = {"testNodes": [{"nodeType": "Test Plan", "result": "Failed", "children": [
            {"nodeType": "Unit test bundle", "name": "GreetingsTests", "result": "Failed", "children": [
                {"nodeType": "Test Suite", "name": "GreetingTests", "result": "Failed", "children": [
                    {"nodeType": "Test Case", "name": "Shown in each scheme",
                     "nodeIdentifier": "GreetingTests/shown(colorScheme:)", "result": "Failed", "children": [
                         {"nodeType": "Arguments", "name": ".dark", "result": "Failed"},
                         {"nodeType": "Arguments", "name": ".light", "result": "Passed"}]},
                    {"nodeType": "Test Case", "name": "defaults()", "nodeIdentifier": "GreetingTests/defaults()",
                     "result": "Failed", "children": [{"nodeType": "Failure Message", "name": "Expectation failed"}]},
                    {"nodeType": "Test Case", "name": "passes()", "nodeIdentifier": "GreetingTests/passes()",
                     "result": "Passed"}]},
                {"nodeType": "Test Suite", "name": "OtherTests", "result": "Passed", "children": [
                    {"nodeType": "Test Case", "name": "other()", "nodeIdentifier": "OtherTests/other()",
                     "result": "Passed"}]}]}]}]}
        cases = {
            "caughtinsimulator": f"mutant_test: caught by {label} (exit 65)\nmutant_test: xml {label}\n"
                                 f"mutant_test: end\nmutant_test: xcresult {label}\n{json.dumps(tests)}\n\n"
                                 f"mutant_test: end\nmutant_test: output {label}\n",
            # A hostless watchOS bundle's run leaves the same result bundle, the agent as its host.
            "caughtonthewrist": f"mutant_test: caught by {watch} (exit 65)\nmutant_test: xml {watch}\n"
                                f"mutant_test: end\nmutant_test: xcresult {watch}\n{json.dumps(tests)}\n"
                                f"mutant_test: end\nmutant_test: output {watch}\n",
            "pastthelimit": f"mutant_test: caught by {label}, which ran past 120 s\nmutant_test: xml {label}\n"
                            f"mutant_test: end\nmutant_test: output {label}\n",
            "unreadable": f"mutant_test: caught by {label} (exit 1)\nmutant_test: xml {label}\nmutant_test: end\n"
                          f"mutant_test: xcresult {label}\n\nmutant_test: end\n",
        }
        for name, text in cases.items():
            (logs / name).mkdir(parents=True)
            (logs / name / "test.log").write_text(text)
        script = (
            "import json, runpy, sys\n"
            "sys.argv = ['scripts/mutate.py', 'Greetings']\n"
            "mutate = runpy.run_path('scripts/mutate.py', run_name='mutate')\n"
            f"print(json.dumps({{name: mutate['catchers']('Greetings', name) for name in {sorted(cases)!r}}}))\n"
        )
        expected = {"caughtinsimulator": {label: ["GreetingTests/defaults()", "GreetingTests/shown(colorScheme:)"]},
                    "caughtonthewrist": {watch: ["GreetingTests/defaults()", "GreetingTests/shown(colorScheme:)"]},
                    "pastthelimit": {}, "unreadable": {}}

        result = subprocess.run([sys.executable, "-c", script], cwd=directory, capture_output=True, text=True,
                                env={**os.environ, f"{NAME.upper()}_MUTATION_DIR": str(work)})

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), expected)

    def test_mutate_pins_the_failing_tests_of_a_junit_report_and_writes_them_into_each_mutants_target(self):
        directory = self.render(self.scratch / "mutate-pins", "--library", "--mutation", "--simulator")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text().replace("SIMULATOR_TESTS = []", 'SIMULATOR_TESTS = ["GreetingsTests"]', 1))
        work = self.scratch / "mutate-pins-work"
        log = work / "modules" / "Greetings" / "bazel" / "bazel-testlogs" / "mutants" / "Greetings" / "nocomma" / "test.log"
        log.parent.mkdir(parents=True)
        log.write_text(
            "mutant_test: caught by //Tests/GreetingsTests:GreetingsTests (exit 1)\n"
            "mutant_test: xml //Tests/GreetingsTests:GreetingsTests\n"
            '<testsuites><testsuite name="GreetingsTests.GreetingTests">'
            '<testcase name="defaults()"><failure message="a"/></testcase><testcase name="passes()"></testcase>'
            '<testsuite name="Nested"><testcase name="deep()"><error message="b"/></testcase></testsuite>'
            "</testsuite></testsuites>\n"
            "mutant_test: end\n")
        script = (
            "import json, runpy, sys\n"
            "sys.argv = ['scripts/mutate.py', 'Greetings']\n"
            "mutate = runpy.run_path('scripts/mutate.py', run_name='mutate')\n"
            "found = mutate['catchers']('Greetings', 'nocomma')\n"
            "mutants = mutate['load_spec']('Greetings')[0]\n"
            "mutate['save_pins']('Greetings', mutants, {'nocomma': found, 'gone': {'x': ['y']}})\n"
            "pins = mutate['load_pins']('Greetings')\n"
            "print(json.dumps(pins))\n"
            "pins['nocomma']['//Tests/GreetingsTests:GreetingsTestsSimulator'] = ['GreetingTests/defaults()']\n"
            "labels = mutate['bundle_labels'](['GreetingsTests'])\n"
            "mutate['write_targets']('Greetings', mutants, labels, pins, 120, ['GreetingsTests'])\n"
        )
        expected = {"nocomma": {"//Tests/GreetingsTests:GreetingsTests": ["GreetingTests/Nested/deep()",
                                                                          "GreetingTests/defaults()"]}}

        result = subprocess.run([sys.executable, "-c", script], cwd=directory, capture_output=True, text=True,
                                env={**os.environ, f"{NAME.upper()}_MUTATION_DIR": str(work)})

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), expected)
        targets = (work / "modules" / "Greetings" / "bazel" / "mutants" / "Greetings" / "BUILD.bazel").read_text()
        self.assertIn('load("//tools:mutant_test.bzl", "mutant_test")', targets)
        self.assertIn('    name = "nocomma",\n', targets)
        self.assertIn('    pins = {"//Tests/GreetingsTests:GreetingsTests": ["GreetingTests/Nested/deep()", '
                      '"GreetingTests/defaults()"], "//Tests/GreetingsTests:GreetingsTestsSimulator": '
                      '["GreetingTests/defaults()"]},\n', targets)
        self.assertIn("    pins = {},\n", targets)
        self.assertIn('    simulator_tests = ["//Tests/GreetingsTests:GreetingsTestsSimulator"],\n', targets)
        self.assertIn('    tests = ["//Tests/GreetingsTests", "//Tests/GreetingsTests:GreetingsTestsSimulator"],\n', targets)
        self.assertIn('    tags = ["manual", "resources:simulator:1"],\n', targets)
        self.assertIn(f'    variable = "{NAME.upper()}_MUTANT",\n', targets)

    def test_check_refuses_a_simulator_only_test_target_in_performance_tests(self):
        directory = self.render(self.scratch / "simulator-only-performance", "--library", "--ios")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text()
                           .replace("IOS_MODULES = []", 'IOS_MODULES = ["Screens"]', 1)
                           .replace("MODULES = [\n", 'MODULES = [\n    ("Screens", "App", "Screens.", ["Greetings"]),\n', 1)
                           .replace("TEST_TARGETS = [\n", 'TEST_TARGETS = [\n    ("ScreensTests", ["Screens"]),\n', 1)
                           .replace("PERFORMANCE_TESTS = [\n", 'PERFORMANCE_TESTS = [\n    "ScreensTests",\n', 1))
        for path in ("Sources/Screens/Screens.swift", "Tests/ScreensTests/ScreensTests.swift",
                     "Tests/ScreensTests/Performance/ScreensSpeedTests.swift"):
            (directory / path).parent.mkdir(parents=True, exist_ok=True)
            (directory / path).write_text("import Foundation\n")

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ScreensTests runs in the simulator alone, which PERFORMANCE_TESTS doesn't support", result.stderr)

    def test_mutate_refuses_a_stmt_mutant_that_replaces_a_declaration_or_a_defer_before_building(self):
        directory = self.render(self.scratch / "mutate-refusals", "--library", "--mutation")
        spec = directory / "scripts" / "mutants" / "Greetings.py"
        environment = {**os.environ, f"{NAME.upper()}_MUTATION_DIR": str(self.scratch / "mutate-refusals-work")}
        cases = [
            ('Mutant("copied", G, "var copy = self", "var copy = self.formal()", mode="stmt")',
             "copied: a stmt mutant can't replace a declaration (`let`, `var`)", "with an expr mutant"),
            ('Mutant("salutation", G, "  let salutation = switch register", "let salutation = switch register", mode="stmt")',
             "salutation: a stmt mutant can't replace a declaration (`let`, `var`)", "with an expr mutant"),
            ('Mutant("deferred", G, "defer { text.append(punctuation) }", "", mode="stmt")',
             "deferred: a stmt mutant can't replace a `defer`", "inside the defer"),
        ]
        for mutant, expected_message, expected_alternative in cases:
            spec.write_text(f'TESTS = ["GreetingsTests"]\nG = "Greeting.swift"\nMUTANTS = [{mutant}]\n')

            result = subprocess.run([sys.executable, "scripts/mutate.py", "Greetings"], cwd=directory, env=environment,
                                    capture_output=True, text=True, timeout=120)

            self.assertNotEqual(result.returncode, 0, mutant)
            self.assertIn(expected_message, result.stderr)
            self.assertIn(expected_alternative, result.stderr)
            self.assertFalse((self.scratch / "mutate-refusals-work" / "modules" / "Greetings" / "work").exists(), mutant)

    def test_mutate_reaps_a_runs_processes_when_another_processs_environment_holds_bytes_that_arent_utf8(self):
        directory = self.render(self.scratch / "mutate-reap", "--library", "--mutation")
        work = self.scratch / "mutate-reap-work"
        stray = subprocess.Popen(["sleep", "600"])
        self.addCleanup(stray.kill)
        bin_directory = self.scratch / "mutate-reap-bin"
        bin_directory.mkdir()
        ps = bin_directory / "ps"
        # A stand-in for `ps -A -E -ww`: one process whose environment holds 0xc0, then a leftover
        # test process of the run, which reap() must still find and kill.
        ps.write_text("#!/bin/sh\n"
                      "printf '  1 /sbin/launchd LANG=\\300\\n'\n"
                      f"printf '%s sleep 600 {NAME.upper()}_MUTATION_RUN=7 PWD=%s\\n' {stray.pid} \"$REAP_WORK\"\n")
        ps.chmod(0o755)
        script = (
            "import os, runpy, sys\n"
            "sys.argv = ['scripts/mutate.py', 'Greetings']\n"
            "mutate = runpy.run_path('scripts/mutate.py', run_name='mutate')\n"
            "os.environ['REAP_WORK'] = mutate['WORK']\n"
            "mutate['reap'](7)\n"
        )

        result = subprocess.run([sys.executable, "-c", script], cwd=directory, capture_output=True, text=True,
                                env={**os.environ, f"{NAME.upper()}_MUTATION_DIR": str(work),
                                     "PATH": f"{bin_directory}{os.pathsep}{os.environ['PATH']}"})

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stray.wait(timeout=10), -signal.SIGKILL)

    def test_mutate_refuses_a_spec_naming_a_live_test_before_building_and_runs_one_without(self):
        directory = self.render(self.scratch / "mutate-live", "--library", "--mutation")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text()
                           .replace("LIVE_TESTS = []", 'LIVE_TESTS = ["GreetingsLiveTests"]', 1)
                           .replace('    (f"{PROJECT}Tests", [PROJECT]),\n',
                                    '    (f"{PROJECT}Tests", [PROJECT]),\n    ("GreetingsLiveTests", ["Greetings"]),\n', 1))
        spec = directory / "scripts" / "mutants" / "Greetings.py"
        work = self.scratch / "mutate-live-work"
        environment = {**os.environ, f"{NAME.upper()}_MUTATION_DIR": str(work)}
        # A stmt mutant over a declaration is refused before building too, so the run without the live
        # test shows it got past the spec without reaching Bazel.
        mutant = 'Mutant("copied", G, "var copy = self", "var copy = self.formal()", mode="stmt")'
        expected_live = ("scripts/mutants/Greetings.py: TESTS names GreetingsLiveTests, which LIVE_TESTS in "
                         "scripts/modules.py lists")
        expected_offline = "copied: a stmt mutant can't replace a declaration"

        spec.write_text(f'TESTS = ["GreetingsTests", "GreetingsLiveTests"]\nG = "Greeting.swift"\nMUTANTS = [{mutant}]\n')
        live = subprocess.run([sys.executable, "scripts/mutate.py", "Greetings"], cwd=directory, env=environment,
                              capture_output=True, text=True, timeout=120)
        spec.write_text(f'TESTS = ["GreetingsTests"]\nG = "Greeting.swift"\nMUTANTS = [{mutant}]\n')
        offline = subprocess.run([sys.executable, "scripts/mutate.py", "Greetings"], cwd=directory, env=environment,
                                 capture_output=True, text=True, timeout=120)

        self.assertNotEqual(live.returncode, 0)
        self.assertIn(expected_live, live.stderr)
        self.assertNotIn(expected_offline, live.stderr)
        self.assertNotEqual(offline.returncode, 0)
        self.assertIn(expected_offline, offline.stderr)
        self.assertNotIn("LIVE_TESTS", offline.stderr)
        self.assertFalse((work / "modules" / "Greetings" / "work").exists())

    def test_language_features_reach_both_build_systems_merged_with_mocking_and_a_speed_reliant_target_inherits_them(self):
        directory = self.render(self.scratch / "language-features", "--library")
        modules = directory / "scripts" / "modules.py"
        performance = directory / "Tests" / "GreetingsTests" / "Performance"
        performance.mkdir()
        (performance / "GreetingSpeedTests.swift").write_text("import Testing\n")
        modules.write_text(modules.read_text()
                           .replace("EXPERIMENTAL_FEATURES = {}", 'EXPERIMENTAL_FEATURES = {"Greetings": ["Extern"]}', 1)
                           .replace("UPCOMING_FEATURES = {}", 'UPCOMING_FEATURES = {"GreetingsTests": ["ExistentialAny"]}', 1)
                           .replace("PERFORMANCE_TESTS = [\n", 'PERFORMANCE_TESTS = [\n    "GreetingsTests",\n', 1)
                           .replace('    # ("mockable", "https://github.com/Kolos65/Mockable", "minor:0.6.4"),',
                                    '    ("mockable", "https://github.com/Kolos65/Mockable", "minor:0.6.4"),', 1)
                           .replace('"Greetings", "Example", "Greeting: a greeting composed from a name and modifiers. Replace with the first real module.", []',
                                    '"Greetings", "Example", "Greeting: a greeting composed from a name and modifiers. Replace with the first real module.", ["mockable/Mockable"]', 1))
        expected_module = ', swiftSettings: [.define("MOCKING", .when(configuration: .debug)), .enableExperimentalFeature("Extern")]),'
        expected_tests = ', swiftSettings: [.enableUpcomingFeature("ExistentialAny")]),'
        expected_module_copts = '    copts = [\n        "-enable-experimental-feature",\n        "Extern",\n    ],\n'
        expected_tests_copts = '    copts = [\n        "-enable-upcoming-feature",\n        "ExistentialAny",\n    ],\n'

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = (directory / "Package.swift").read_text().splitlines()
        actual = {name: next(line for line in manifest if f'arget(name: "{name}"' in line)
                  for name in ("Greetings", "GreetingsTests", "GreetingsPerformanceTests")}
        self.assertTrue(actual["Greetings"].endswith(expected_module), actual["Greetings"])
        self.assertTrue(actual["GreetingsTests"].endswith(expected_tests), actual["GreetingsTests"])
        self.assertTrue(actual["GreetingsPerformanceTests"].endswith(expected_tests), actual["GreetingsPerformanceTests"])
        self.assertNotIn("unsafeFlags", "\n".join(manifest))
        self.assertIn(expected_module_copts, (directory / "Sources" / "Greetings" / "BUILD.bazel").read_text())
        tests_build = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        self.assertEqual(tests_build.count(expected_tests_copts), 2, tests_build)

    def test_check_refuses_a_language_feature_for_an_unknown_target_or_a_malformed_repeated_or_doubled_one(self):
        directory = self.render(self.scratch / "language-feature-checks", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()

        def generate(experimental, upcoming="{}"):
            modules.write_text(original.replace("EXPERIMENTAL_FEATURES = {}", f"EXPERIMENTAL_FEATURES = {experimental}", 1)
                               .replace("UPCOMING_FEATURES = {}", f"UPCOMING_FEATURES = {upcoming}", 1))
            return run(sys.executable, "scripts/modules.py", cwd=directory).stderr

        actual = {
            "unknown": generate('{"NoSuchModule": ["Extern"]}'),
            "empty": generate('{"Greetings": []}'),
            "malformed": generate('{"Greetings": ["-enable-experimental-feature Extern"]}'),
            "repeated": generate('{"Greetings": ["Extern", "Extern"]}'),
            "doubled": generate('{"Greetings": ["Extern"]}', '{"Greetings": ["Extern"]}'),
        }

        self.assertIn("EXPERIMENTAL_FEATURES names NoSuchModule, which is neither a module nor a test target", actual["unknown"])
        self.assertIn("EXPERIMENTAL_FEATURES gives Greetings no features", actual["empty"])
        self.assertIn("which isn't a feature's name", actual["malformed"])
        self.assertIn("EXPERIMENTAL_FEATURES lists Extern for Greetings more than once", actual["repeated"])
        self.assertIn("Greetings lists Extern as both experimental and upcoming", actual["doubled"])

    def test_a_test_target_lists_fixtures_in_resources_and_check_refuses_unknown_names_and_missing_paths(self):
        directory = self.render(self.scratch / "test-fixtures", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        fixtures = directory / "Tests" / "GreetingsTests" / "Fixtures"
        fixtures.mkdir()
        (fixtures / "sample.json").write_text('{"name":"World"}\n')

        def generate(resources):
            modules.write_text(original.replace("RESOURCES = {}", f"RESOURCES = {resources}", 1))
            return run(sys.executable, "scripts/modules.py", cwd=directory)

        listed = generate('{"GreetingsTests": [("copy", "Fixtures")]}')
        manifest = (directory / "Package.swift").read_text()
        build = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        unknown = generate('{"NoSuchTests": [("copy", "Fixtures")]}')
        missing = generate('{"GreetingsTests": [("copy", "Missing")]}')

        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertIn('.testTarget(name: "GreetingsTests"', manifest)
        self.assertIn('resources: [.copy("Fixtures")]),', manifest.split('.testTarget(name: "GreetingsTests"')[1].splitlines()[0])
        self.assertIn('srcs = glob(["**/*.swift"], exclude = ["*.docc/**"]) + [":ResourcesAccessor"],', build)
        self.assertIn('data = module_resources_data("Resources"),', build)
        self.assertIn(f'bundle_name = "{NAME}_GreetingsTests",', build)
        self.assertNotEqual(unknown.returncode, 0)
        self.assertIn("RESOURCES names NoSuchTests, which is neither a module nor a test target", unknown.stderr)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("RESOURCES lists Tests/GreetingsTests/Missing, which doesn't exist", missing.stderr)

    def test_a_generated_source_compiles_the_generators_output_and_check_refuses_a_missing_copy(self):
        directory = self.render(self.scratch / "generated-sources", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        copy = directory / "Sources" / "Greetings" / "Generated" / "Phrases.swift"

        def generate(sources):
            modules.write_text(original.replace("GENERATED_SOURCES = {}", f"GENERATED_SOURCES = {sources}", 1))
            return run(sys.executable, "scripts/modules.py", cwd=directory)

        declared = '{"Greetings": [("Phrases", "//tools:phrases", [], [])]}'
        missing = generate(declared)
        copy.parent.mkdir()
        copy.write_text("")
        listed = generate(declared)
        build = (directory / "Sources" / "Greetings" / "BUILD.bazel").read_text()
        unknown = generate('{"NoSuchModule": [("Phrases", "//tools:phrases", [], [])]}')

        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("GENERATED_SOURCES declares Sources/Greetings/Generated/Phrases.swift, SwiftPM's copy, which doesn't exist",
                      missing.stderr)
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertIn('load("//tools:generated_sources.bzl", "generated_swift_source")', build)
        self.assertIn('generated_swift_source(\n    name = "Phrases",\n    generator = "//tools:phrases",\n', build)
        self.assertIn('srcs = glob(["**/*.swift"], exclude = ["*.docc/**", "Generated/**"], allow_empty = True) + [":Phrases"],', build)
        self.assertNotEqual(unknown.returncode, 0)
        self.assertIn(f"GENERATED_SOURCES names NoSuchModule, which is neither a module, a test target nor {NAME}TestSupport", unknown.stderr)

    def test_the_test_support_target_compiles_its_generated_sources(self):
        directory = self.render(self.scratch / "generated-test-support", "--library")
        modules = directory / "scripts" / "modules.py"
        target = directory / "Tests" / f"{NAME}TestSupport"
        (target / "Generated").mkdir()
        (target / "Generated" / "Mocks.swift").write_text("")
        declared = f'{{"{NAME}TestSupport": [("Mocks", "//tools:mocks", [], [])]}}'
        modules.write_text(modules.read_text().replace("GENERATED_SOURCES = {}", f"GENERATED_SOURCES = {declared}", 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        build = (target / "BUILD.bazel").read_text()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('load("//tools:generated_sources.bzl", "generated_swift_source")', build)
        self.assertIn('generated_swift_source(\n    name = "Mocks",\n    generator = "//tools:mocks",\n', build)
        self.assertIn('srcs = glob(["**/*.swift"], exclude = ["*.docc/**", "Generated/**"], allow_empty = True) + [":Mocks"],',
                      build)

    def test_an_apple_only_generated_source_compiles_the_copies_off_apple_and_check_refuses_an_unlisted_name(self):
        directory = self.render(self.scratch / "generated-apple-only", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        target = directory / "Sources" / "Greetings"
        (target / "Generated" / "Schema").mkdir(parents=True)
        (target / "Generated" / "Schema" / "Query.swift").write_text("")
        (target / "Generated" / "Schema" / "Mutation.swift").write_text("")
        (target / "Generated" / "Phrases.swift").write_text("")
        (target / "Generated" / "Table.swift").write_text("")
        declared = ('{"Greetings": [("Phrases", "//tools:phrases", [], []), '
                    '("Schema", "//tools:schema", [], ["Query", "Mutation"]), ("Table", "//tools:table", [], [])]}')

        def generate(apple_only):
            modules.write_text(original
                               .replace("GENERATED_SOURCES = {}", f"GENERATED_SOURCES = {declared}", 1)
                               .replace("APPLE_ONLY_GENERATED_SOURCES = []", f"APPLE_ONLY_GENERATED_SOURCES = {apple_only}", 1))
            return run(sys.executable, "scripts/modules.py", cwd=directory)

        listed = generate('["Schema", "Table"]')
        build = (target / "BUILD.bazel").read_text()
        unlisted = generate('["NoSuchSource"]')

        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertIn('generated_swift_source(\n    name = "Schema",\n    generator = "//tools:schema",\n'
                      '    outs = [\n        "Query",\n        "Mutation",\n    ],\n    apple_only = True,\n', build)
        self.assertIn('generated_swift_source(\n    name = "Table",\n    generator = "//tools:table",\n    apple_only = True,\n',
                      build)
        self.assertNotIn('generator = "//tools:phrases",\n    apple_only', build)
        self.assertIn('srcs = glob(["**/*.swift"], exclude = ["*.docc/**", "Generated/**"], allow_empty = True) + [":Phrases"]'
                      ' + select({\n        "@platforms//os:macos": [\n            ":Schema",\n            ":Table",\n        ],\n',
                      build)
        self.assertIn('        "//conditions:default": [\n            "Generated/Schema/Query.swift",\n'
                      '            "Generated/Schema/Mutation.swift",\n            "Generated/Table.swift",\n        ],\n    }),\n',
                      build)
        self.assertNotEqual(unlisted.returncode, 0)
        self.assertIn("APPLE_ONLY_GENERATED_SOURCES names NoSuchSource, which GENERATED_SOURCES doesn't", unlisted.stderr)

    def test_apple_only_and_macos_modules_are_marked_in_both_builds_and_left_out_of_the_umbrella_elsewhere(self):
        directory = self.render(self.scratch / "apple-only-modules", "--library", "--simulator")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        generated = ["Package.swift", f"Sources/{NAME}/{NAME}.swift", f"Sources/{NAME}/BUILD.bazel",
                     "Sources/Greetings/BUILD.bazel", "Tests/GreetingsTests/BUILD.bazel"]
        before = {path: (directory / path).read_text() for path in generated}
        modules.write_text(original
                           .replace("\nAPPLE_ONLY_MODULES = []", '\nAPPLE_ONLY_MODULES = ["Pairing"]', 1)
                           .replace("\nMACOS_MODULES = []", '\nMACOS_MODULES = ["FileEvents"]', 1)
                           .replace("\nMODULES = [\n", '\nMODULES = [\n    ("Pairing", "Apple", "Pairs.", []),\n'
                                    '    ("Sessions", "Apple", "Uses Pairing.", ["Pairing"]),\n'
                                    '    ("FileEvents", "Apple", "Watches.", []),\n', 1)
                           .replace("\nTEST_TARGETS = [\n", '\nTEST_TARGETS = [\n    ("PairingTests", ["Pairing"]),\n', 1))
        (directory / "Tests" / "PairingTests").mkdir()
        (directory / "Tests" / "PairingTests" / "PairingTests.swift").write_text("")

        listed = run(sys.executable, "scripts/modules.py", cwd=directory)
        pairing, sessions, file_events = ((directory / "Sources" / name / "BUILD.bazel").read_text()
                                          for name in ("Pairing", "Sessions", "FileEvents"))
        manifest, umbrella, umbrella_build, greetings, _ = ((directory / path).read_text() for path in generated)
        modules.write_text(original)
        unlisted = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertIn('    target_compatible_with = select({\n        "@platforms//os:macos": [],\n        "@platforms//os:ios": [],\n',
                      pairing)
        self.assertIn('        "//conditions:default": ["@platforms//:incompatible"],\n', pairing)
        self.assertIn('":PairingIOSSymbolGraph"', pairing)
        self.assertNotIn("target_compatible_with", sessions)
        self.assertIn('    target_compatible_with = ["@platforms//os:macos"],\n', file_events)
        self.assertNotIn("SymbolGraph", file_events)
        self.assertEqual(greetings, before["Sources/Greetings/BUILD.bazel"])
        self.assertIn('#else\nlet appleOnlyTargets: Set<String> = ["Pairing", "Sessions", "FileEvents", "PairingTests"]\n#endif\n',
                      manifest)
        self.assertIn("    products: products.filter { !appleOnlyTargets.contains($0.name) },\n", manifest)
        self.assertIn("#if canImport(Darwin)\n@_exported import Sessions\n#endif\n", umbrella)
        self.assertIn("#if os(macOS)\n@_exported import FileEvents\n#endif\n", umbrella)
        self.assertIn("\n@_exported import Greetings\n", umbrella)
        self.assertIn('        "@platforms//os:macos": [\n            "//Sources/Pairing",\n            "//Sources/Sessions",\n'
                      '            "//Sources/FileEvents",\n        ],\n        "@platforms//os:ios": [\n'
                      '            "//Sources/Pairing",\n            "//Sources/Sessions",\n        ],\n', umbrella_build)
        self.assertIn('        "//conditions:default": [],\n', umbrella_build)
        self.assertIn(f'":{NAME}IOSSymbolGraph"', umbrella_build)
        self.assertEqual(unlisted.returncode, 0, unlisted.stderr)
        self.assertEqual({path: (directory / path).read_text() for path in generated}, before)

    def test_a_project_with_no_apple_only_module_generates_nothing_for_them(self):
        directory = self.render(self.scratch / "no-apple-only-modules", "--library")

        actual = {path: path.read_text() for path in (directory / "Sources").rglob("BUILD.bazel")}

        self.assertTrue(actual)
        for path, text in actual.items():
            self.assertNotIn("target_compatible_with", text, path)
            self.assertNotIn("select({", text, path)
        self.assertNotIn("#if", (directory / "Sources" / NAME / f"{NAME}.swift").read_text())
        self.assertNotIn("appleOnlyTargets", (directory / "Package.swift").read_text())

    def test_check_refuses_an_apple_only_module_it_cant_build_and_names_it(self):
        directory = self.render(self.scratch / "apple-only-refusals", "--library", "--simulator", "--watchos", "--wasm")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        tables = {
            "unknown": ({"APPLE_ONLY_MODULES": '["Nope"]'}, "APPLE_ONLY_MODULES names unknown module Nope"),
            "unknown on the Mac": ({"MACOS_MODULES": '["Nope"]'}, "MACOS_MODULES names unknown module Nope"),
            "twice": ({"MACOS_MODULES": '["Greetings", "Greetings"]'}, "MACOS_MODULES lists Greetings more than once"),
            "both": ({"MACOS_MODULES": '["Greetings"]', "APPLE_ONLY_MODULES": '["Greetings"]', "WATCH_SIMULATOR_TESTS": "[]"},
                     "Greetings is in both MACOS_MODULES and APPLE_ONLY_MODULES"),
            "an iOS module": ({"APPLE_ONLY_MODULES": '["Greetings"]', "IOS_MODULES": '["Greetings"]', "WATCH_SIMULATOR_TESTS": "[]"},
                              "Greetings is in both APPLE_ONLY_MODULES and IOS_MODULES"),
            "under an iOS module": ({"MACOS_MODULES": '["Greetings"]', "IOS_MODULES": '["Screen"]', "WATCH_SIMULATOR_TESTS": "[]"},
                                    "the iOS module Screen depends on Greetings, which only the Mac builds"),
            "iOS simulator": ({"MACOS_MODULES": '["Greetings"]', "SIMULATOR_TESTS": '["GreetingsTests"]', "WATCH_SIMULATOR_TESTS": "[]"},
                              "SIMULATOR_TESTS lists GreetingsTests, which depends on Greetings"),
            "watch simulator": ({"MACOS_MODULES": '["Greetings"]'}, "WATCH_SIMULATOR_TESTS lists GreetingsTests, which depends on Greetings"),
            "WASI": ({"APPLE_ONLY_MODULES": '["Greetings"]'}, "Greetings builds on Apple platforms alone: list it in NON_WASI_TARGETS too"),
        }
        actual = {}

        for case, (values, _) in tables.items():
            text = original
            if "under" in case:
                text = text.replace("\nMODULES = [\n", '\nMODULES = [\n    ("Screen", "App", "A screen.", ["Greetings"]),\n', 1)
            for table, value in values.items():
                text, count = re.subn(rf"^{table} = \[.*\]$", f"{table} = {value}", text, count=1, flags=re.M)
                self.assertEqual(count, 1, table)
            modules.write_text(text)
            actual[case] = run(sys.executable, "scripts/modules.py", cwd=directory)

        for case, (_, message) in tables.items():
            self.assertNotEqual(actual[case].returncode, 0, case)
            self.assertIn(message, actual[case].stderr, case)

    def test_a_target_whose_only_sources_are_generated_copies_globs_with_allow_empty(self):
        directory = self.render(self.scratch / "generated-only", "--library")
        modules = directory / "scripts" / "modules.py"
        target = directory / "Tests" / f"{NAME}Tests"
        for source in target.glob("*.swift"):
            source.unlink()
        (target / "Generated").mkdir()
        (target / "Generated" / "Examples.swift").write_text("")
        declared = f'{{"{NAME}Tests": [("Examples", "//tools:examples", [], [])]}}'
        modules.write_text(modules.read_text().replace("GENERATED_SOURCES = {}", f"GENERATED_SOURCES = {declared}", 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('srcs = glob(["**/*.swift"], exclude = ["*.docc/**", "Generated/**"], allow_empty = True) + [":Examples"],',
                      (target / "BUILD.bazel").read_text())

    def test_wasi_test_refuses_an_unknown_target_before_building_and_fails_a_target_without_its_runner(self):
        directory = self.render(self.scratch / "wasi-targets", "--library", "--wasm")
        products = directory / "products"
        products.mkdir()
        (products / "GreetingsTests-test-runner.wasm").write_text("")
        probe = ("import sys; sys.path.insert(0, 'scripts'); import wasi_test; "
                 "found = wasi_test.test_binaries('products', ['GreetingsTests', 'ProjectNameTests']); "
                 "print([p.split('/')[-1] for p in found.binaries], found.missing)")

        unknown = run(sys.executable, "scripts/wasi_test.py", "--targets", "GreetingsTests,NoSuchTests", cwd=directory)
        partial = run(sys.executable, "-c", probe.replace("ProjectName", NAME), cwd=directory)

        self.assertEqual(unknown.returncode, 2, unknown.stdout + unknown.stderr)
        self.assertIn("Unknown test targets: NoSuchTests", unknown.stdout)
        self.assertFalse((directory / ".build" / "wasm" / "logs").exists())
        self.assertEqual(partial.returncode, 0, partial.stderr)
        self.assertEqual(partial.stdout.strip(), f"['GreetingsTests-test-runner.wasm'] ['{NAME}Tests']")

    def test_wasi_test_links_its_stack_through_a_toolset_so_no_linker_flag_reaches_a_host_plugin(self):
        directory = self.render(self.scratch / "wasi-toolset", "--library", "--wasm")
        expected = {"schemaVersion": "1.0", "linker": {"extraCLIOptions": ["-z", f"stack-size={64 * 1024 * 1024}"]}}
        probe = "import sys; sys.path.insert(0, 'scripts'); import wasi_test; print(wasi_test.stack_toolset())"

        result = run(sys.executable, "-c", probe, cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        toolset = pathlib.Path(result.stdout.strip())
        self.assertEqual(toolset.resolve(), (directory / ".build" / "wasm" / "stack-toolset.json").resolve())
        self.assertEqual(json.loads(toolset.read_text()), expected)
        self.assertNotIn('"-Xlinker"', (directory / "scripts" / "wasi_test.py").read_text())

    def test_wasm_with_ci_renders_a_wasi_job_ci_calls_that_installs_the_pinned_sdk_and_wasmtime_without_swiftly(self):
        directory = self.render(self.scratch / "wasi-ci", "--library", "--wasm", "--explore", "--trunk")
        modules = (directory / "scripts" / "modules.py").read_text()
        swift = re.search(r'^SWIFT_TOOLCHAIN = "([^"]*)"$', modules, re.MULTILINE).group(1)
        docc = (directory / ".github" / "workflows" / "docc.yml").read_text()
        expected_sdk = re.search(r"^  WASM_SDK_URL: .*\n  WASM_SDK_SHA256: .*\n", docc, re.MULTILINE).group(0)

        workflow = (directory / ".github" / "workflows" / "WASI.yml").read_text()
        ci = (directory / ".github" / "workflows" / "CI.yml").read_text()

        self.assertIn(expected_sdk, workflow)
        self.assertIn(f"    container: swift:{swift}\n", workflow)
        self.assertIn("  workflow_dispatch:\n  workflow_call:\n", workflow)
        self.assertIn("  WASMTIME_VERSION: v49.0.3\n", workflow)
        self.assertIn('echo "$WASMTIME_SHA256  /tmp/wasmtime.tar.xz" | sha256sum -c -\n', workflow)
        self.assertIn('echo "$WASM_SDK_SHA256  /opt/wasi-tools/wasm-sdk.artifactbundle.tar.gz" | sha256sum -c -\n', workflow)
        self.assertIn("        run: python3 -u scripts/wasi_test.py --no-swiftly\n", workflow)
        self.assertIn("        run: python3 -u scripts/wasi_test.py --no-swiftly --executables -c release\n", workflow)
        self.assertNotIn("swiftly run", workflow)
        self.assertIn("  wasi:\n    name: WASI\n    uses: ./.github/workflows/WASI.yml\n", ci)
        self.assertIn("    - SwiftPM tests\n    - WASI / SwiftPM tests on WASI\n", (directory / ".trunk" / "trunk.yaml").read_text())
        self.assertIn(".github/workflows/WASI.yml", (directory / "docs" / "agents" / "wasm.md").read_text())

    def test_wasm_how_to_explains_the_cancelled_time_limited_body_and_its_overload_only_with_wasm(self):
        with_wasm = self.render(self.scratch / "time-limit-wasm", "--library", "--wasm")
        without_wasm = self.render(self.scratch / "time-limit-plain", "--library")
        expected_cause = "runs on in a\n  cancelled task"
        expected_subject = "a cancelled read of an\n  Afluent subject returns `nil` even with a value waiting"
        expected_overload = "static func timeLimit(_ timeLimit: TimeLimitOnWASI) -> Self {\n              .enabled(if: true)"

        actual = (with_wasm / "docs" / "agents" / "wasm.md").read_text()

        self.assertIn(expected_cause, actual)
        self.assertIn(expected_subject, actual)
        self.assertIn("  #if os(WASI)\n", actual)
        self.assertIn(expected_overload, actual)
        self.assertFalse((without_wasm / "docs" / "agents" / "wasm.md").exists())
        for path, text in tree(without_wasm).items():
            self.assertNotIn(b"TimeLimitOnWASI", text, path)

    def test_no_wasi_job_renders_without_wasm_or_without_ci(self):
        without_wasm = self.render(self.scratch / "wasi-none", "--library", "--trunk")
        without_ci = self.render(self.scratch / "wasi-no-ci", "--library", "--wasm", "--no-ci")

        rendered = tree(without_wasm)

        self.assertFalse((without_wasm / ".github" / "workflows" / "WASI.yml").exists())
        for path, text in rendered.items():
            self.assertNotIn(b"WASI.yml", text, path)
            self.assertNotIn(b"WASI_EXECUTABLES", text, path)
        self.assertFalse((without_ci / ".github").exists())
        self.assertNotIn("WASI.yml", (without_ci / "docs" / "agents" / "wasm.md").read_text())
        self.assertNotIn("WASI.yml", (without_ci / "AGENTS.md").read_text())
        self.assertIn("WASI_EXECUTABLES = {}\n", (without_ci / "scripts" / "modules.py").read_text())

    def test_wasi_executables_refuses_an_unknown_executable_and_a_row_without_stdout_and_exit(self):
        cases = [
            ('WASI_EXECUTABLES = {"Nope": {"stdout": "", "exit": 0}}\n', "WASI_EXECUTABLES names unknown executable Nope"),
            ('WASI_EXECUTABLES = {"Hello": {"stdout": ""}}\n', "WASI_EXECUTABLES gives Hello ['stdout'], not exactly exit and stdout"),
            ('WASI_EXECUTABLES = {"Hello": {"stdout": "", "exit": "0"}}\n', "WASI_EXECUTABLES gives Hello a stdout that isn't a string or an exit that isn't an integer"),
        ]
        directory = self.render(self.scratch / "wasi-executable-refusals", "--library", "--wasm")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text().replace("EXECUTABLES = [\n", 'EXECUTABLES = [\n    ("Hello", "Says hello.", ["Greetings"]),\n', 1)
        found = {}

        for row, _ in cases:
            modules.write_text(original.replace("WASI_EXECUTABLES = {}\n", row))
            found[row] = run(sys.executable, "scripts/modules.py", cwd=directory)

        for row, message in cases:
            self.assertNotEqual(found[row].returncode, 0, row)
            self.assertIn(message, found[row].stderr, row)

    def wasi_executables(self, directory, *arguments):
        """The rendered scripts/wasi_test.py run with `--no-swiftly` and `arguments` against stand-in
        swift and wasmtime, with WASI_EXECUTABLES expecting "hello\\n" and exit 0 from each of Good,
        Wrong (prints "bye\\n"), Status (exits 3) and Hang (sleeps past the time limit, set to 2 s).
        The stand-in swift writes a passing runner per test target and `<product>.wasm`, logging its
        arguments and whether the test-group variable was set. Returns the result and the log."""
        rendered = self.render(directory / "project", "--library", "--wasm")
        names = ["Good", "Wrong", "Status", "Hang"]
        modules = rendered / "scripts" / "modules.py"
        rows = "".join(f'    ("{name}", "Stand-in.", ["Greetings"]),\n' for name in names)
        table = ", ".join(f'"{name}": {{"stdout": "hello\\n", "exit": 0}}' for name in names)
        modules.write_text(modules.read_text().replace("EXECUTABLES = [\n", "EXECUTABLES = [\n" + rows, 1)
                           .replace("WASI_EXECUTABLES = {}\n", f"WASI_EXECUTABLES = {{{table}}}\n"))
        bin_directory, log = directory / "bin", directory / "log"
        bin_directory.mkdir(parents=True)
        products = rendered / ".build" / "wasm" / "debug"
        release = rendered / ".build" / "wasm" / "release"
        variable = f"{NAME.upper()}_WASI_TESTS"
        (bin_directory / "swift").write_text(
            f"#!/bin/bash\necho \"swift $* tests=${{{variable}-unset}}\" >> '{log}'\nmkdir -p '{products}' '{release}'\n"
            f"for target in ${{{variable}//,/ }}; do touch \"{products}/$target-test-runner.wasm\" "
            f"\"{release}/$target-test-runner.wasm\"; done\n"
            f"while [ $# -gt 0 ]; do if [ \"$1\" = --product ]; then touch \"{products}/$2.wasm\"; fi; shift; done\n")
        (bin_directory / "wasmtime").write_text(
            "#!/bin/bash\n"
            "for argument in \"$@\"; do case \"$argument\" in\n"
            "  *-test-runner.wasm) echo 'Test run with 1 test passed after 0.001 seconds.'; exit 0 ;;\n"
            "  */Good.wasm) echo hello; exit 0 ;;\n"
            "  */Wrong.wasm) echo bye; exit 0 ;;\n"
            "  */Status.wasm) echo hello; exit 3 ;;\n"
            "  */Hang.wasm) exec sleep 30 ;;\n"
            "esac; done\nexit 9\n")
        for tool in ["swift", "wasmtime", "swiftly"]:
            if tool == "swiftly":
                (bin_directory / tool).write_text(f"#!/bin/bash\necho \"swiftly $*\" >> '{log}'\nexit 1\n")
            (bin_directory / tool).chmod(0o755)
        script = ("import runpy, sys; sys.path.insert(0, 'scripts'); import wasi_test; wasi_test.EXECUTABLE_TIMEOUT = 2; "
                  "sys.argv = ['wasi_test.py', '--no-swiftly'] + sys.argv[1:]; sys.exit(wasi_test.main())")
        result = subprocess.run([sys.executable, "-c", script, *arguments], cwd=rendered, capture_output=True, text=True,
                                env={**os.environ, "PATH": f"{bin_directory}:{os.environ['PATH']}"})
        return result, log.read_text() if log.exists() else ""

    def test_wasi_test_runs_each_wasi_executable_and_fails_on_a_wrong_stdout_exit_status_or_hang(self):
        result, log = self.wasi_executables(self.scratch / "wasi-executables")

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Good: 'hello\\n', exit 0\n", result.stdout)
        self.assertIn("Wrong FAILED: Wrong expected 'hello\\n' and exit 0, got 'bye\\n' and exit 0\n", result.stdout)
        self.assertIn("Status FAILED: Status expected 'hello\\n' and exit 0, got 'hello\\n' and exit 3\n", result.stdout)
        self.assertIn("Hang FAILED: Hang was still running after 2 s\n", result.stdout)
        self.assertIn("FAILED: Hang, Status, Wrong\n", result.stdout)
        self.assertNotIn("Good,", result.stdout.splitlines()[-1])
        self.assertNotIn("swiftly", log)
        for name in ["Good", "Hang", "Status", "Wrong"]:
            self.assertIn(f"--product {name} --swift-sdk swift-6.4.3-RELEASE_wasm", log)
            self.assertRegex(log, rf"swift build -c debug --product {name} .* tests=unset\n")
        self.assertRegex(log, rf"swift build -c debug --build-tests .* tests=GreetingsTests,{NAME}Tests\n")

    def test_wasi_test_runs_no_executable_for_a_targets_run(self):
        result, log = self.wasi_executables(self.scratch / "wasi-executables-targets", "--targets", "GreetingsTests")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("All passed.\n", result.stdout)
        self.assertNotIn("--product", log)

    def test_wasi_test_release_builds_tests_testable_and_with_mocks_and_debug_adds_neither(self):
        release, release_log = self.wasi_executables(self.scratch / "wasi-release-mocks", "--targets", "GreetingsTests",
                                                      "-c", "release")
        debug, debug_log = self.wasi_executables(self.scratch / "wasi-debug-mocks", "--targets", "GreetingsTests")

        self.assertEqual(release.returncode, 0, release.stdout + release.stderr)
        self.assertRegex(release_log, r"swift build -c release --build-tests -Xswiftc -enable-testing -Xswiftc -DMOCKING"
                                      r" .* tests=GreetingsTests\n")
        self.assertEqual(debug.returncode, 0, debug.stdout + debug.stderr)
        self.assertRegex(debug_log, r"swift build -c debug --build-tests .* tests=GreetingsTests\n")
        self.assertNotIn("-DMOCKING", debug_log)
        self.assertNotIn("-enable-testing", debug_log)

    def test_wasi_test_executables_runs_every_row_and_builds_no_test_group(self):
        result, log = self.wasi_executables(self.scratch / "wasi-executables-only", "--executables", "-c", "release")

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Good: 'hello\\n', exit 0\n", result.stdout)
        self.assertIn("FAILED: Hang, Status, Wrong\n", result.stdout)
        self.assertNotIn("--build-tests", log)
        self.assertNotIn("test-runner", result.stdout)
        for name in ["Good", "Hang", "Status", "Wrong"]:
            self.assertRegex(log, rf"swift build -c release --product {name} .* tests=unset\n")

    def test_wasi_test_executables_with_names_runs_only_those_rows(self):
        result, log = self.wasi_executables(self.scratch / "wasi-executables-named", "--executables", "Good")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Good: 'hello\\n', exit 0\n", result.stdout)
        self.assertEqual(log.count("swift build"), 1, log)
        self.assertIn("--product Good ", log)

    def test_wasi_test_executables_refuses_an_unknown_name_before_building(self):
        result, log = self.wasi_executables(self.scratch / "wasi-executables-unknown", "--executables", "Good,Nope")

        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("Unknown executables: Nope (WASI_EXECUTABLES in scripts/modules.py: Good, Hang, Status, Wrong)\n",
                      result.stdout)
        self.assertEqual(log, "")

    def test_wasi_test_refuses_executables_with_targets(self):
        result, log = self.wasi_executables(self.scratch / "wasi-executables-targets-both", "--executables", "Good",
                                            "--targets", "GreetingsTests")

        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("not allowed with argument", result.stderr)
        self.assertEqual(log, "")

    def test_bench_simulated_rewrites_an_entry_measured_over_other_iterations_and_keeps_one_within_the_threshold(self):
        directory = self.render(self.scratch / "bench-iterations", "--library", "--benchmarks")
        spec = importlib.util.spec_from_file_location("bench_simulated_under_test", directory / "scripts" / "bench_simulated.py")
        bench_simulated = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bench_simulated)

        def entry(instructions, iterations, cache_misses):
            # HdrHistogram with 2048 sub-buckets: a value below 1024 sits at its own index.
            def histogram(value):
                return {"subBucketHalfCountMagnitude": 10, "unitMagnitude": 0, "maxValue": value,
                        "counts": [0] * value + [iterations]}
            return [{"metric": {"instructions": {}}, "scalingFactor": 1, "statistics": {"histogram": histogram(instructions)}},
                    {"metric": {"cacheMisses": {}}, "scalingFactor": 1, "statistics": {"histogram": histogram(cache_misses)}}]

        def baseline(**entries):
            results = []
            for name, value in entries.items():
                results += [{"target": "GreetingsBenchmarks", "name": name}, value]
            return {"machine": {}, "results": results}

        recorded = baseline(cold=entry(1000, 1, 900), steady=entry(1000, 3, 900))
        measured = baseline(cold=entry(1000, 3, 300), steady=entry(1010, 3, 300))

        actual = bench_simulated.keep_unmoved(recorded, measured)["results"]

        self.assertEqual(actual[0]["name"], "cold")
        self.assertEqual(actual[1], measured["results"][1])
        self.assertEqual(actual[2]["name"], "steady")
        self.assertEqual(actual[3], recorded["results"][3])

    def test_bench_simulated_with_a_filter_keeps_every_entry_it_did_not_measure_and_fresh_writes_only_what_it_did(self):
        directory = self.render(self.scratch / "bench-filter", "--library", "--benchmarks")
        spec = importlib.util.spec_from_file_location("bench_simulated_filter_under_test", directory / "scripts" / "bench_simulated.py")
        bench_simulated = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bench_simulated)
        path = directory / "Benchmarks" / ".benchmarkBaselines" / "GreetingsBenchmarks" / "simulated" / "results.json"

        def entry(instructions, cache_misses):
            # HdrHistogram with 2048 sub-buckets: a value below 1024 sits at its own index.
            def histogram(value):
                return {"subBucketHalfCountMagnitude": 10, "unitMagnitude": 0, "maxValue": value,
                        "counts": [0] * value + [3]}
            return [{"metric": {"instructions": {}}, "scalingFactor": 1, "statistics": {"histogram": histogram(instructions)}},
                    {"metric": {"cacheMisses": {}}, "scalingFactor": 1, "statistics": {"histogram": histogram(cache_misses)}}]

        def baseline(**entries):
            results = []
            for name, value in entries.items():
                results += [{"target": "GreetingsBenchmarks", "name": name}, value]
            return {"baselineName": "simulated", "machine": {}, "results": results}

        # A stand-in BenchmarkHarness checkout: `just harness` builds nothing, and the binary writes,
        # in its own compact encoding, the benchmarks of the measurement the test names.
        checkout = self.scratch / "bench-filter-harness"
        release = checkout / "Harness" / ".build" / "release"
        release.mkdir(parents=True)
        (checkout / "justfile").write_text("harness:\n    true\n")
        measurement = self.scratch / "bench-filter-measurement.json"
        harness = release / "benchmark-harness"
        harness.write_text(f"#!/bin/sh\nmkdir -p '{path.parent}'\ncp '{measurement}' '{path}'\n")
        harness.chmod(0o755)
        environment = dict(os.environ, BENCHMARK_HARNESS=str(checkout))

        def record(*options):
            return subprocess.run([sys.executable, "scripts/bench_simulated.py", "simulated", "--target", "GreetingsBenchmarks", *options],
                                  cwd=directory, capture_output=True, text=True, env=environment)

        recorded = baseline(alpha=entry(500, 400), beta=entry(600, 400), gamma=entry(700, 400))
        recorded_text = bench_simulated.encode(recorded) + "\n"
        # beta moved past the threshold; gamma's cache misses varied but its instructions didn't.
        measured = baseline(beta=entry(900, 100), gamma=entry(705, 100))
        measurement.write_text(json.dumps(measured, separators=(",", ":")))
        expected = bench_simulated.encode(baseline(alpha=recorded["results"][1], beta=measured["results"][1],
                                                   gamma=recorded["results"][5])) + "\n"
        alpha_lines = bench_simulated.encode(recorded["results"][1], "    ")

        for options in (("--filter", "beta|gamma"), ("--skip=alpha",)):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(recorded_text)

            result = record(*options)

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            actual = path.read_text()
            self.assertEqual(actual, expected, options)
            self.assertIn(alpha_lines, recorded_text)
            self.assertIn(alpha_lines, actual)

        path.write_text(recorded_text)

        result = record("--iterations", "3")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        expected_without_alpha = bench_simulated.encode(baseline(beta=measured["results"][1], gamma=recorded["results"][5])) + "\n"
        self.assertEqual(path.read_text(), expected_without_alpha)

        path.write_text(recorded_text)

        result = record("--fresh", "--filter", "beta|gamma")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(path.read_text(), bench_simulated.encode(measured) + "\n")

    def test_bench_simulated_with_remeasure_runs_the_harness_every_time_and_does_not_pass_the_option_on(self):
        directory = self.render(self.scratch / "bench-remeasure", "--library", "--benchmarks")
        path = directory / "Benchmarks" / ".benchmarkBaselines" / "GreetingsBenchmarks" / "simulated" / "results.json"
        # A stand-in BenchmarkHarness checkout: `just harness` builds nothing, and the binary records
        # each call's arguments, one JSON list per line, then writes the same measurement.
        checkout = self.scratch / "bench-remeasure-harness"
        release = checkout / "Harness" / ".build" / "release"
        release.mkdir(parents=True)
        (checkout / "justfile").write_text("harness:\n    true\n")
        calls = self.scratch / "bench-remeasure-calls.jsonl"
        calls.write_text("")
        measurement = {"baselineName": "simulated", "machine": {}, "results": []}
        harness = release / "benchmark-harness"
        harness.write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                           f"with open({str(calls)!r}, 'a') as f:\n    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                           f"os.makedirs({str(path.parent)!r}, exist_ok=True)\n"
                           f"with open({str(path)!r}, 'w') as f:\n    json.dump({measurement!r}, f)\n")
        harness.chmod(0o755)
        environment = dict(os.environ, BENCHMARK_HARNESS=str(checkout))
        expected_call = ["baseline", "update", "simulated", "--package-path", str((directory / "Benchmarks").resolve()),
                         "--target", "GreetingsBenchmarks"]
        expected = [expected_call, expected_call]

        for _ in range(2):
            result = subprocess.run(["just", "bench-simulated", "--target", "GreetingsBenchmarks", "--remeasure"],
                                    cwd=directory, capture_output=True, text=True, env=environment)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        actual = [json.loads(line) for line in calls.read_text().splitlines()]
        self.assertEqual(actual, expected)

    def test_the_benchmark_recipes_pass_an_argument_with_a_space_on_as_one_argument(self):
        directory = self.render(self.scratch / "bench-arguments", "--library", "--benchmarks")
        # Stand-ins for the script and swift record each call's arguments, one JSON list per line.
        calls = self.scratch / "bench-arguments-calls.jsonl"
        recorder = f"import json, sys\nwith open({str(calls)!r}, 'a') as f:\n    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        (directory / "scripts" / "bench_simulated.py").write_text(recorder)
        swift = self.scratch / "bench-arguments-swift"
        swift.write_text(f"#!{sys.executable}\n{recorder}")
        swift.chmod(0o755)

        def recipe(*arguments):
            calls.write_text("")
            result = run("just", "--set", "SWIFT", str(swift), *arguments, cwd=directory)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return [json.loads(line) for line in calls.read_text().splitlines()]

        prefix = ["package", "--allow-writing-to-package-directory", "benchmark"]
        compare = prefix + ["baseline", "compare", "simulated", "simulated-current"]

        self.assertEqual(recipe("bench-simulated", "--target", "X", "--filter", "a b"),
                         [["simulated", "--target", "X", "--filter", "a b"]])
        self.assertEqual(recipe("bench-simulated-compare", "--target", "X", "--skip=a b"),
                         [["simulated-current", "--fresh", "--target", "X", "--skip=a b"],
                          compare + ["--target", "X", "--skip=a b"]])
        self.assertEqual(recipe("bench", "--filter", "a b"), [prefix + ["--filter", "a b"]])
        self.assertEqual(recipe("bench-simulated", "--target", "X", "--iterations", "3"),
                         [["simulated", "--target", "X", "--iterations", "3"]])
        self.assertEqual(recipe("bench-simulated-compare"), [["simulated-current", "--fresh"], compare])
        self.assertEqual(recipe("bench-simulated"), [["simulated"]])

    def test_lint_names_the_manual_apps_and_ui_tests_on_a_mac_alone_and_fails_when_their_query_does(self):
        manual_targets = ["//Apps/Demo:Demo", "//tools/test_host:test_host"]
        for label, flags in [("app", ["--app"]), ("views", ["--library", "--views"])]:
            directory = self.render(self.scratch / f"lint-{label}", *flags)
            # Stand-ins: uname names the host, and bazel answers a query and records every call.
            tools = self.scratch / f"lint-{label}-tools"
            tools.mkdir()
            calls = tools / "calls.jsonl"
            for name, body in [
                ("uname", "import os\nprint(os.environ['STAND_IN_HOST'])\n"),
                ("bazel", "import json, os, sys\n"
                          f"with open({str(calls)!r}, 'a') as f:\n    f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
                          "if sys.argv[1] == 'query':\n"
                          f"    print({chr(10).join(manual_targets)!r})\n"
                          "    sys.exit(int(os.environ['STAND_IN_QUERY_STATUS']))\n"),
            ]:
                (tools / name).write_text(f"#!{sys.executable}\n{body}")
                (tools / name).chmod(0o755)

            def lint(host, query_status):
                calls.write_text("")
                environment = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}",
                               "STAND_IN_HOST": host, "STAND_IN_QUERY_STATUS": str(query_status)}
                result = subprocess.run(["just", "lint"], cwd=directory, env=environment, capture_output=True, text=True)
                return result.returncode, [json.loads(line) for line in calls.read_text().splitlines()]

            expected_query = ["query", r'attr(tags, "\bmanual\b", kind("(_application|_ui_test) rule", //...))']
            self.assertEqual(lint("Darwin", 0),
                             (0, [expected_query, ["build", "//...", *manual_targets, "--config=lint"]]), label)
            self.assertEqual(lint("Linux", 0), (0, [["build", "//...", "--config=lint"]]), label)
            status, actual = lint("Darwin", 7)
            self.assertNotEqual(status, 0, label)
            self.assertEqual(actual, [expected_query], label)

    def test_a_speed_reliant_target_lists_its_own_fixtures_and_check_refuses_one_without_performance_tests(self):
        directory = self.render(self.scratch / "performance-fixtures", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        fixtures = directory / "Tests" / "GreetingsTests" / "Performance" / "Fixtures"
        fixtures.mkdir(parents=True)
        (fixtures / "input.txt").write_text("speed\n")
        (fixtures.parent / "SpeedTests.swift").write_text("import Testing\n")
        listed_tables = original.replace("PERFORMANCE_TESTS = [\n]", 'PERFORMANCE_TESTS = [\n    "GreetingsTests",\n]', 1)

        def generate(tables, resources):
            modules.write_text(tables.replace("RESOURCES = {}", f"RESOURCES = {resources}", 1))
            return run(sys.executable, "scripts/modules.py", cwd=directory)

        listed = generate(listed_tables, '{"GreetingsPerformanceTests": [("copy", "Fixtures")]}')
        manifest = (directory / "Package.swift").read_text()
        build = (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text()
        missing = generate(listed_tables, '{"GreetingsPerformanceTests": [("copy", "Missing")]}')
        unlisted = generate(original, '{"GreetingsPerformanceTests": [("copy", "Fixtures")]}')

        self.assertEqual(listed.returncode, 0, listed.stderr)
        performance_line = manifest.split('.testTarget(name: "GreetingsPerformanceTests"')[1].splitlines()[0]
        self.assertIn('path: "Tests/GreetingsTests/Performance", resources: [.copy("Fixtures")]),', performance_line)
        self.assertIn('srcs = glob(["Performance/**/*.swift"]) + [":PerformanceResourcesAccessor"],', build)
        self.assertIn('data = module_resources_data("PerformanceResources"),', build)
        self.assertIn('    directory = "Performance",\n', build)
        self.assertIn(f'bundle_name = "{NAME}_GreetingsPerformanceTests",', build)
        self.assertNotIn(":ResourcesAccessor", build)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("RESOURCES lists Tests/GreetingsTests/Performance/Missing, which doesn't exist", missing.stderr)
        self.assertNotEqual(unlisted.returncode, 0)
        self.assertIn("no test target in PERFORMANCE_TESTS has a speed-reliant target of that name", unlisted.stderr)

    def test_a_range_version_reaches_both_manifests_and_a_malformed_one_is_refused(self):
        directory = self.render(self.scratch / "range", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        row = '    ("swift-syntax", "https://github.com/swiftlang/swift-syntax", "{}"),\n'
        uses = original.replace("PACKAGES = [\n", "PACKAGES = [\n" + row.format("range:603.0.0..<605.0.0"), 1) \
            .replace('("GreetingsTests", ["Greetings", ', '("GreetingsTests", ["Greetings", "swift-syntax/SwiftSyntax", ', 1)
        modules.write_text(uses)
        expected = '.package(url: "https://github.com/swiftlang/swift-syntax", "603.0.0"..<"605.0.0"),'

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(expected, (directory / "Package.swift").read_text())
        self.assertIn(expected, (directory / "swift" / "Package.swift").read_text())
        for version in ("range:603.0.0", "range:605.0.0..<603.0.0", "range:603..<605.0.0"):
            modules.write_text(uses.replace("range:603.0.0..<605.0.0", version))

            result = run(sys.executable, "scripts/modules.py", cwd=directory)

            self.assertNotEqual(result.returncode, 0, version)
            self.assertIn(f"PACKAGES gives swift-syntax {version!r}", result.stderr)

    def test_a_bare_0x_package_version_is_refused_and_names_the_minor_spelling(self):
        directory = self.render(self.scratch / "bare-0x", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        row = '    ("linkersets", "https://github.com/example/LinkerSets", "{}"),\n'
        uses = original.replace("PACKAGES = [\n", "PACKAGES = [\n" + row.format("0.0.36"), 1) \
            .replace('("GreetingsTests", ["Greetings", ', '("GreetingsTests", ["Greetings", "linkersets/LinkerSets", ', 1)
        modules.write_text(uses)
        expected = ("PACKAGES gives linkersets '0.0.36', a 0.x release whose minor releases may break its API: "
                    "write \"minor:0.0.36\" for its patch releases, or exact:/range: to say otherwise")

        actual = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertNotEqual(actual.returncode, 0)
        self.assertIn(expected, actual.stderr)

    def test_minor_exact_and_range_spellings_of_a_0x_version_and_a_bare_1x_version_pass(self):
        directory = self.render(self.scratch / "bare-0x-accepted", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        row = '    ("linkersets", "https://github.com/example/LinkerSets", "{}"),\n'
        uses = original.replace('("GreetingsTests", ["Greetings", ', '("GreetingsTests", ["Greetings", "linkersets/LinkerSets", ', 1)
        expected = {
            "minor:0.0.36": '.package(url: "https://github.com/example/LinkerSets", .upToNextMinor(from: "0.0.36")),',
            "exact:0.0.36": '.package(url: "https://github.com/example/LinkerSets", exact: "0.0.36"),',
            "range:0.0.36..<0.2.0": '.package(url: "https://github.com/example/LinkerSets", "0.0.36"..<"0.2.0"),',
            "1.2.3": '.package(url: "https://github.com/example/LinkerSets", from: "1.2.3"),',
        }
        actual = {}

        for version in expected:
            modules.write_text(uses.replace("PACKAGES = [\n", "PACKAGES = [\n" + row.format(version), 1))
            result = run(sys.executable, "scripts/modules.py", cwd=directory)
            actual[version] = (result.returncode, result.stderr, (directory / "Package.swift").read_text())

        for version, line in expected.items():
            status, stderr, manifest = actual[version]
            self.assertEqual(status, 0, f"{version}: {stderr}")
            self.assertIn(line, manifest, version)

    def test_package_traits_gives_both_manifests_the_same_traits_the_empty_set_included(self):
        directory = self.render(self.scratch / "package-traits", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text().replace("APPLE_ONLY_PACKAGES = []", 'APPLE_ONLY_PACKAGES = ["swift-property-based"]', 1)
        defaults = '.package(url: "https://github.com/x-sheep/swift-property-based", from: "2.0.1"),\n'
        expected = {
            '{}': defaults,
            '{"swift-property-based": []}': defaults.replace('"),', '", traits: []),'),
            '{"swift-property-based": ["default", "Extra"]}': defaults.replace('"),', '", traits: ["default", "Extra"]),'),
        }
        actual = {}

        for table in expected:
            modules.write_text(original.replace("PACKAGE_TRAITS = {}", f"PACKAGE_TRAITS = {table}", 1))
            result = run(sys.executable, "scripts/modules.py", cwd=directory)
            self.assertEqual(result.returncode, 0, result.stderr)
            actual[table] = [(directory / manifest).read_text() for manifest in ("Package.swift", "swift/Package.swift")]

        for table, line in expected.items():
            for manifest in actual[table]:
                self.assertIn(line, manifest, table)
                self.assertIn('.package(url: "https://github.com/Tyler-Keith-Thompson/SwiftPRNG", .upToNextMinor(from: "0.0.1")),\n', manifest)

    def test_check_refuses_a_package_listed_twice(self):
        directory = self.render(self.scratch / "package-repeated", "--library", "--architecture")
        modules = directory / "scripts" / "modules.py"
        row = '    ("standardbylaws", "https://github.com/Tyler-Keith-Thompson/StandardByLaws", "minor:0.0.8"),\n'
        modules.write_text(modules.read_text().replace("PACKAGES = [\n", "PACKAGES = [\n" + row, 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PACKAGES lists standardbylaws more than once", result.stderr)

    def test_check_refuses_package_traits_of_an_unknown_package_not_in_a_list_or_repeated(self):
        directory = self.render(self.scratch / "package-traits-refusals", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        cases = [
            ('{"missing": []}', "PACKAGE_TRAITS names unknown package missing"),
            ('{"swiftprng": "Extra"}', "PACKAGE_TRAITS gives swiftprng 'Extra', not a list of traits"),
            ('{"swiftprng": ["Extra", "Extra"]}', "PACKAGE_TRAITS lists a trait of swiftprng more than once"),
        ]
        for table, expected_message in cases:
            modules.write_text(original.replace("PACKAGE_TRAITS = {}", f"PACKAGE_TRAITS = {table}", 1))

            result = run(sys.executable, "scripts/modules.py", cwd=directory)

            self.assertNotEqual(result.returncode, 0, table)
            self.assertIn(expected_message, result.stderr)

    def test_package_swift_leaves_out_a_package_no_target_uses_with_or_without_ios_modules(self):
        row = '    ("swift-unused", "https://github.com/example/swift-unused", "1.0.0"),\n'
        url = "https://github.com/example/swift-unused"
        for label, flag in (("unused-library", "--library"), ("unused-app", "--app")):
            directory = self.render(self.scratch / label, flag)
            modules = directory / "scripts" / "modules.py"
            original = modules.read_text()
            self.assertEqual("IOS_MODULES = []\n" in original, flag == "--library", label)
            modules.write_text(original.replace("PACKAGES = [\n", "PACKAGES = [\n" + row, 1))

            result = run(sys.executable, "scripts/modules.py", cwd=directory)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(url, (directory / "Package.swift").read_text(), label)
            self.assertIn(url, (directory / "swift" / "Package.swift").read_text(), label)
            self.assertIn("https://github.com/Tyler-Keith-Thompson/SwiftPRNG", (directory / "Package.swift").read_text(), label)

    def test_package_swift_declares_an_apple_only_package_and_its_products_on_an_apple_host_alone(self):
        directory = self.render(self.scratch / "apple-only-package", "--library")
        modules = directory / "scripts" / "modules.py"
        row = '    ("apollo-ios", "https://github.com/apollographql/apollo-ios", "2.5.0"),\n'
        modules.write_text(modules.read_text()
                           .replace("PACKAGES = [\n", "PACKAGES = [\n" + row, 1)
                           .replace("APPLE_ONLY_PACKAGES = []", 'APPLE_ONLY_PACKAGES = ["apollo-ios"]', 1)
                           .replace('("GreetingsTests", ["Greetings", ', '("GreetingsTests", ["Greetings", "apollo-ios/ApolloAPI", ', 1)
                           .replace("TEST_SUPPORT_DEPENDENCIES = []", 'TEST_SUPPORT_DEPENDENCIES = ["apollo-ios/Apollo"]', 1))
        package = '.package(url: "https://github.com/apollographql/apollo-ios", from: "2.5.0"),'
        expected_apple_host = ("#if canImport(Darwin)\nlet appleOnlyDependencies: [Package.Dependency] = [\n"
                               f"    {package}\n]\n\n"
                               "func appleOnly(_ products: Target.Dependency...) -> [Target.Dependency] { products }\n"
                               "#else\nlet appleOnlyDependencies: [Package.Dependency] = []\n\n"
                               "func appleOnly(_ products: Target.Dependency...) -> [Target.Dependency] { [] }\n#endif\n")
        expected_dependencies = '    .package(url: "https://github.com/Tyler-Keith-Thompson/SwiftPRNG", .upToNextMinor(from: "0.0.1")),\n] + appleOnlyDependencies\n'
        expected_test = ('.product(name: "Sampling", package: "swiftprng")] + appleOnly(.product(name: "ApolloAPI", '
                         'package: "apollo-ios", condition: .when(platforms: applePlatforms))), exclude:')
        expected_support = ('dependencies: appleOnly(.product(name: "Apollo", package: "apollo-ios", '
                            'condition: .when(platforms: applePlatforms))), path:')

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        actual = (directory / "Package.swift").read_text()
        self.assertIn(expected_apple_host, actual)
        self.assertEqual(actual.count(package), 1)
        self.assertIn(expected_dependencies, actual)
        self.assertIn(expected_test, actual)
        self.assertIn(expected_support, actual)

    def test_package_swift_with_only_apple_only_packages_takes_its_dependencies_from_the_apple_host(self):
        directory = self.render(self.scratch / "apple-only-packages-alone", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        packages = original[original.index("PACKAGES = [\n"):original.index("\n]\n", original.index("PACKAGES = [\n")) + 3]
        row = 'PACKAGES = [\n    ("apollo-ios", "https://github.com/apollographql/apollo-ios", "2.5.0"),\n]\n'
        modules.write_text(original.replace(packages, row, 1)
                           .replace("APPLE_ONLY_PACKAGES = []", 'APPLE_ONLY_PACKAGES = ["apollo-ios"]', 1)
                           .replace('("GreetingsTests", ["Greetings", TEST_SUPPORT, "swift-property-based/PropertyBased", "swiftprng/Generators", "swiftprng/Sampling"]),',
                                    '("GreetingsTests", ["Greetings", TEST_SUPPORT, "apollo-ios/ApolloAPI"]),', 1))
        expected = "let dependencies: [Package.Dependency] = appleOnlyDependencies\n"

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(expected, (directory / "Package.swift").read_text())

    def test_package_swift_declares_a_package_only_the_test_support_target_uses(self):
        directory = self.render(self.scratch / "support-only-package", "--library")
        modules = directory / "scripts" / "modules.py"
        row = '    ("apollo-ios", "https://github.com/apollographql/apollo-ios", "1.0.0"),\n'
        modules.write_text(modules.read_text()
                           .replace("PACKAGES = [\n", "PACKAGES = [\n" + row, 1)
                           .replace("TEST_SUPPORT_DEPENDENCIES = []", 'TEST_SUPPORT_DEPENDENCIES = ["apollo-ios/ApolloAPI"]', 1))
        expected_package = '.package(url: "https://github.com/apollographql/apollo-ios", from: "1.0.0"),'
        expected_product = '.product(name: "ApolloAPI", package: "apollo-ios")'

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        actual = (directory / "Package.swift").read_text()
        self.assertIn(expected_package, actual)
        self.assertIn(expected_product, actual)

    def test_a_compiler_plugin_depends_on_a_support_module_in_both_build_systems(self):
        directory = self.render(self.scratch / "plugin-support", "--library")
        modules = directory / "scripts" / "modules.py"
        package = '    ("swift-syntax", "https://github.com/swiftlang/swift-syntax", "range:603.0.0..<605.0.0"),\n'
        modules.write_text(modules.read_text()
                           .replace("PACKAGES = [\n", "PACKAGES = [\n" + package, 1)
                           .replace("MODULES = [\n", 'MODULES = [\n    ("MacroSupport", "Macros", "Expansions plugins share.", ["swift-syntax/SwiftSyntax"]),\n', 1)
                           .replace("MACROS = []", 'MACROS = [("GreetingsMacros", "Macros", "Expands #demo.", ["swift-syntax/SwiftCompilerPlugin", "MacroSupport"])]', 1))
        expected_manifest = '.macro(name: "GreetingsMacros", dependencies: [.product(name: "SwiftCompilerPlugin", package: "swift-syntax"), "MacroSupport"]'
        expected_label = '"//Sources/MacroSupport",'

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(expected_manifest, (directory / "Package.swift").read_text())
        self.assertIn(expected_label, (directory / "Sources" / "GreetingsMacros" / "BUILD.bazel").read_text())

    def test_no_target_compiles_the_swift_files_in_its_docc_catalog(self):
        library = self.render(self.scratch / "docc-listings", "--library")
        modules = library / "scripts" / "modules.py"
        modules.write_text(modules.read_text()
                           .replace("MACROS = []", 'MACROS = [("GreetingsMacros", "Macros", "Expands #demo.", [])]', 1))
        generated = run(sys.executable, "scripts/modules.py", cwd=library)
        embedded = self.render(self.scratch / "docc-listings-embedded", "--embedded")
        mcp = self.render(self.scratch / "docc-listings-mcp", "--mcp")
        expected = 'srcs = glob(["**/*.swift"], exclude = ["*.docc/**"])'

        builds = {
            "module": (library / "Sources" / "Greetings" / "BUILD.bazel").read_text(),
            "test target": (library / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text(),
            "macro": (library / "Sources" / "GreetingsMacros" / "BUILD.bazel").read_text(),
            "executable": (mcp / "Sources" / f"{NAME}MCP" / "BUILD.bazel").read_text(),
        }
        firmware = [path.read_text() for path in (embedded / "Sources").glob("*/BUILD.bazel")
                    if "embedded_swift_module(" in path.read_text()]

        self.assertEqual(generated.returncode, 0, generated.stderr)
        for kind, build in builds.items():
            with self.subTest(kind):
                self.assertIn(expected, build)
                self.assertNotIn('glob(["**/*.swift"])', build)
        self.assertTrue(firmware)
        for build in firmware:
            self.assertEqual(build.count(expected), 2)

    def test_no_recipe_doc_names_the_example_module_which_a_project_replaces(self):
        directory = self.render(self.scratch / "recipe-docs", "--library", "--wasm", "--mutation", "--fuzz",
                                "--differential", "--benchmarks")
        expected = []

        actual = [line for line in (directory / "justfile").read_text().splitlines()
                  if line.startswith("[doc(") and "Greetings" in line]
        usage = (directory / "scripts" / "wasi_test.py").read_text().split('"""')[1]

        self.assertEqual(actual, expected)
        self.assertNotIn("Greetings", usage)

    def test_compilation_renders_a_compile_time_test_target_that_bazel_and_swiftpm_build(self):
        directory = self.render(self.scratch / "compilation-library", "--library", "--compilation")

        build = (directory / "Tests" / "GreetingsCompilationTests" / "BUILD.bazel").read_text()
        manifest = (directory / "Package.swift").read_text()
        module = (directory / "MODULE.bazel").read_text()
        justfile = (directory / "justfile").read_text()

        self.assertIn('load("//tools:compilation_testing.bzl", "swift_compilation_testing_modules")\n'
                      'load("//tools:swift_rules.bzl", "swift_library", "swift_test")\n', build)
        self.assertIn("swift_compilation_testing_modules(\n"
                      '    name = "GreetingsCompilationTestsModules",\n'
                      "    testonly = True,\n"
                      "    deps = [\n"
                      '        "//Sources/Greetings",\n'
                      "    ],\n"
                      ")\n", build)
        self.assertIn("swift_test(\n"
                      '    name = "GreetingsCompilationTests",\n'
                      '    data = [":GreetingsCompilationTestsModules"],\n'
                      '    size = "small",\n'
                      '    tags = ["debug-only", "no-sandbox"],\n', build)
        self.assertIn('.package(url: "https://github.com/pointfreeco/swift-compilation-testing", .upToNextMinor(from: "0.1.0")),\n',
                      manifest)
        self.assertIn('.testTarget(name: "GreetingsCompilationTests", dependencies: ["Greetings", '
                      '.product(name: "CompilationTesting", package: "swift-compilation-testing")]', manifest)
        self.assertIn('    "swiftpkg_swift_compilation_testing",\n', module)
        self.assertIn('    SWIFT_EXEC="${SWIFT_EXEC:-$(env -u TOOLCHAINS xcrun --toolchain default -f swiftc)}" '
                      "{{SWIFT}} test {{args}}\n", justfile)
        for path in ["tools/compilation_testing.bzl", "docs/agents/compilation-tests.md",
                     "Tests/GreetingsCompilationTests/GreetingCompilationTests.swift"]:
            self.assertTrue((directory / path).is_file(), path)
        # GreetingsTests, which doesn't depend on the package, is as before.
        self.assertNotIn("Modules", (directory / "Tests" / "GreetingsTests" / "BUILD.bazel").read_text())

    def test_a_render_without_compilation_names_none_of_it(self):
        for label, flags in [("no-compilation-library", ["--library", "--wasm", "--windows"]),
                             ("no-compilation-server", ["--server"]),
                             ("no-compilation-app", ["--app"])]:
            directory = self.render(self.scratch / label, *flags)

            rendered = tree(directory)

            self.assertFalse([path for path in rendered if "compilation" in path.lower()], label)
            for path, text in rendered.items():
                for word in [b"compilation-testing", b"compilation_testing", b"COMPILATION_TESTING",
                             b"GreetingsCompilationTests", b"compilation:", b"SWIFT_EXEC",
                             b"compilation_tests", b"IOS_COMPILATION", b"GreetingsIOSCompilationTests"]:
                    self.assertNotIn(word, text, f"{label}: {path}")

    def test_compilation_renders_an_ios_simulator_compile_time_target_that_bazel_alone_runs_on_macos(self):
        directory = self.render(self.scratch / "compilation-ios", "--library", "--compilation")

        build = (directory / "Tests" / "GreetingsIOSCompilationTests" / "BUILD.bazel").read_text()
        manifest = (directory / "Package.swift").read_text()
        root = (directory / "BUILD.bazel").read_text()
        packages = (directory / "tools" / "compilation_tests.bzl").read_text()
        mac_only = ("    target_compatible_with = select({\n"
                    "        # IOS_COMPILATION_TESTS in scripts/modules.py: the iOS simulator's SDK is Xcode's.\n"
                    '        "@platforms//os:macos": [],\n'
                    '        "//conditions:default": ["@platforms//:incompatible"],\n'
                    "    }),\n")

        self.assertIn(mac_only + "    # Read by //:package_swift_test, which checks Package.swift against the Bazel graph.\n"
                      '    visibility = ["//:__pkg__"],\n'
                      "    deps = [\n"
                      '        "@swiftpkg_swift_compilation_testing//:CompilationTesting",\n'
                      "    ],\n", build)
        self.assertIn("swift_compilation_testing_modules(\n"
                      '    name = "GreetingsIOSCompilationTestsModules",\n'
                      "    testonly = True,\n"
                      '    ios_simulator_minimum_os = "18.0",\n'
                      + mac_only +
                      "    deps = [\n"
                      '        "//Sources/Greetings",\n'
                      "    ],\n"
                      ")\n", build)
        self.assertIn("swift_test(\n"
                      '    name = "GreetingsIOSCompilationTests",\n'
                      '    data = [":GreetingsIOSCompilationTestsModules"],\n'
                      "    env = {\n"
                      '        "IOS_SIMULATOR_TARGET": "arm64-apple-ios18.0-simulator",\n'
                      "    },\n"
                      '    size = "small",\n'
                      '    tags = ["debug-only", "no-sandbox"],\n'
                      + mac_only, build)
        self.assertNotIn("GreetingsIOSCompilationTests", manifest)
        self.assertIn('IOS_COMPILATION_TEST_PACKAGES = [\n    "Tests/GreetingsIOSCompilationTests",\n]\n', packages)
        self.assertIn('load("//tools:compilation_tests.bzl", "IOS_COMPILATION_TEST_PACKAGES")\n', root)
        self.assertIn("        if package not in SIMULATOR_TEST_PACKAGES and package not in LIVE_TEST_PACKAGES "
                      "and package not in IOS_COMPILATION_TEST_PACKAGES\n", root)
        rule = (directory / "tools" / "compilation_testing.bzl").read_text()
        self.assertIn('"deps": attr.label_list(providers = [SwiftInfo], cfg = _deps_platform,', rule)
        self.assertIn('"//command_line_option:ios_minimum_os": attr.ios_simulator_minimum_os,', rule)
        # The host target is as before.
        self.assertNotIn("ios_simulator_minimum_os", (directory / "Tests" / "GreetingsCompilationTests" / "BUILD.bazel").read_text())

    def test_an_ios_simulator_compile_time_target_is_refused_in_tables_swiftpm_reads(self):
        directory = self.render(self.scratch / "compilation-ios-refusals", "--library", "--compilation", "--wasm",
                                "--windows")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        cases = [
            (original.replace('NON_WASI_TARGETS = ["GreetingsCompilationTests"]\n',
                              'NON_WASI_TARGETS = ["GreetingsCompilationTests", "GreetingsIOSCompilationTests"]\n'),
             "NON_WASI_TARGETS names GreetingsIOSCompilationTests, which is no module, executable or test target Package.swift declares"),
            (original.replace('NON_WINDOWS_TARGETS = ["GreetingsCompilationTests"]\n',
                              'NON_WINDOWS_TARGETS = ["GreetingsCompilationTests", "GreetingsIOSCompilationTests"]\n'),
             "NON_WINDOWS_TARGETS names GreetingsIOSCompilationTests, which is no module, executable or test target Package.swift declares"),
            (original.replace("\nLIVE_TESTS = []\n", '\nLIVE_TESTS = ["GreetingsIOSCompilationTests"]\n'),
             "GreetingsIOSCompilationTests compiles its snippets for the iOS simulator, a Bazel-only target that takes no other table"),
            (original.replace('IOS_COMPILATION_TESTS = ["GreetingsIOSCompilationTests"]\n',
                              'IOS_COMPILATION_TESTS = ["GreetingsIOSCompilationTests", "GreetingsTests"]\n'),
             "GreetingsTests is in IOS_COMPILATION_TESTS but doesn't depend on swift-compilation-testing/CompilationTesting"),
            (original.replace('IOS_COMPILATION_TESTS = ["GreetingsIOSCompilationTests"]\n',
                              'IOS_COMPILATION_TESTS = ["GreetingsIOSCompilationTests", "Missing"]\n'),
             "IOS_COMPILATION_TESTS names unknown test target Missing"),
        ]
        found = {}

        for text, _ in cases:
            self.assertNotEqual(text, original)
            modules.write_text(text)
            found[text] = run(sys.executable, "scripts/modules.py", cwd=directory)

        for text, message in cases:
            self.assertNotEqual(found[text].returncode, 0, message)
            self.assertIn(message, found[text].stderr)

    def test_compile_time_tests_are_left_out_of_wasi_and_windows_and_refused_in_a_simulator(self):
        directory = self.render(self.scratch / "compilation-refusals", "--library", "--compilation", "--wasm",
                                "--windows", "--simulator")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        cases = [
            (original.replace('NON_WASI_TARGETS = ["GreetingsCompilationTests"]\n', "NON_WASI_TARGETS = []\n"),
             "GreetingsCompilationTests runs compile-time tests (swift-compilation-testing/CompilationTesting), "
             "which WASI can't start a compiler for: list it in NON_WASI_TARGETS"),
            (original.replace("\nSIMULATOR_TESTS = []\n", '\nSIMULATOR_TESTS = ["GreetingsCompilationTests"]\n'),
             "GreetingsCompilationTests runs compile-time tests (swift-compilation-testing/CompilationTesting), "
             "which a simulator can't run"),
        ]
        found = {}

        for text, _ in cases:
            modules.write_text(text)
            found[text] = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertIn('NON_WASI_TARGETS = ["GreetingsCompilationTests"]\n', original)
        self.assertIn('NON_WINDOWS_TARGETS = ["GreetingsCompilationTests"]\n', original)
        for text, message in cases:
            self.assertNotEqual(found[text].returncode, 0, message)
            self.assertIn(message, found[text].stderr)

    def test_the_compile_time_tests_modules_name_a_module_maps_headers_from_the_execution_root(self):
        directory = self.render(self.scratch / "compilation-module-map", "--library", "--compilation")
        rule = (directory / "tools" / "compilation_testing.bzl").read_text()
        command = re.search(r'_REROOT = """(.*?)"""', rule, re.S).group(1).replace("\\\\", "\\")
        # The execution root: a module map as rules_swift_package_manager generates one, its headers
        # relative to its own place under bazel-out, and the headers' directories.
        root = directory / "execroot"
        original = root / "bazel-out" / "cfg" / "bin" / "external" / "dep" / "C.modulemap_dir" / "module.modulemap"
        original.parent.mkdir(parents=True)
        original.write_text('module C {\n    header "../../../../../../external/dep/Include/C.h"\n'
                            '    private header "../../../../../../external/dep/Include/C_private.h"\n'
                            '    umbrella "../../../../../../external/dep/Include/Umbrella"\n'
                            '    header "/usr/include/stdio.h"\n    link "c"\n}')
        (root / "external" / "dep" / "Include" / "Umbrella").mkdir(parents=True)
        copy = root / "bazel-out" / "cfg" / "bin" / "Tests" / "XTests" / "C.build" / "module.modulemap"
        copy.parent.mkdir(parents=True)

        result = subprocess.run(["sh", "-c", command, "sh", "bazel-out/cfg/bin/external/dep/C.modulemap_dir/module.modulemap",
                                 "bazel-out/cfg/bin/Tests/XTests/C.build/module.modulemap"],
                                cwd=root, capture_output=True, text=True)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(copy.read_text(),
                         'module C {\n    header "external/dep/Include/C.h"\n'
                         '    private header "external/dep/Include/C_private.h"\n'
                         '    umbrella "external/dep/Include/Umbrella"\n'
                         '    header "/usr/include/stdio.h"\n    link "c"\n}\n')

    def test_add_compilation_to_a_library_gives_a_fresh_render_with_it_plus_the_project_edits(self):
        project = self.project("add-compilation", {}, "--library")
        self.own_edits(project)
        expected = self.render(self.scratch / "expected-compilation", "--library", "--compilation")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")

        result = self.template_py("add", str(project), "--compilation")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual, wanted = tree(project), tree(expected)
        self.assertEqual(sorted(actual), sorted(wanted))
        for path in sorted(wanted):
            self.assertEqual(actual[path], wanted[path], path)
        self.assertTrue(json.loads((project / ".template.json").read_text())["compilation"])

    def test_architecture_renders_the_bylaws_over_the_sources_and_tests_of_every_type(self):
        for kind in ["library", "server", "embedded", "mcp", "app"]:
            with self.subTest(kind):
                directory = self.render(self.scratch / f"architecture-{kind}", f"--{kind}", "--architecture")

                build = (directory / "Tests" / "ArchitectureTests" / "BUILD.bazel").read_text()
                manifest = (directory / "Package.swift").read_text()
                module = (directory / "MODULE.bazel").read_text()
                tests = (directory / "Tests" / "ArchitectureTests" / "ArchitectureTests.swift").read_text()

                self.assertIn('        "@swiftpkg_standardbylaws//:StandardByLaws",\n', build)
                self.assertIn('    data = [\n        "//:Package.swift",\n        "//Sources/Greetings:srcs",\n', build)
                # Every module, executable and test target, its own directory included.
                staged = set(re.findall(r'"//((?:Sources|Tests)/\w+):srcs"', build))
                holding_swift = {path.parent.relative_to(directory).as_posix()
                                 for root in ["Sources", "Tests"] for path in directory.glob(f"{root}/*/BUILD.bazel")}
                self.assertEqual(staged, holding_swift)
                requirement = '.package(url: "https://github.com/Tyler-Keith-Thompson/StandardByLaws", .upToNextMinor(from: "0.0.9")),\n'
                self.assertIn(requirement, manifest)
                self.assertIn(requirement, (directory / "swift" / "Package.swift").read_text())
                self.assertIn('.testTarget(name: "ArchitectureTests", dependencies: [.product(name: "StandardByLaws", '
                              'package: "standardbylaws")', manifest)
                self.assertIn('    "swiftpkg_standardbylaws",\n', module)
                # The files the tests expect to find are in this type's render.
                expected_files = re.findall(r'"/((?:Sources|Tests)/[^"]+)"', tests)
                self.assertEqual(len(expected_files), 4)
                for path in expected_files + ["docs/agents/architecture-tests.md"]:
                    self.assertTrue((directory / path).is_file(), path)
                self.assertIn("docs/agents/architecture-tests.md", (directory / "AGENTS.md").read_text())
                # Only the app uses DependencyInjection.
                injection = [build, manifest, tests, (directory / "scripts" / "modules.py").read_text()]
                self.assertEqual(["DependencyInjectionBylaws" in text for text in injection], [kind == "app"] * 4)
                self.assertEqual("[Bylaw].dependencyInjection" in tests, kind == "app")
                self.assertEqual(tests.count('@Test("The sources follow the bylaws"'), 1)

    def test_architecture_lowers_the_apps_concurrency_extras_minimum_to_what_swift_bylaws_pins(self):
        requirement = '.package(url: "https://github.com/pointfreeco/swift-concurrency-extras", from: "{}"),\n'

        without = self.render(self.scratch / "architecture-extras-off", "--app")
        with_option = self.render(self.scratch / "architecture-extras-on", "--app", "--architecture")

        for directory, expected in [(without, "1.4.3"), (with_option, "1.4.1")]:
            manifest = (directory / "swift" / "Package.swift").read_text()
            self.assertEqual(re.findall(r'.*swift-concurrency-extras.*', manifest), [f"        {requirement.format(expected)}".rstrip()])

    def test_architecture_works_without_swiftpm_from_module_bazel(self):
        for kind in ["app", "mcp"]:
            with self.subTest(kind):
                directory = self.render(self.scratch / f"architecture-no-swiftpm-{kind}", f"--{kind}", "--no-swiftpm",
                                        "--architecture")

                build = (directory / "Tests" / "ArchitectureTests" / "BUILD.bazel").read_text()
                guide = (directory / "docs" / "agents" / "architecture-tests.md").read_text()

                self.assertIn('    data = [\n        "//:MODULE.bazel",\n        "//Sources/Greetings:srcs",\n', build)
                self.assertIn('exports_files(["MODULE.bazel"])', (directory / "BUILD.bazel").read_text())
                self.assertFalse((directory / "Package.swift").exists())
                for word in ["Package.swift", "spm-test", "mode: .record"]:
                    self.assertNotIn(word, guide)

    def test_a_render_without_architecture_names_none_of_it(self):
        for label, flags in [("library", ["--library", "--wasm", "--windows", "--compilation"]), ("server", ["--server"]),
                             ("embedded", ["--embedded"]), ("mcp", ["--mcp"]), ("mcp-no-swiftpm", ["--mcp", "--no-swiftpm"]),
                             ("app", ["--app"])]:
            directory = self.render(self.scratch / f"no-architecture-{label}", *flags)

            rendered = tree(directory)

            # The firmware has files for the chip's architecture, so the word alone proves nothing.
            self.assertFalse([path for path in rendered if re.search("architecture-?tests", path.lower())], label)
            for path, text in rendered.items():
                for word in [b"bylaw", b"architecturetests", b"architecture-tests", b"architecture:line",
                             b"architecture:begin", b"architecture:end"]:
                    self.assertNotIn(word, text.lower(), f"{label}: {path}")

    def test_architecture_and_compilation_tests_stay_out_of_the_wasi_and_windows_builds_in_every_combination(self):
        cases = {(): "[]",
                 ("--compilation",): '["GreetingsCompilationTests"]',
                 ("--architecture",): '["ArchitectureTests"]',
                 ("--compilation", "--architecture"): '["GreetingsCompilationTests", "ArchitectureTests"]'}
        for flags, expected in cases.items():
            with self.subTest(flags):
                directory = self.render(self.scratch / f"architecture-platforms{''.join(flags)}", "--library", "--wasm",
                                        "--windows", *flags)

                modules = (directory / "scripts" / "modules.py").read_text()
                manifest = (directory / "Package.swift").read_text()

                self.assertEqual(re.findall(r"^NON_(?:WASI|WINDOWS)_TARGETS = .*$", modules, re.M),
                                 [f"NON_WASI_TARGETS = {expected}", f"NON_WINDOWS_TARGETS = {expected}"])
                self.assertEqual("let nonWASITargets: Set<String> = wasiTests == nil ? [] : " + expected in manifest, bool(flags))
                self.assertEqual("let nonWindowsTargets: Set<String> = " + expected in manifest, bool(flags))

    def test_add_architecture_gives_a_fresh_render_with_it_plus_the_project_edits_and_remove_takes_it_away(self):
        project = self.project("add-architecture", {}, "--library")
        self.own_edits(project)
        before = tree(project)
        expected = self.render(self.scratch / "expected-architecture", "--library", "--architecture")
        agents = expected / "AGENTS.md"
        agents.write_text(agents.read_text().replace(PLACEHOLDER, DESCRIPTION))
        (expected / "Sources" / "Greetings" / "Farewell.swift").write_text("public let farewell = \"Goodbye\"\n")

        added = self.template_py("add", str(project), "--architecture")
        with_option = tree(project)
        stamped = json.loads((project / ".template.json").read_text())["architecture"]
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "architecture", cwd=project)
        removed = self.template_py("remove", str(project), "--architecture")

        self.assertEqual(added.returncode, 0, added.stdout + added.stderr)
        self.assertEqual(with_option, tree(expected))
        self.assertIs(stamped, True)
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        self.assertEqual(tree(project), before)
        self.assertIs(json.loads((project / ".template.json").read_text())["architecture"], False)

    def test_bootstrap_and_stamp_record_architecture(self):
        stand_ins = self.scratch / "stand-ins"
        stand_ins.mkdir(exist_ok=True)
        just = stand_ins / "just"
        just.write_text("#!/bin/sh\nexit 0\n")
        just.chmod(0o755)
        destination = self.scratch / "bootstrap-architecture"
        environment = dict(os.environ, PATH=f"{stand_ins}{os.pathsep}{os.environ['PATH']}")

        result = subprocess.run(["bash", str(self.template / "bootstrap.sh"), "--mcp", "--no-swiftpm", "--architecture",
                                 "--yes", NAME, str(destination)], cwd=self.scratch, capture_output=True, text=True,
                                env=environment)
        bootstrapped = json.loads((destination / ".template.json").read_text())
        (destination / ".template.json").unlink()
        restamped = self.template_py("stamp", str(destination), "--type", "mcp", "--no-swiftpm", "--architecture",
                                     "--name", NAME)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(restamped.returncode, 0, restamped.stdout + restamped.stderr)
        self.assertIs(bootstrapped["architecture"], True)
        self.assertIs(bootstrapped["compilation"], False)
        self.assertEqual(json.loads((destination / ".template.json").read_text()), bootstrapped)

    def test_a_compile_failure_test_finds_a_generated_module_maps_headers_relative_to_the_execution_root(self):
        directory = self.render(self.scratch / "compile-failure-clang", "--library")
        rule = (directory / "tools" / "compile_failure_test.bzl").read_text()
        script = re.search(r'_SCRIPT = """(.*?)"""', rule, re.S).group(1)
        # The runfiles tree: the module map under its short path, the header under the external
        # repository's, as rules_swift_package_manager generates them.
        runfiles = directory / "runfiles" / "_main"
        (runfiles / "../dep/C.modulemap_dir").mkdir(parents=True)
        (runfiles / "../dep/Include").mkdir(parents=True)
        (runfiles / "../dep/C.modulemap_dir/module.modulemap").write_text(
            'module C {\n    header "../../../../../../external/dep/Include/C.h"\n}\n')
        (runfiles / "../dep/Include/C.h").write_text("int c(void);\n")
        clang_files = ("bazel-out/darwin_arm64-dbg/bin/external/dep/C.modulemap_dir/module.modulemap\t"
                       "../dep/C.modulemap_dir/module.modulemap\n"
                       "external/dep/Include/C.h\t../dep/Include/C.h")
        arguments = ('-Xcc "-fmodule-map-file=$root/bazel-out/darwin_arm64-dbg/bin/external/dep/C.modulemap_dir/'
                     'module.modulemap" -Xcc "-I$root/external/dep/Include"')
        bin_directory = directory / "fake-bin"
        bin_directory.mkdir()
        # Stands in for xcrun and swiftc: resolves the module map's header from the map's own
        # directory, as clang does, and the include path, and fails when either is missing.
        stand_in = ('#!/bin/sh\nfor argument in "$@"; do case "$argument" in\n'
                    '  -fmodule-map-file=*) map="${argument#-fmodule-map-file=}" ;;\n'
                    '  -I*) include="${argument#-I}" ;;\nesac; done\n'
                    'header="$(sed -n \'s/.*header "\\(.*\\)"/\\1/p\' "$map")"\n'
                    '[ -f "$(dirname "$map")/$header" ] || { echo "error: header \'$header\' not found" >&2; exit 1; }\n'
                    '[ -f "$include/C.h" ] || { echo "error: no C.h in $include" >&2; exit 1; }\n')
        for name in ("xcrun", "swiftc"):
            (bin_directory / name).write_text(stand_in)
            (bin_directory / name).chmod(0o755)
        environment = {**os.environ, "PATH": f"{bin_directory}:{os.environ['PATH']}", "TEST_TMPDIR": str(directory)}
        text = script % ("", "", "", clang_files, arguments, "Fixture.swift", "", "Fixture.swift", "Fixture.swift", "",
                         0, 0, 0)

        actual = subprocess.run(["sh", "-c", text], cwd=runfiles, env=environment, capture_output=True, text=True)

        self.assertEqual(actual.returncode, 0, actual.stdout + actual.stderr)

    def test_a_compile_failure_test_passes_its_copts_to_the_compiler_and_pins_the_error_count(self):
        directory = self.render(self.scratch / "compile-failure", "--library")
        rule = (directory / "tools" / "compile_failure_test.bzl").read_text()
        script = re.search(r'_SCRIPT = """(.*?)"""', rule, re.S).group(1)
        bin_directory = directory / "fake-bin"
        bin_directory.mkdir()
        recorded = directory / "arguments"
        # Stands in for xcrun and swiftc: records its arguments, then reports two errors.
        stand_in = (f'#!/bin/sh\nprintf "%s\\n" "$@" > "{recorded}"\n'
                    'echo "Fixture.swift:1:1: error: first" >&2\n'
                    'echo "Fixture.swift:2:1: note: not an error" >&2\n'
                    'echo "Fixture.swift:3:1: error: second" >&2\nexit 1\n')
        for name in ("xcrun", "swiftc"):
            (bin_directory / name).write_text(stand_in)
            (bin_directory / name).chmod(0o755)
        environment = {**os.environ, "PATH": f"{bin_directory}:{os.environ['PATH']}", "TEST_TMPDIR": str(directory)}

        def run_script(error_count):
            # The arguments _swift_compile_failure_test_impl formats it with, in its order.
            expected = ["error: first"]
            text = script % ("", "", "", "", "-I 'Sources/X' '-default-isolation' 'MainActor'", "Fixture.swift", "".join(expected),
                             "Fixture.swift", "Fixture.swift", "\n".join(expected), error_count, error_count, error_count)
            return subprocess.run(["sh", "-c", text], cwd=directory, env=environment, capture_output=True, text=True)

        matching = run_script(2)
        differing = run_script(1)
        unchecked = run_script(0)

        self.assertEqual(matching.returncode, 0, matching.stdout)
        self.assertEqual(differing.returncode, 1, differing.stdout)
        self.assertIn("The compiler reported 2 errors, not 1.", differing.stdout)
        self.assertEqual(unchecked.returncode, 0, unchecked.stdout)
        arguments = recorded.read_text().splitlines()
        self.assertEqual(arguments[arguments.index("-I") + 1:arguments.index("-I") + 4], ["Sources/X", "-default-isolation", "MainActor"])
        self.assertIn("clang_arguments +\n                 [_quote(argument) for argument in ctx.attr.copts]", rule)
        self.assertIn('"copts": attr.string_list(', rule)
        self.assertIn('"error_count": attr.int(', rule)

    def test_a_compile_failure_test_loads_its_deps_plugins_once_each_sorted_with_only_the_executable(self):
        directory = self.render(self.scratch / "compile-failure-plugins", "--library")

        rule = (directory / "tools" / "compile_failure_test.bzl").read_text()

        self.assertIn("for plugin in module.swift.plugins:\n                plugins[plugin.executable.short_path] = plugin", rule)
        self.assertIn("for path, plugin in sorted(plugins.items()):\n        files.append(plugin.executable)", rule)
        self.assertIn('"-load-plugin-executable " + _quote(path + "#" + ",".join(plugin.module_names.to_list()))', rule)
        for gone in ['"plugin": attr.label(', '"plugin_module_name"', "ctx.attr.plugin", "plugin_module_name ="]:
            self.assertNotIn(gone, rule)
        self.assertNotIn("default_runfiles", rule)
        self.assertIn("takes\nthe plugin from its `deps`", (directory / "docs" / "agents" / "macros.md").read_text())

    def test_a_compile_failure_test_for_the_simulator_type_checks_against_its_sdk_and_builds_deps_for_it(self):
        directory = self.render(self.scratch / "compile-failure-simulator", "--library", "--simulator")
        rule = (directory / "tools" / "compile_failure_test.bzl").read_text()
        script = re.search(r'_SCRIPT = """(.*?)"""', rule, re.S).group(1)
        bin_directory = directory / "fake-bin"
        bin_directory.mkdir()
        recorded = directory / "arguments"
        # Stands in for xcrun and swiftc: records how it was called, then compiles cleanly.
        for name in ("xcrun", "swiftc"):
            (bin_directory / name).write_text(f'#!/bin/sh\nprintf "%s\\n" "{name}" "$@" > "{recorded}"\nexit 0\n')
            (bin_directory / name).chmod(0o755)
        environment = {**os.environ, "PATH": f"{bin_directory}:{os.environ['PATH']}", "TEST_TMPDIR": str(directory)}

        def run_script(minimum_os):
            # The arguments _swift_compile_failure_test_impl formats it with, in its order: a control.
            text = script % (minimum_os, minimum_os, "", "", "-I 'Sources/X'", "Fixture.swift", "", "Fixture.swift", "Fixture.swift", "", 0, 0, 0)
            result = subprocess.run(["sh", "-c", text], cwd=directory, env=environment, capture_output=True, text=True)
            return result, recorded.read_text().splitlines()

        simulator, simulator_arguments = run_script("18.0")
        host, host_arguments = run_script("")

        self.assertEqual(simulator.returncode, 0, simulator.stdout)
        self.assertEqual(simulator_arguments[:6], ["xcrun", "--sdk", "iphonesimulator", "swiftc", "-target", "arm64-apple-ios18.0-simulator"])
        self.assertEqual(host.returncode, 0, host.stdout)
        self.assertEqual(host_arguments[:3], ["xcrun", "swiftc", "-typecheck"])
        self.assertIn('"deps": attr.label_list(providers = [SwiftInfo], cfg = _deps_platform),', rule)
        self.assertIn('Label("@build_bazel_apple_support//platforms:ios_sim_arm64")', rule)
        self.assertIn('"//command_line_option:ios_minimum_os": attr.ios_simulator_minimum_os,', rule)
        self.assertIn("ios_simulator_minimum_os", (directory / "docs" / "agents" / "macros.md").read_text())

    def test_a_compile_failure_test_that_searches_the_developer_paths_finds_testing_and_its_macros_plugin(self):
        directory = self.render(self.scratch / "compile-failure-testing", "--library")
        rule = (directory / "tools" / "compile_failure_test.bzl").read_text()
        script = re.search(r'_SCRIPT = """(.*?)"""', rule, re.S).group(1)
        bin_directory = directory / "fake-bin"
        bin_directory.mkdir()
        recorded = directory / "arguments"
        # Stands in for xcrun: names a platform and a toolchain with a space in their paths, and
        # records the compiler's arguments.
        (bin_directory / "xcrun").write_text(
            '#!/bin/sh\ncase "$*" in\n'
            '  *--show-sdk-platform-path) echo "/My Xcode/$2.platform" ;;\n'
            '  *"--find swiftc") echo "/My Xcode/usr/bin/swiftc" ;;\n'
            f'  *) printf "%s\\n" "$@" > "{recorded}" ;;\nesac\n')
        (bin_directory / "xcrun").chmod(0o755)
        environment = {**os.environ, "PATH": f"{bin_directory}:{os.environ['PATH']}", "TEST_TMPDIR": str(directory)}

        def arguments(minimum_os, testing_sdk):
            # The arguments _swift_compile_failure_test_impl formats it with, in its order: a control.
            text = script % (minimum_os, minimum_os, testing_sdk, "", "-I 'Sources/X'", "Fixture.swift", "", "Fixture.swift", "Fixture.swift", "", 0, 0, 0)
            result = subprocess.run(["sh", "-c", text], cwd=directory, env=environment, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return recorded.read_text().splitlines()

        for minimum_os, sdk in (("", "macosx"), ("18.0", "iphonesimulator")):
            expected = ["-F", f"/My Xcode/{sdk}.platform/Developer/Library/Frameworks", "-I", f"/My Xcode/{sdk}.platform/Developer/usr/lib",
                        "-plugin-path", "/My Xcode/usr/lib/swift/host/plugins/testing", "-I", "Sources/X", "Fixture.swift"]
            self.assertEqual(arguments(minimum_os, sdk)[-len(expected):], expected)
            self.assertNotIn("-plugin-path", arguments(minimum_os, ""))
        self.assertIn('testing_sdk = "iphonesimulator" if ctx.attr.ios_simulator_minimum_os else "macosx"', rule)
        self.assertIn("always_include_developer_search_paths = True", (directory / "docs" / "agents" / "macros.md").read_text())

    def test_check_refuses_a_plugin_on_a_plugin_an_ios_or_testing_module_one_reaching_a_plugin_or_an_example(self):
        directory = self.render(self.scratch / "plugin-refusals", "--library", "--ios")
        modules = directory / "scripts" / "modules.py"
        package = '    ("swift-syntax", "https://github.com/swiftlang/swift-syntax", "range:603.0.0..<605.0.0"),\n'
        original = (modules.read_text()
                    .replace("PACKAGES = [\n", "PACKAGES = [\n" + package, 1)
                    .replace("MODULES = [\n", 'MODULES = [\n    ("Support", "Macros", "Expansions.", []),\n'
                             '    ("Declarations", "Macros", "Declares #demo.", ["DemoMacros"]),\n', 1))
        demo = '("DemoMacros", "Macros", "Expands #demo.", ["swift-syntax/SwiftCompilerPlugin"])'

        def generate(dependency, **tables):
            text = original.replace("MACROS = []", f'MACROS = [{demo}, ("OtherMacros", "Macros", "Expands #other.", ["{dependency}"])]', 1)
            for table, value in tables.items():
                text = re.sub(rf"^{table} = \[\](  # [!a-z]+:line)?$", f"{table} = {value}", text, count=1, flags=re.M)
            modules.write_text(text)
            return run(sys.executable, "scripts/modules.py", cwd=directory)

        actual = {
            "plugin": generate("DemoMacros").stderr,
            "ios": generate("Support", IOS_MODULES='["Support"]').stderr,
            "testing": generate("Support", TESTING_MODULES='["Support"]', NON_UMBRELLA_MODULES='["Support"]').stderr,
            "reaches": generate("Declarations").stderr,
            "example": generate("Support", EXAMPLE_MODULES='["Support"]').stderr,
        }
        listed = generate("Support", EXAMPLE_MODULES='["Support", "OtherMacros"]')

        self.assertIn("the plugin OtherMacros depends on the plugin DemoMacros: share the code through a module in MODULES", actual["plugin"])
        self.assertIn("the plugin OtherMacros depends on the iOS module Support, which the compiler can't load", actual["ios"])
        self.assertIn("the plugin OtherMacros depends on Support, which imports Testing, a test-only library", actual["testing"])
        self.assertIn("the plugin OtherMacros depends on Declarations, which reaches the plugin DemoMacros", actual["reaches"])
        self.assertIn("the plugin OtherMacros depends on the example module Support, so it must be in EXAMPLE_MODULES", actual["example"])
        self.assertEqual(listed.returncode, 0, listed.stderr)

    def test_an_umbrella_in_testing_modules_imports_the_modules_that_import_testing(self):
        directory = self.render(self.scratch / "testing-umbrella", "--library")
        modules = directory / "scripts" / "modules.py"
        modules.write_text(modules.read_text().replace("TESTING_MODULES = []", 'TESTING_MODULES = [PROJECT, "Greetings"]', 1))

        result = run(sys.executable, "scripts/modules.py", cwd=directory)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("@_exported import Greetings\n", (directory / "Sources" / NAME / f"{NAME}.swift").read_text())
        for module in (NAME, "Greetings"):
            build = (directory / "Sources" / module / "BUILD.bazel").read_text()
            self.assertEqual(build.count("    always_include_developer_search_paths = True,\n"), 2, module)

    def test_check_refuses_a_testing_module_in_an_ordinary_umbrella_or_under_an_executable(self):
        directory = self.render(self.scratch / "testing-umbrella-refusals", "--library")
        modules = directory / "scripts" / "modules.py"
        original = modules.read_text()
        listed = {
            "in the umbrella": ('["Greetings"]', "[]", ""),
            "under an executable": ('["Greetings"]', '["Greetings"]', '["Greetings"]'),
            "an unknown module beside the umbrella": ('[PROJECT, "Missing"]', "[]", ""),
        }
        expected = {
            "in the umbrella": "Greetings imports Testing, so the umbrella must leave it out: list it in NON_UMBRELLA_MODULES",
            "under an executable": "the executable Greeter depends on Greetings, which imports Testing, a test-only library",
            "an unknown module beside the umbrella": "TESTING_MODULES names unknown module Missing",
        }
        actual = {}

        for case, (testing, outside, executable) in listed.items():
            text = (original.replace("NON_UMBRELLA_MODULES = []", f"NON_UMBRELLA_MODULES = {outside}", 1)
                    .replace("\nTESTING_MODULES = []", f"\nTESTING_MODULES = {testing}", 1))
            if executable:
                text = text.replace("EXECUTABLES = [\n", f'EXECUTABLES = [\n    ("Greeter", "Greets.", {executable}),\n', 1)
            modules.write_text(text)
            actual[case] = run(sys.executable, "scripts/modules.py", cwd=directory)

        for case, message in expected.items():
            self.assertNotEqual(actual[case].returncode, 0, case)
            self.assertIn(message, actual[case].stderr, case)

    def test_update_reports_no_duplicate_for_a_statement_the_files_already_repeat(self):
        # The project adds a check of its own, and the template another elsewhere, each with an
        # `if "/" in d:` that scripts/modules.py's checks already hold several of.
        project = self.project("repeated-statement", {}, "--library")
        modules = project / "scripts" / "modules.py"
        project_check = 'def check_project_names(deps):\n    for d in deps:\n        if "/" in d:\n            continue\n\n\n'
        modules.write_text(modules.read_text().replace("def check():\n", project_check + "def check():\n", 1))
        git("commit", "-q", "-am", "a check of the project's own", cwd=project)
        git("checkout", "-q", "-b", "adds-a-check", cwd=self.template)
        template_modules = self.template / "scripts" / "modules.py"
        template_check = 'def check_template_names(deps):\n    for d in deps:\n        if "/" in d:\n            break\n\n\n'
        template_modules.write_text(template_modules.read_text().replace(
            "def check_resources(names):\n", template_check + "def check_resources(names):\n", 1))
        git("commit", "-q", "-am", "a check of the template's", cwd=self.template)
        after = git("rev-parse", "HEAD", cwd=self.template)
        git("checkout", "-q", "main", cwd=self.template)

        result = self.template_py("update", str(project), "--to", after)

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("DUPLICATES", result.stdout)
        text = modules.read_text()
        self.assertIn("def check_project_names(deps):", text)
        self.assertIn("def check_template_names(deps):", text)

    def test_update_reports_a_function_the_project_had_already_copied_in_by_hand(self):
        # The project copied the template's coming helper in near the top; the template adds it lower
        # down, so git merge-file keeps both copies without a marker.
        project = self.project("function-twice", {}, "--library")
        modules = project / "scripts" / "modules.py"
        helper = 'def module_label(name):\n    return f"//Sources/{name}"\n\n\n'
        modules.write_text(modules.read_text().replace("def check():\n", helper + "def check():\n", 1))
        git("commit", "-q", "-am", "the helper by hand", cwd=project)
        git("checkout", "-q", "-b", "adds-the-helper", cwd=self.template)
        template_modules = self.template / "scripts" / "modules.py"
        template_modules.write_text(template_modules.read_text().replace(
            "def check_resources(names):\n", helper + "def check_resources(names):\n", 1))
        git("commit", "-q", "-am", "the helper", cwd=self.template)
        after = git("rev-parse", "HEAD", cwd=self.template)
        git("checkout", "-q", "main", cwd=self.template)

        result = self.template_py("update", str(project), "--to", after)

        self.assertNotEqual(result.returncode, 0, result.stdout)
        duplicates = result.stdout.split("DUPLICATES:", 1)[-1].split("\n\n", 1)[0]
        self.assertIn("scripts/modules.py: def module_label(name):", duplicates)
        self.assertIn('scripts/modules.py: return f"//Sources/{name}"', duplicates)
        self.assertEqual(modules.read_text().count("def module_label(name):"), 2)

    def test_update_reports_an_added_swift_file_declaring_a_type_the_module_already_declares(self):
        # The project ported a type by hand to the bottom of a file; the template later moves that
        # type into a file of its own and changes the original file too.
        project = self.project("redeclared", {}, "--library")
        ported = "\n/// Ported by hand.\npublic struct Salutation: Sendable {}\n"
        greeting = project / "Sources" / "Greetings" / "Greeting.swift"
        greeting.write_text(greeting.read_text() + ported)
        git("commit", "-q", "-am", "port Salutation", cwd=project)
        git("checkout", "-q", "-b", "moves-salutation", cwd=self.template)
        template_greeting = self.template / "Sources" / "Greetings" / "Greeting.swift"
        template_greeting.write_text("// A note at the top.\n" + template_greeting.read_text())
        (self.template / "Sources" / "Greetings" / "Salutation.swift").write_text(
            "/// A salutation.\n@frozen\npublic struct Salutation: Sendable {}\n")
        (self.template / "Sources" / "Greetings" / "Valediction.swift").write_text(
            "/// A valediction.\npublic enum Valediction {}\n\nextension Salutation {}\n")
        git("add", "-A", cwd=self.template)
        git("commit", "-q", "-m", "Salutation and Valediction in files of their own", cwd=self.template)
        after = git("rev-parse", "HEAD", cwd=self.template)
        git("checkout", "-q", "main", cwd=self.template)

        result = self.template_py("update", str(project), "--to", after)

        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("CONFLICTS", result.stdout)
        self.assertIn("Greeting.swift", result.stdout.split("Merged cleanly:", 1)[-1].split("\n\n", 1)[0])
        duplicates = result.stdout.split("DUPLICATES:", 1)[-1].split("\n\n", 1)[0].split("Kept:", 1)[0]
        self.assertIn("Sources/Greetings/Salutation.swift: Salutation (also declared in Sources/Greetings/Greeting.swift)",
                      duplicates)
        self.assertNotIn("Valediction", duplicates)
        self.assertTrue((project / "Sources" / "Greetings" / "Valediction.swift").is_file())

    def test_update_reports_the_hooks_a_project_without_claude_settings_misses_and_adds_no_file(self):
        # An adopted project never had .claude/settings.json; to merge() that looks like a deletion.
        project = self.project("no-settings", {}, "--library")
        git("rm", "-q", ".claude/settings.json", cwd=project)
        git("commit", "-q", "-m", "no Claude settings", cwd=project)
        git("checkout", "-q", "-b", "changes-settings", cwd=self.template)
        settings_path = self.template / ".claude" / "settings.json"
        settings = json.loads(settings_path.read_text())
        settings["permissions"]["allow"].append("Bash(git show *)")
        settings_path.write_text(json.dumps(settings, indent=2) + "\n")
        git("commit", "-q", "-am", "one more permission", cwd=self.template)
        after = git("rev-parse", "HEAD", cwd=self.template)
        git("checkout", "-q", "main", cwd=self.template)
        expected = (f".claude/settings.json (this project has none, so the template's hooks aren't installed: "
                    f"SessionStart, PreToolUse; copy its \"hooks\" key from "
                    f"`git -C {self.template.resolve()} show {after[:12]}:.claude/settings.json`)")

        result = self.template_py("update", str(project), "--to", after)

        self.assertEqual(result.returncode, 0, result.stdout)
        skipped = result.stdout.split("Skipped:", 1)[-1].split("\n\n", 1)[0]
        self.assertIn(expected, skipped)
        self.assertNotIn("this project removed it", skipped)
        self.assertFalse((project / ".claude" / "settings.json").exists())

    def test_update_skips_a_claude_settings_file_without_hooks_the_project_removed_and_says_so(self):
        project = self.project("no-hooks", {}, "--library")
        git("rm", "-q", ".claude/settings.json", cwd=project)
        git("commit", "-q", "-m", "no Claude settings", cwd=project)
        git("checkout", "-q", "-b", "drops-hooks", cwd=self.template)
        settings_path = self.template / ".claude" / "settings.json"
        settings = json.loads(settings_path.read_text())
        del settings["hooks"]
        settings_path.write_text(json.dumps(settings, indent=2) + "\n")
        git("commit", "-q", "-am", "no hooks", cwd=self.template)
        after = git("rev-parse", "HEAD", cwd=self.template)
        git("checkout", "-q", "main", cwd=self.template)
        expected = ".claude/settings.json (the template changed it; this project removed it)"

        result = self.template_py("update", str(project), "--to", after)

        self.assertEqual(result.returncode, 0, result.stdout)
        skipped = result.stdout.split("Skipped:", 1)[-1].split("\n\n", 1)[0]
        self.assertIn(expected, skipped)
        self.assertNotIn("hooks aren't installed", result.stdout)
        self.assertFalse((project / ".claude" / "settings.json").exists())

    def test_update_reports_a_table_the_project_already_defines_and_never_leaves_the_empty_one_in_effect(self):
        # The template before it had MACROS: the stock file without its assignment.
        modules = self.template / "scripts" / "modules.py"
        stock = modules.read_text()
        git("checkout", "-q", "-b", "before-macros", cwd=self.template)
        modules.write_text(stock.replace("MACROS = []\n", "", 1))
        git("commit", "-q", "-am", "before MACROS", cwd=self.template)
        before = git("rev-parse", "HEAD", cwd=self.template)
        result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--library", NAME,
                     str(self.scratch / "own-macros"), cwd=self.scratch)
        git("checkout", "-q", "main", cwd=self.template)
        self.assertEqual(result.returncode, 0, result.stderr)
        # A project that defined the table itself, far from where the template later puts it.
        project = self.scratch / "own-macros"
        (project / ".template.json").write_text(json.dumps({"commit": before, "name": NAME, "type": "library"}) + "\n")
        own_row = 'MACROS = [("DemoMacrosPlugin", "Macros", "Expands #demo.", [])]\n'
        project_modules = project / "scripts" / "modules.py"
        text = project_modules.read_text()
        project_modules.write_text(text.replace("\ndef main():", f"\n{own_row}\n\ndef main():", 1))
        git("init", "-q", "-b", "main", cwd=project)
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "project", cwd=project)
        generated = (project / "tools" / "macros.bzl").read_bytes()

        result = self.template_py("update", str(project), "--to", self.commit)

        self.assertNotEqual(result.returncode, 0, result.stdout)
        conflicts = result.stdout.split("CONFLICTS:", 1)[-1].split("\n\n", 1)[0]
        self.assertIn("scripts/modules.py (a table or function is defined twice", conflicts)
        self.assertIn(own_row, project_modules.read_text())
        actual = run(sys.executable, "scripts/modules.py", cwd=project)
        self.assertNotEqual(actual.returncode, 0)
        self.assertIn("defines MACROS more than once", actual.stderr)
        self.assertEqual((project / "tools" / "macros.bzl").read_bytes(), generated)

    def test_update_keeps_the_projects_rows_where_the_template_adds_the_same_table_empty_in_the_same_place(self):
        # The template before it had MACROS: the stock file without its assignment.
        modules = self.template / "scripts" / "modules.py"
        stock = modules.read_text()
        git("checkout", "-q", "-b", "before-macros-in-place", cwd=self.template)
        modules.write_text(stock.replace("MACROS = []\n", "", 1))
        git("commit", "-q", "-am", "before MACROS", cwd=self.template)
        before = git("rev-parse", "HEAD", cwd=self.template)
        result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--library", NAME,
                     str(self.scratch / "ported-macros"), cwd=self.scratch)
        git("checkout", "-q", "main", cwd=self.template)
        self.assertEqual(result.returncode, 0, result.stderr)
        # A project that ported the table where the template later puts it, with a row of its own.
        project = self.scratch / "ported-macros"
        (project / ".template.json").write_text(json.dumps({"commit": before, "name": NAME, "type": "library"}) + "\n")
        project_modules = project / "scripts" / "modules.py"
        current = self.scratch / "ported-macros-current"
        result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--library", NAME, str(current),
                     cwd=self.scratch)
        self.assertEqual(result.returncode, 0, result.stderr)
        own_row = 'MACROS = [("DemoMacrosPlugin", "Macros", "Expands #demo.", [])]\n'
        expected = (current / "scripts" / "modules.py").read_text().replace("MACROS = []\n", own_row, 1)
        project_modules.write_text(expected)
        git("init", "-q", "-b", "main", cwd=project)
        git("add", "-A", cwd=project)
        git("commit", "-q", "-m", "project", cwd=project)

        result = self.template_py("update", str(project), "--to", self.commit)

        self.assertNotIn("CONFLICTS:", result.stdout)
        self.assertIn("scripts/modules.py: MACROS (this project's rows, over the template's new empty table)", result.stdout)
        actual = project_modules.read_text()
        self.assertEqual(actual, expected)

    def test_bootstrap_leaves_out_what_git_ignores_in_the_template_and_keeps_untracked_files(self):
        # Another tool's state, ignored only by this checkout's own exclude file: a nested template
        # copy whose BUILD.bazel files would become packages of the project.
        exclude = self.template / ".git" / "info" / "exclude"
        stock_exclude = exclude.read_text()
        exclude.write_text(stock_exclude + ".delta/\n")
        nested = self.template / ".delta" / "worktrees" / "f5" / "ProjectTemplate" / "Benchmarks"
        nested.mkdir(parents=True)
        (nested / "BUILD.bazel").write_text('load("//tools:benchmarks.bzl", "benchmarks")\n')
        untracked = self.template / "Untracked.md"
        untracked.write_text("Not yet added.\n")
        # The checkout this copy came from may hold a board already.
        board = self.template / ".kanban" / "template-test-board.json"
        board.parent.mkdir(exist_ok=True)
        board.write_text("{}\n")

        def restore():
            exclude.write_text(stock_exclude)
            shutil.rmtree(self.template / ".delta")
            untracked.unlink()
            board.unlink()
        self.addCleanup(restore)
        directory = self.scratch / "ignored-library"

        result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--library", NAME,
                     str(directory), cwd=self.scratch)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((directory / ".delta").exists())
        self.assertEqual((directory / "Untracked.md").read_text(), "Not yet added.\n")
        for left_out in ("bootstrap.sh", "template.py", "template_test.py", "templates", "ci-image", ".kanban"):
            self.assertFalse((directory / left_out).exists(), left_out)

    def test_bootstrap_leaves_out_what_git_ignores_in_a_type_directory(self):
        exclude = self.template / ".git" / "info" / "exclude"
        stock_exclude = exclude.read_text()
        exclude.write_text(stock_exclude + ".delta/\n")
        nested = self.template / "templates" / "server" / ".delta" / "clone"
        nested.mkdir(parents=True)
        (nested / "BUILD.bazel").write_text("\n")

        def restore():
            exclude.write_text(stock_exclude)
            shutil.rmtree(self.template / "templates" / "server" / ".delta")
        self.addCleanup(restore)
        directory = self.scratch / "ignored-server"

        result = run("bash", str(self.template / "bootstrap.sh"), "--render-only", "--server", "--ci", NAME,
                     str(directory), cwd=self.scratch)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((directory / ".delta").exists())
        self.assertTrue((directory / "Sources" / "App" / "Routes.swift").is_file())


class BuildingBlocksTests(unittest.TestCase):
    """scripts/building_blocks.py against a stand-in gh that answers its GraphQL query in two pages."""

    LIBRARY_README = ("# Lib\n\n[![CI](https://example.com/badge.svg)](https://example.com)\n\n"
                      "Lib is a library for **testing** discovery, with [a link](https://example.com) in it. "
                      "It has a second sentence.\n\n## Installation\n")
    SECRET_README = ("> [!warning]\n> Secret is a work in progress. Don't depend on it yet.\n\n"
                     "Documentation:\n- One\n- Two\n\nSecret keeps its secrets in a library of its own making.\n")

    @staticmethod
    def node(name, *, stamp=None, readme=None, products=(), package=None, tag="0.0.1", visibility="PUBLIC",
             archived=False, description=None):
        blob = lambda content: None if content is None else {"text": content}  # noqa: E731
        manifest = None if not products else (f'let package = Package(\n    name: "{package or name}",\n'
                                               + "".join(f'    .library(name: "{p}", targets: []),\n' for p in products))
        return {"name": name, "url": f"https://github.com/Tyler-Keith-Thompson/{name}", "description": description,
                "visibility": visibility, "isArchived": archived,
                "stamp": blob(None if stamp is None else json.dumps({"type": stamp})), "readme": blob(readme),
                "manifest": blob(manifest), "refs": {"nodes": [{"name": tag}] if tag else []}}

    def run_script(self, *arguments, gh="pages", cache=None, cache_age_hours=0, cache_mode=None,
                   cache_root_mode=None):
        """The template's scripts/building_blocks.py run with a stand-in gh ("pages", "fails" or None)
        first on the PATH and the cache in a directory of its own, holding `cache` when given. The cache
        file takes `cache_mode` and the cache root `cache_root_mode` when given. Returns the result, the
        cache's text afterwards (None when absent or unreadable) and the gh call log."""
        directory = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory)
        first = [
            self.node("Lib", stamp="library", readme=self.LIBRARY_README, tag="1.2.0", products=["LibCore", "Lib"]),
            self.node("ZedApp", stamp="app", readme="An app with a package and a release, stamped as one.", products=["Zed"]),
            self.node("Game", stamp="library", readme="A stamped library with no release tag at all.", products=["Game"], tag=None),
            self.node("Template", readme="A package named after a placeholder, not the repository.",
                      products=["Greetings"], package="ProjectName"),
            self.node("Old", stamp="library", archived=True, readme="An archived library.", products=["Old"]),
            self.node("Notes", readme="A repository with no Package.swift at all, though it has releases."),
            self.node("Unstamped", description="A library made before the template stamped projects.",
                      products=["Unstamped"], tag="v1.0.25"),
        ]
        second = [self.node("Secret", stamp="library", readme=self.SECRET_README, tag="v0.3.1", visibility="PRIVATE",
                            products=[f"S{n}" for n in range(6)], package="Secret")]
        pages = directory / "pages"
        pages.mkdir()
        for name, nodes, more in (("first", first, True), ("second", second, False)):
            info = {"hasNextPage": more, "endCursor": "CURSOR" if more else None}
            (pages / f"{name}.json").write_text(json.dumps(
                {"data": {"repositoryOwner": {"repositories": {"pageInfo": info, "nodes": nodes}}}}))
        bin_directory, log = directory / "bin", directory / "gh.log"
        bin_directory.mkdir()
        if gh:
            body = ("echo 'HTTP 401: Bad credentials' >&2; exit 1\n" if gh == "fails" else
                    f"case \"$*\" in *after=CURSOR*) cat '{pages}/second.json' ;; *) cat '{pages}/first.json' ;; esac\n")
            (bin_directory / "gh").write_text(f"#!/bin/bash\necho called >> '{log}'\n" + body)
            (bin_directory / "gh").chmod(0o755)
        cached = directory / "cache" / "building-blocks" / "Tyler-Keith-Thompson.txt"
        if cache is not None:
            cached.parent.mkdir(parents=True)
            cached.write_text(cache)
            then = time.time() - cache_age_hours * 3600
            os.utime(cached, (then, then))
        (directory / "cache").mkdir(exist_ok=True)
        for path, mode in ((cached, cache_mode), (directory / "cache", cache_root_mode)):
            if mode is not None:
                path.chmod(mode)
                self.addCleanup(path.chmod, 0o700)
        result = subprocess.run([sys.executable, str(TEMPLATE / "scripts" / "building_blocks.py"), *arguments],
                                capture_output=True, text=True,
                                env={**os.environ, "PATH": f"{bin_directory}:/usr/bin:/bin",
                                     "XDG_CACHE_HOME": str(directory / "cache")})
        readable = cached.is_file() and os.access(cached, os.R_OK)
        return result, cached.read_text() if readable else None, log.read_text() if log.is_file() else ""

    def test_the_list_holds_released_stamped_or_unstamped_libraries_named_after_their_repository(self):
        expected = (
            "- Lib (https://github.com/Tyler-Keith-Thompson/Lib; 1.x): Lib is a library for testing discovery, "
            "with a link in it. Products: lib/Lib, lib/LibCore.\n"
            "- Secret (https://github.com/Tyler-Keith-Thompson/Secret; 0.x, private, work in progress): Secret keeps "
            "its secrets in a library of its own making. Products: secret/S0, secret/S1, secret/S2, secret/S3 and 2 more.\n"
            "- Unstamped (https://github.com/Tyler-Keith-Thompson/Unstamped; 1.x): A library made before the template "
            "stamped projects. Products: unstamped/Unstamped.\n")

        result, cache, log = self.run_script()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("The owner's own libraries, found on GitHub"), result.stdout)
        self.assertTrue(result.stdout.endswith(expected), result.stdout)
        self.assertEqual(log, "called\ncalled\n")
        self.assertIsNone(cache)

    def test_the_hook_asks_github_and_caches_the_answer_when_there_is_no_cache(self):
        result, cache, log = self.run_script("--hook")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("- Unstamped (", result.stdout)
        self.assertEqual(cache, result.stdout)
        self.assertEqual(log, "called\ncalled\n")

    def test_the_hook_prints_a_fresh_cache_without_asking_github(self):
        expected = "cached list\n"

        result, cache, log = self.run_script("--hook", cache=expected, cache_age_hours=1)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, expected)
        self.assertEqual(log, "")

    def test_the_hook_refreshes_a_stale_cache(self):
        result, cache, log = self.run_script("--hook", cache="old list\n", cache_age_hours=7)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("- Lib (", result.stdout)
        self.assertEqual(cache, result.stdout)
        self.assertEqual(log, "called\ncalled\n")

    def test_the_hook_falls_back_to_a_stale_cache_or_nothing_and_never_fails_the_session(self):
        cases = {"gh fails, stale cache": ("fails", "old list\n"), "no gh, stale cache": (None, "old list\n"),
                 "gh fails, no cache": ("fails", None), "no gh, no cache": (None, None)}
        expected = {"gh fails, stale cache": (0, "old list\n", ""), "no gh, stale cache": (0, "old list\n", ""),
                    "gh fails, no cache": (0, "", ""), "no gh, no cache": (0, "", "")}
        actual = {}

        for label, (gh, cache) in cases.items():
            result, _, _ = self.run_script("--hook", gh=gh, cache=cache, cache_age_hours=7)
            actual[label] = (result.returncode, result.stdout, result.stderr)

        self.assertEqual(actual, expected)

    def test_the_hook_prints_what_github_answered_when_the_cache_directory_is_unwritable(self):
        result, cache, log = self.run_script("--hook", cache_root_mode=0o500)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertIn("- Lib (", result.stdout)
        self.assertIsNone(cache)
        self.assertEqual(log, "called\ncalled\n")

    def test_the_hook_treats_an_unreadable_cache_as_missing(self):
        cases = {"fresh cache, gh answers": "pages", "fresh cache, gh fails": "fails"}
        expected = {"fresh cache, gh answers": (0, True, "", "called\ncalled\n"),
                    "fresh cache, gh fails": (0, "", "", "called\n")}
        actual = {}

        for label, gh in cases.items():
            result, _, log = self.run_script("--hook", gh=gh, cache="cached list\n", cache_age_hours=1,
                                             cache_mode=0o000)
            listed = "- Lib (" in result.stdout if gh == "pages" else result.stdout
            actual[label] = (result.returncode, listed, result.stderr, log)

        self.assertEqual(actual, expected)

    def test_without_the_hook_a_failing_gh_exits_1_and_says_why(self):
        result, _, _ = self.run_script(gh="fails")

        self.assertEqual(result.returncode, 1)
        self.assertIn("HTTP 401: Bad credentials", result.stderr)

    def test_settings_run_the_script_as_a_session_start_hook(self):
        expected = 'python3 "$CLAUDE_PROJECT_DIR"/scripts/building_blocks.py --hook'

        settings = json.loads((TEMPLATE / ".claude" / "settings.json").read_text())

        actual = [hook["command"] for entry in settings["hooks"]["SessionStart"] for hook in entry["hooks"]]
        self.assertEqual(actual, [expected])


if __name__ == "__main__":
    unittest.main()
