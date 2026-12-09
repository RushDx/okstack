"""skills/okmod/scripts/affected_tests.py 시험.

실행: python3 -m unittest discover -s tests/okmod
E2E 시험은 cmake, ctest, ninja, c++, git 이 모두 있을 때만 돈다.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "okmod" / "scripts" / "affected_tests.py"

_spec = importlib.util.spec_from_file_location("affected_tests", SCRIPT)
at = importlib.util.module_from_spec(_spec)
sys.modules["affected_tests"] = at
_spec.loader.exec_module(at)


def entry(name, inputs, runnable=True, labels=()):
    return at.Entry(name, tuple(labels), frozenset(inputs), "" if runnable else ",".join(labels) or "제외")


class GlobTest(unittest.TestCase):
    def match(self, pattern, path):
        return at.glob_to_regex(pattern).fullmatch(path) is not None

    def test_double_star_slash_matches_zero_or_more_directories(self):
        self.assertTrue(self.match("**/CMakeLists.txt", "CMakeLists.txt"))
        self.assertTrue(self.match("**/CMakeLists.txt", "a/b/CMakeLists.txt"))
        self.assertFalse(self.match("**/CMakeLists.txt", "a/xCMakeLists.txt"))

    def test_trailing_double_star_matches_everything_below(self):
        self.assertTrue(self.match("docs/**", "docs/a/b.md"))
        self.assertFalse(self.match("docs/**", "apps/docs/a.md"))

    def test_single_star_does_not_cross_directories(self):
        self.assertTrue(self.match("apps/*/docker/**", "apps/x/docker/Dockerfile"))
        self.assertFalse(self.match("apps/*/docker/**", "apps/x/y/docker/Dockerfile"))

    def test_regex_characters_are_literal(self):
        self.assertTrue(self.match("a+b.txt", "a+b.txt"))
        self.assertFalse(self.match("a+b.txt", "aab.txt"))
        self.assertFalse(self.match("a.txt", "abtxt"))


class ClassifyTest(unittest.TestCase):
    rules = at.Rules.build(at.DEFAULT_FULL, at.DEFAULT_NONE + ("tools/**",))
    entries = [
        entry("Alpha", {"src/a.cpp", "src/a.h"}),
        entry("Beta", {"src/b.cpp", "src/a.h", "tools/run.py"}),
        entry("Slow", {"src/a.h"}, runnable=False, labels=("slow",)),
        entry("Focus", {"src/a.h"}, runnable=False, labels=("focused",)),
    ]
    graph = frozenset({"src/a.cpp", "src/a.h", "src/b.cpp", "app/main.cpp"})

    def classify(self, *changed):
        return at.classify(list(changed), self.entries, self.rules, self.graph)

    def test_header_selects_runnable_entries_and_reports_excluded(self):
        result = self.classify("src/a.h")
        self.assertEqual(result.verdict, "partial")
        self.assertEqual(result.run, ["Alpha", "Beta"])
        self.assertEqual(result.excluded_groups, {"focused": ["Focus"], "slow": ["Slow"]})

    def test_full_rule_wins_over_everything(self):
        result = self.classify("src/a.h", "CMakeLists.txt")
        self.assertEqual(result.verdict, "full")
        self.assertEqual(result.decisions[1].kind, "full")

    def test_full_verdict_reports_every_label_excluded_entry(self):
        result = self.classify("CMakeLists.txt")
        self.assertEqual(result.run, [])
        self.assertEqual(result.excluded_groups, {"focused": ["Focus"], "slow": ["Slow"]})

    def test_test_input_wins_over_none_rule(self):
        result = self.classify("tools/run.py")
        self.assertEqual(result.run, ["Beta"])

    def test_none_rule(self):
        result = self.classify("docs/x.md", "tools/other.py")
        self.assertEqual(result.verdict, "none")
        self.assertEqual(result.run, [])

    def test_cxx_file_only_in_build_graph_has_no_test_impact(self):
        result = self.classify("app/main.cpp")
        self.assertEqual(result.verdict, "none")
        self.assertIn("빌드 입력", result.decisions[0].reason)

    def test_unknown_file_means_full(self):
        for path in ("data/sample.bin", "app/new.cpp"):
            with self.subTest(path=path):
                self.assertEqual(self.classify(path).verdict, "full")

    def test_only_excluded_entries_hit_means_nothing_to_run(self):
        rules = at.Rules.build((), ())
        result = at.classify(["x.h"], [entry("Slow", {"x.h"}, runnable=False)], rules, frozenset())
        self.assertEqual(result.verdict, "none")
        self.assertEqual(result.excluded_groups, {"제외": ["Slow"]})


class HelpersTest(unittest.TestCase):
    def test_exclusion_follows_ctest_label_semantics(self):
        exclude = at.re.compile("^(slow|focused)$")
        self.assertEqual(at.exclusion((), exclude, None), "")
        self.assertEqual(at.exclusion(("integration",), exclude, None), "")
        self.assertEqual(at.exclusion(("integration", "slow"), exclude, None), "slow")
        self.assertEqual(at.exclusion(("x",), None, at.re.compile("^unit$")), "포함 라벨 없음")

    def test_name_regex_escapes_metacharacters(self):
        self.assertEqual(at.name_regex(["A", "b.c+"]), r"^(A|b\.c\+)$")

    def test_js_imports_follow_relative_specifiers_recursively(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory).resolve()
            files = {
                "tests/run.mjs": 'import { a } from "./lib.mjs";\nimport "node:fs";\n',
                "tests/lib.mjs": 'import {\n  b,\n} from "../deploy/db.mjs";\nconst c = require("./c");\n',
                "tests/c.js": "module.exports = 1;\n",
                "deploy/db.mjs": 'export const b = await import("./inner.mjs");\n',
                "deploy/inner.mjs": "export {};\n",
            }
            for name, content in files.items():
                (source / name).parent.mkdir(parents=True, exist_ok=True)
                (source / name).write_text(content, encoding="utf-8")
            found = at.js_imports(str(source / "tests/run.mjs"), source, set())
            self.assertEqual(
                {Path(f).relative_to(source).as_posix() for f in found},
                {"tests/lib.mjs", "tests/c.js", "deploy/db.mjs", "deploy/inner.mjs"},
            )


class PresetTest(unittest.TestCase):
    def write_presets(self, directory, data):
        (Path(directory) / "CMakePresets.json").write_text(json.dumps(data), encoding="utf-8")

    def test_resolves_inherited_binary_dir_and_label_filter(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            self.write_presets(
                source,
                {
                    "version": 6,
                    "configurePresets": [
                        {"name": "base", "hidden": True, "binaryDir": "${sourceDir}/build/${presetName}"},
                        {"name": "dev", "inherits": "base"},
                    ],
                    "testPresets": [
                        {"name": "default", "hidden": True, "filter": {"exclude": {"label": "^slow$"}}},
                        {"name": "dev", "inherits": ["default"], "configurePreset": "dev"},
                    ],
                },
            )
            target = at.resolve_target(source, "dev", None)
            self.assertEqual(target.build_dir, (source / "build" / "dev").resolve())
            self.assertEqual(target.exclude.pattern, "^slow$")
            self.assertIsNone(target.include)

    def test_preset_and_build_dir_are_exclusive(self):
        with self.assertRaises(at.UsageError):
            at.resolve_target(Path("/repo"), "dev", "/repo/out")
        with self.assertRaises(at.UsageError):
            at.resolve_target(Path("/repo"), None, None)
        target = at.resolve_target(Path("/repo"), None, "/repo/out")
        self.assertIsNone(target.preset)
        self.assertIsNone(target.exclude)

    def test_included_preset_files_are_read(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / "cmake").mkdir()
            (source / "cmake" / "base.json").write_text(
                json.dumps({"configurePresets": [{"name": "base", "binaryDir": "${sourceDir}/out"}]}),
                encoding="utf-8",
            )
            self.write_presets(
                source,
                {
                    "include": ["cmake/base.json"],
                    "configurePresets": [{"name": "dev", "inherits": "base"}],
                    "testPresets": [{"name": "dev", "configurePreset": "dev"}],
                },
            )
            self.assertEqual(at.resolve_target(source, "dev", None).build_dir, (source / "out").resolve())

    def test_env_macro_and_unknown_macro(self):
        os.environ["AFFECTED_TESTS_DIR"] = "env-out"
        self.addCleanup(os.environ.pop, "AFFECTED_TESTS_DIR")
        source = Path("/repo")
        self.assertEqual(at.expand_macros("$env{AFFECTED_TESTS_DIR}/x", source, "p"), "env-out/x")
        with self.assertRaises(at.UsageError):
            at.expand_macros("${generator}", source, "p")

    def test_inheritance_cycle_is_an_error(self):
        presets = {"a": {"name": "a", "inherits": "b"}, "b": {"name": "b", "inherits": "a"}}
        with self.assertRaises(at.UsageError):
            at.preset_value(presets, "a", ("binaryDir",))


class RulesFileTest(unittest.TestCase):
    def test_config_rules_extend_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            (source / ".okmod").mkdir()
            (source / ".okmod" / "affected-tests.json").write_text('{"none": ["deploy/**"]}', encoding="utf-8")
            rules = at.load_rules(source, None)
            self.assertEqual(at.Rules.first_match(rules.none, "deploy/x.sh"), "deploy/**")
            self.assertEqual(at.Rules.first_match(rules.none, "docs/a.md"), "**/*.md")

    def test_wrapper_is_split_like_a_shell(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "rules.json"
            config.write_text('{"wrapper": "scripts/limit.sh --slice \\"a b\\""}', encoding="utf-8")
            self.assertEqual(at.load_rules(Path(directory), str(config)).wrapper, ("scripts/limit.sh", "--slice", "a b"))

    def test_unknown_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "rules.json"
            config.write_text('{"skip": []}', encoding="utf-8")
            with self.assertRaises(at.UsageError):
                at.load_rules(Path(directory), str(config))


TOOLS = ("cmake", "ctest", "ninja", "c++", "git")


@unittest.skipUnless(all(shutil.which(t) for t in TOOLS), f"E2E 에는 {', '.join(TOOLS)} 가 필요합니다")
class EndToEndTest(unittest.TestCase):
    """작은 CMake 프로젝트를 만들어 실제 ninja 그래프로 판정한다."""

    FILES = {
        "CMakeLists.txt": """
            cmake_minimum_required(VERSION 3.20)
            project(demo CXX)
            enable_testing()
            add_library(alpha STATIC alpha/alpha.cpp)
            target_include_directories(alpha PUBLIC alpha)
            add_library(beta STATIC beta/beta.cpp)
            target_include_directories(beta PUBLIC beta common)
            add_executable(alpha_test tests/alpha_test.cpp)
            target_link_libraries(alpha_test alpha)
            add_executable(beta_test tests/beta_test.cpp)
            target_link_libraries(beta_test beta)
            add_executable(both_test tests/both_test.cpp)
            target_link_libraries(both_test alpha beta)
            add_executable(app app/main.cpp)
            target_link_libraries(app alpha)
            add_test(NAME AlphaTest COMMAND alpha_test)
            add_test(NAME BetaTest COMMAND beta_test)
            add_test(NAME BothSlowTest COMMAND both_test)
            set_tests_properties(BothSlowTest PROPERTIES LABELS slow)
            add_test(NAME ScriptTest COMMAND ${CMAKE_COMMAND} -E cat ${CMAKE_SOURCE_DIR}/tools/check.txt)
            add_test(NAME RelativeTest COMMAND ${CMAKE_COMMAND} -E cat notes.md
                     WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}/fixtures)
            """,
        "CMakePresets.json": json.dumps(
            {
                "version": 6,
                "configurePresets": [
                    {"name": "dev", "generator": "Ninja", "binaryDir": "${sourceDir}/build/${presetName}"}
                ],
                "testPresets": [
                    {"name": "dev", "configurePreset": "dev", "filter": {"exclude": {"label": "^slow$"}}}
                ],
            }
        ),
        "common/shared.h": "inline int shared() { return 1; }\n",
        "alpha/alpha.h": "int alpha();\n",
        "alpha/alpha.cpp": '#include "alpha.h"\nint alpha() { return 1; }\n',
        "beta/beta.h": '#include "shared.h"\nint beta();\n',
        "beta/beta.cpp": '#include "beta.h"\nint beta() { return shared(); }\n',
        "tests/alpha_test.cpp": '#include "alpha.h"\nint main() { return alpha() == 1 ? 0 : 1; }\n',
        "tests/beta_test.cpp": '#include "beta.h"\nint main() { return beta() == 1 ? 0 : 1; }\n',
        "tests/both_test.cpp": '#include "alpha.h"\n#include "beta.h"\nint main() { return alpha() - beta(); }\n',
        "app/app_only.h": "inline int app_only() { return 0; }\n",
        "app/main.cpp": '#include "alpha.h"\n#include "app_only.h"\nint main() { return app_only(); }\n',
        "tools/check.txt": "ok\n",
        "fixtures/notes.md": "# fixture\n",
        "data/sample.txt": "sample\n",
        "README.md": "# demo\n",
    }

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="affected-tests-e2e-")
        cls.source = Path(cls._tmp.name).resolve()
        for name, content in cls.FILES.items():
            path = cls.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")
        (cls.source / ".gitignore").write_text("build/\n", encoding="utf-8")
        cls.git("init", "-q")
        cls.git("add", "-A")
        cls.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "init")
        cls.sh("cmake", "--preset", "dev")
        cls.build()

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @classmethod
    def sh(cls, *command):
        subprocess.run(command, cwd=cls.source, check=True, capture_output=True, text=True)

    @classmethod
    def git(cls, *args):
        cls.sh("git", *args)

    @classmethod
    def build(cls):
        cls.sh("cmake", "--build", "build/dev")

    def tearDown(self):
        self.git("checkout", "-q", "--", ".")
        self.git("clean", "-qfd", "-e", "build/")
        self.build()

    def tool(self, *extra):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--base", "HEAD", "--preset", "dev", *extra],
            cwd=self.source,
            capture_output=True,
            text=True,
        )

    def judge(self, change, build=True):
        path = self.source / change
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write("// changed\n" if path.suffix in (".h", ".cpp") else "# changed\n")
        if build:
            self.build()
        result = self.tool("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_shared_header_selects_only_dependent_tests(self):
        report = self.judge("common/shared.h")
        self.assertEqual(report["verdict"], "partial")
        self.assertEqual(report["run"], ["BetaTest"])
        self.assertEqual(report["excluded_groups"], {"slow": ["BothSlowTest"]})
        self.assertEqual(
            report["excluded_commands"]["slow"],
            ["ctest", "--test-dir", str(self.source / "build" / "dev"), "-R", "^(BothSlowTest)$"],
        )
        self.assertEqual(report["command"], ["ctest", "--preset", "dev", "-R", "^(BetaTest)$"])

    def test_script_argument_selects_script_test(self):
        self.assertEqual(self.judge("tools/check.txt")["run"], ["ScriptTest"])

    def test_relative_argument_resolves_against_working_directory(self):
        # notes.md 는 none 규칙(**/*.md)에도 맞지만 시험 입력이 우선한다.
        self.assertEqual(self.judge("fixtures/notes.md")["run"], ["RelativeTest"])

    def test_deleted_input_still_selects_its_test(self):
        (self.source / "fixtures" / "notes.md").unlink()
        result = self.tool("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["run"], ["RelativeTest"])

    def test_cmake_lists_means_full(self):
        report = self.judge("CMakeLists.txt")
        self.assertEqual(report["verdict"], "full")
        self.assertEqual(report["command"], ["ctest", "--preset", "dev"])

    def test_markdown_has_no_impact(self):
        self.assertEqual(self.judge("README.md")["verdict"], "none")

    def test_header_used_only_by_non_test_binary_has_no_impact(self):
        report = self.judge("app/app_only.h")
        self.assertEqual(report["verdict"], "none")

    def test_runtime_data_and_untracked_files_mean_full(self):
        for path in ("data/sample.txt", "data/new.txt"):
            with self.subTest(path=path):
                self.assertEqual(self.judge(path)["verdict"], "full")

    def test_stale_build_is_rejected(self):
        (self.source / "alpha" / "alpha.cpp").write_text(
            '#include "alpha.h"\nint alpha() { return 1 + 0; }\n', encoding="utf-8"
        )
        result = self.tool()
        self.assertEqual(result.returncode, 2)
        self.assertIn("빌드가 작업 트리보다 오래됐습니다", result.stderr)

    def test_stale_configure_is_rejected(self):
        with (self.source / "CMakeLists.txt").open("a", encoding="utf-8") as f:
            f.write("add_test(NAME NewTest COMMAND alpha_test)\n")
        result = self.tool()
        self.assertEqual(result.returncode, 2)
        self.assertIn("CMake 구성이 오래됐습니다", result.stderr)

    def test_preset_and_build_dir_together_are_rejected(self):
        result = self.tool("--build-dir", "build/dev")
        self.assertEqual(result.returncode, 2)
        self.assertIn("하나만 지정하세요", result.stderr)

    def test_run_executes_selected_tests_through_wrapper(self):
        report = self.judge("alpha/alpha.h")
        self.assertEqual(report["run"], ["AlphaTest"])
        result = self.tool("--run", "--wrapper", "env")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("실행: env ctest --preset dev", result.stdout)
        executed = set(re.findall(r"Test\s+#\d+: (\S+)", result.stdout))
        self.assertEqual(executed, {"AlphaTest"})

    def test_missing_base_is_a_usage_error(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--base", "no-such-rev", "--preset", "dev"],
            cwd=self.source,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("기준 커밋을 찾을 수 없습니다", result.stderr)


if __name__ == "__main__":
    unittest.main()
