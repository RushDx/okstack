#!/usr/bin/env python3
"""affected_tests.py 의 의미 비교와 판정 시험. 실행: python3 -m unittest test_affected_tests.py"""

import unittest

import affected_tests as at

BASE = """\
# 시간 제한 설명
add_test(NAME Foo COMMAND foo --flag)
set_tests_properties(Foo PROPERTIES TIMEOUT 30 LABELS "unit;app")
"""


def same(old: str, new: str, path: str = "tests/CMakeLists.txt") -> bool:
    return at.unchanged_meaning(path, old, new) is not None


class CMakeMeaningTest(unittest.TestCase):
    def test_comment_and_layout_changes_keep_meaning(self):
        variants = [
            BASE.replace("# 시간 제한 설명", "# 다른 설명\n# 두 줄"),
            BASE.replace("# 시간 제한 설명\n", ""),
            BASE.replace("--flag)", "--flag) # 끝 주석"),
            BASE.replace("add_test(", "  add_test (  "),
            BASE.replace("COMMAND foo", "\n    COMMAND\n    foo"),
            BASE.replace("# 시간 제한 설명", "#[[ 여러 줄\n주석 ]]"),
            BASE.replace("# 시간 제한 설명", "#[==[ ]] 안의 ]] 도 주석 ]==]"),
            BASE + "\n\n",
            BASE.replace(")\nset_tests", ")\n\n\nset_tests"),
            BASE.replace(")\nset_tests", ") set_tests"),
            BASE.replace("set_tests_properties(Foo ", "set_tests_properties(\nFoo\n"),
            BASE.replace("TIMEOUT 30 LABELS", "TIMEOUT 30\nLABELS"),
        ]
        for new in variants:
            with self.subTest(new=new):
                self.assertTrue(same(BASE, new))

    def test_argument_changes_are_meaningful(self):
        variants = [
            BASE.replace("TIMEOUT 30", "TIMEOUT 40"),
            BASE.replace("--flag", "--flag --other"),
            BASE.replace('"unit;app"', '"unit;app # 문자열 안"'),
            BASE.replace('"unit;app"', '[[unit;app]]'),
            BASE.replace("foo --flag", 'foo"--flag"'),
            BASE.replace("--flag", "--flag#주석이 인자를 끊음\n--x"),
            BASE.replace('"unit;app"', '"unit;\napp"'),
            BASE.replace("--flag", "--fl\nag"),
        ]
        for new in variants:
            with self.subTest(new=new):
                self.assertFalse(same(BASE, new))

    def test_escaped_quote_and_bracket_argument_are_kept_whole(self):
        old = 'message("a \\" # b")\nset(X [=[ # 그대로 ]=])\n'
        self.assertTrue(same(old, old.replace("\n", "\n# c\n")))
        self.assertFalse(same(old, old.replace("# b", "# B")))
        self.assertFalse(same(old, old.replace("# 그대로", "# 바뀜")))

    def test_broken_syntax_is_not_trusted(self):
        broken = BASE.replace('"unit;app"', '"unit;app')
        self.assertIsNone(at.cmake_tokens(broken))
        self.assertFalse(same(broken, broken))
        self.assertFalse(same(BASE, BASE + "#[[ 닫히지 않음"))

    def test_added_or_deleted_file_is_meaningful(self):
        self.assertIsNone(at.unchanged_meaning("CMakeLists.txt", None, BASE))
        self.assertIsNone(at.unchanged_meaning("CMakeLists.txt", BASE, None))

    def test_end_of_file_newline_change_keeps_meaning(self):
        without = BASE.rstrip("\n")
        self.assertTrue(same(without, BASE))
        self.assertTrue(same(BASE, without))
        self.assertTrue(same(BASE, BASE.replace("\n", "\r\n")))
        self.assertTrue(same('{"a": 1}', '{"a": 1}\n', "CMakePresets.json"))

    def test_cmake_module_suffix_is_compared(self):
        self.assertTrue(same(BASE, BASE + "# x\n", "cmake/Foo.cmake"))


class JsonMeaningTest(unittest.TestCase):
    def test_format_only_change_keeps_meaning(self):
        old = '{"a": 1, "b": [1, 2]}'
        new = '{\n  "b": [1,\n 2],\n  "a": 1\n}\n'
        self.assertEqual(at.unchanged_meaning("CMakePresets.json", old, new), at.JSON_UNCHANGED)

    def test_value_or_order_in_list_is_meaningful(self):
        old = '{"a": 1, "b": [1, 2]}'
        self.assertIsNone(at.unchanged_meaning("CMakePresets.json", old, '{"a": 2, "b": [1, 2]}'))
        self.assertIsNone(at.unchanged_meaning("CMakePresets.json", old, '{"a": 1, "b": [2, 1]}'))
        self.assertIsNone(at.unchanged_meaning("CMakePresets.json", old, "{broken"))

    def test_other_file_types_are_not_compared(self):
        self.assertIsNone(at.unchanged_meaning("tool.py", "x = 1\n", "x = 1\n# c\n"))


class ClassifyTest(unittest.TestCase):
    def setUp(self):
        self.rules = at.Rules.build(at.DEFAULT_FULL, at.DEFAULT_NONE)
        self.entries = [at.Entry("UnitTest", ("unit",), frozenset({"src/a.cpp"}))]

    def test_unchanged_cmake_file_does_not_force_full(self):
        result = at.classify(
            ["tests/CMakeLists.txt", "src/a.cpp"],
            self.entries,
            self.rules,
            frozenset({"src/a.cpp"}),
            {"tests/CMakeLists.txt": at.CMAKE_UNCHANGED},
        )
        self.assertEqual(result.verdict, "partial")
        self.assertEqual(result.run, ["UnitTest"])
        self.assertEqual(result.decisions[0].kind, "none")
        self.assertEqual(result.decisions[0].reason, at.CMAKE_UNCHANGED)

    def test_changed_cmake_file_forces_full(self):
        result = at.classify(["tests/CMakeLists.txt"], self.entries, self.rules, frozenset())
        self.assertEqual(result.verdict, "full")


if __name__ == "__main__":
    unittest.main()
