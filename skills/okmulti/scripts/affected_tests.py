#!/usr/bin/env python3
"""변경 파일에 영향받는 CTest 항목을 빌드 그래프로 골라 실행 명령을 만든다.

CMake + Ninja(1.11 이상) + CTest 저장소에서 동작하며 표준 라이브러리만 쓴다.
기준 커밋과 현재 작업 트리(추적하지 않는 새 파일 포함)를 비교한다. 빌드한 뒤 실행한다.

사용:
  python3 affected_tests.py --base <rev> --preset <test preset> [옵션]
  python3 affected_tests.py --base <rev> --build-dir <dir> [옵션]   (라벨 필터 없음)

변경 파일마다 다음 순서로 판정한다.
  1. full 규칙에 맞으면 전체. 단 CMake 파일(CMakeLists.txt, *.cmake)의 주석·공백·줄바꿈만 바뀌었거나
     JSON 파일(*.json)의 값이 같으면(서식만 바뀜) 영향 없음
  2. CTest 항목의 입력에 있으면 그 항목
     - 명령 인자가 가리키는 빌드 산출물: ninja 입력과 헤더 의존
     - 명령 인자가 가리키는 저장소 파일: 그 파일과, JS 스크립트면 상대 경로 import 를 따라간 파일
  3. none 규칙에 맞으면 영향 없음
  4. C/C++ 파일이고 빌드 그래프에는 있지만 어떤 항목 입력에도 없으면 영향 없음
  5. 그 밖의 파일(삭제된 파일 포함)은 전체

저장소 설정 <저장소>/.okmod/affected-tests.json (또는 --config):
  {"full": [glob...], "none": [glob...], "wrapper": "명령 앞에 붙일 실행기"}
  full·none 은 기본 규칙에 더한다. glob 은 `**`, `*`, `?` 만 지원한다.

한계:
  - 명령 인자에 없는 바이너리를 시험 코드가 경로로 직접 띄우거나 실행 중에 파일을 읽으면
    그 의존은 그래프에 없다. 이런 시험은 검증 명령에 따로 넣는다.
  - JS 가 아닌 스크립트의 import, 프리셋 environment 로 정의한 $env{}, 라벨 필터 안의 매크로는 따라가지 않는다.

종료 코드: 0 판정 성공(--run 이면 ctest 종료 코드), 2 사용 오류·빌드 불일치·도구 실패
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_FULL = (
    "CMakeLists.txt",
    "**/CMakeLists.txt",
    "**/*.cmake",
    "CMakePresets.json",
    "CMakeUserPresets.json",
)
DEFAULT_NONE = ("**/*.md", "docs/**")
CONFIG_PATH = Path(".okmod") / "affected-tests.json"
CONFIG_KEYS = frozenset({"full", "none", "wrapper"})
CXX_SUFFIXES = frozenset(
    {".c", ".cc", ".cpp", ".cxx", ".c++", ".h", ".hh", ".hpp", ".hxx", ".inl", ".ipp", ".tpp"}
)
JS_SUFFIXES = (".mjs", ".js", ".cjs")
JS_RELATIVE_IMPORT = re.compile(r"""(?:\bfrom|\bimport|\brequire)\s*\(?\s*["'](\.{1,2}/[^"']+)["']""")
MIN_NINJA = (1, 11)
INCLUDE_LABEL_MISS = "포함 라벨 없음"


class UsageError(Exception):
    pass


# ---------------------------------------------------------------- 규칙


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """`**/`는 0개 이상의 디렉터리, `*`·`?`는 `/`를 넘지 않는다. 그 밖의 문자는 그대로 맞춘다."""
    out = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out))


@dataclass(frozen=True)
class Rules:
    full: tuple[tuple[str, re.Pattern[str]], ...]
    none: tuple[tuple[str, re.Pattern[str]], ...]
    wrapper: tuple[str, ...] = ()

    @staticmethod
    def build(full, none, wrapper: tuple[str, ...] = ()) -> Rules:
        return Rules(
            full=tuple((p, glob_to_regex(p)) for p in full),
            none=tuple((p, glob_to_regex(p)) for p in none),
            wrapper=wrapper,
        )

    @staticmethod
    def first_match(table, path: str) -> str | None:
        return next((pattern for pattern, regex in table if regex.fullmatch(path)), None)


def load_rules(source_dir: Path, config: str | None) -> Rules:
    path = Path(config) if config else source_dir / CONFIG_PATH
    extra: dict = {}
    if config or path.exists():
        try:
            extra = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise UsageError(f"규칙 파일을 읽을 수 없습니다: {path} ({type(error).__name__})") from error
        if not isinstance(extra, dict) or set(extra) - CONFIG_KEYS:
            raise UsageError(f"규칙 파일은 {', '.join(sorted(CONFIG_KEYS))} 키만 가질 수 있습니다: {path}")
        for key in ("full", "none"):
            value = extra.get(key, [])
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise UsageError(f"규칙 파일의 {key} 는 문자열 목록이어야 합니다: {path}")
        if not isinstance(extra.get("wrapper", ""), str):
            raise UsageError(f"규칙 파일의 wrapper 는 문자열이어야 합니다: {path}")
    return Rules.build(
        DEFAULT_FULL + tuple(extra.get("full", [])),
        DEFAULT_NONE + tuple(extra.get("none", [])),
        tuple(shlex.split(extra.get("wrapper", ""))),
    )


# ---------------------------------------------------------------- 의미 비교

CMAKE_UNCHANGED = "CMake 주석·공백·줄바꿈만 바뀜"
JSON_UNCHANGED = "JSON 값 같음(서식만 바뀜)"
_BRACKET_OPEN = re.compile(r"\[(=*)\[")
_CMAKE_BREAK = frozenset(' \t\r\n()#"')


def cmake_tokens(text: str) -> list[str] | None:
    """cmake-language(7) 기준으로 주석을 지우고 공백을 정규화한 토큰열. 문법이 깨졌으면 None.

    따옴표·대괄호 인자는 원문 그대로 둔다(그 안의 줄바꿈은 인자 값이다). 그 밖의 공백·줄바꿈·주석
    연속은 구분자 " " 하나로 줄이고, 괄호 바로 안팎의 구분자는 지운다. 공백 없이 붙은 인자(`a"b"`)는
    구분자가 없어 띄운 것과 구별된다. 그래서 주석·들여쓰기·줄 나눔만 다르면 같은 토큰열이 된다.
    명령 사이 줄바꿈을 지워 CMake 문법이 깨지는 변경도 같다고 보지만, 그런 변경은 구성 단계에서 실패한다.
    """
    tokens: list[str] = []
    separated = False  # 직전 토큰 뒤에 구분자가 있었는지
    i, n = 0, len(text)

    def emit(token: str) -> None:
        nonlocal separated
        if separated and tokens and tokens[-1] != "(" and token not in ("(", ")"):
            tokens.append(" ")
        separated = False
        tokens.append(token)

    def bracket_end(start: int, equals: str) -> int | None:
        close = text.find("]" + equals + "]", start)
        return None if close < 0 else close + len(equals) + 2

    while i < n:
        c = text[i]
        if c in " \t\r\n":
            j = i
            while j < n and text[j] in " \t\r\n":
                j += 1
            separated = True
            i = j
        elif c == "#":
            bracket = _BRACKET_OPEN.match(text, i + 1)
            if bracket:
                end = bracket_end(bracket.end(), bracket.group(1))
                if end is None:
                    return None
                separated = True
                i = end
            else:
                end = text.find("\n", i)
                i = n if end < 0 else end
                separated = True
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            if j >= n:
                return None
            emit(text[i : j + 1])
            i = j + 1
        elif c in "()":
            emit(c)
            i += 1
        else:
            bracket = _BRACKET_OPEN.match(text, i)
            if bracket:
                end = bracket_end(bracket.end(), bracket.group(1))
                if end is None:
                    return None
                emit(text[i:end])
                i = end
                continue
            j = i
            while j < n and text[j] not in _CMAKE_BREAK:
                j += 2 if text[j] == "\\" else 1
            emit(text[i:j])
            i = j
    return tokens


def unchanged_meaning(path: str, old: str | None, new: str | None) -> str | None:
    """두 내용의 의미가 같으면 그 이유를, 다르거나 판단할 수 없으면 None 을 돌려준다."""
    if old is None or new is None:
        return None
    name = Path(path).name
    if name == "CMakeLists.txt" or name.endswith(".cmake"):
        old_tokens = cmake_tokens(old)
        return CMAKE_UNCHANGED if old_tokens is not None and old_tokens == cmake_tokens(new) else None
    if name.endswith(".json"):
        try:
            return JSON_UNCHANGED if json.loads(old) == json.loads(new) else None
        except json.JSONDecodeError:
            return None
    return None


# ---------------------------------------------------------------- 판정


@dataclass(frozen=True)
class Entry:
    name: str
    labels: tuple[str, ...]
    inputs: frozenset[str]
    excluded_by: str = ""  # 프리셋 라벨 필터에서 빠진 이유. 빈 문자열이면 기본 실행 대상

    @property
    def runnable(self) -> bool:
        return not self.excluded_by


@dataclass(frozen=True)
class Decision:
    path: str
    kind: str  # "full" | "tests" | "none"
    reason: str
    tests: tuple[str, ...] = ()


@dataclass
class Result:
    decisions: list[Decision]
    verdict: str  # "full" | "partial" | "none"
    run: list[str] = field(default_factory=list)
    excluded_groups: dict[str, list[str]] = field(default_factory=dict)


def classify(
    changed: list[str],
    entries: list[Entry],
    rules: Rules,
    build_graph: frozenset[str],
    unchanged_meaning: dict[str, str] | None = None,
) -> Result:
    """unchanged_meaning: 내용의 의미가 기준과 같은 변경 파일 → 그 이유."""
    unchanged_meaning = unchanged_meaning or {}
    decisions = []
    for path in changed:
        pattern = Rules.first_match(rules.full, path)
        if pattern:
            if path in unchanged_meaning:
                decisions.append(Decision(path, "none", unchanged_meaning[path]))
            else:
                decisions.append(Decision(path, "full", f"full 규칙 {pattern}"))
            continue
        hits = tuple(sorted(e.name for e in entries if path in e.inputs))
        if hits:
            decisions.append(Decision(path, "tests", "시험 입력", hits))
            continue
        pattern = Rules.first_match(rules.none, path)
        if pattern:
            decisions.append(Decision(path, "none", f"none 규칙 {pattern}"))
        elif Path(path).suffix.lower() in CXX_SUFFIXES and path in build_graph:
            decisions.append(Decision(path, "none", "시험에 쓰이지 않는 빌드 입력"))
        else:
            decisions.append(Decision(path, "full", "빌드 그래프와 규칙에 없는 파일"))

    if any(d.kind == "full" for d in decisions):
        verdict = "full"
        affected = {e.name for e in entries}
    else:
        affected = {name for d in decisions for name in d.tests}
        verdict = "partial" if any(e.runnable and e.name in affected for e in entries) else "none"
    run = sorted(e.name for e in entries if e.runnable and e.name in affected)
    groups: dict[str, list[str]] = {}
    for e in sorted(entries, key=lambda e: e.name):
        if not e.runnable and e.name in affected:
            groups.setdefault(e.excluded_by, []).append(e.name)
    return Result(decisions, verdict, run if verdict == "partial" else [], dict(sorted(groups.items())))


def exclusion(labels, exclude: re.Pattern[str] | None, include: re.Pattern[str] | None) -> str:
    """ctest 라벨 필터에서 빠지는 이유. 실행 대상이면 빈 문자열."""
    matched = [label for label in labels if exclude and exclude.search(label)]
    if matched:
        return ",".join(matched)
    if include and not any(include.search(label) for label in labels):
        return INCLUDE_LABEL_MISS
    return ""


def name_regex(names: list[str]) -> str:
    return "^(" + "|".join(re.sub(r"([.^$*+?()\[\]{}|\\])", r"\\\1", n) for n in names) + ")$"


# ---------------------------------------------------------------- 프리셋


_MISSING = object()


def load_presets(source_dir: Path) -> dict[str, dict[str, dict]]:
    table: dict[str, dict[str, dict]] = {"configurePresets": {}, "testPresets": {}}
    visited: set[Path] = set()

    def read(path: Path) -> None:
        path = path.resolve()
        if path in visited or not path.exists():
            return
        visited.add(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        for kind, presets in table.items():
            for preset in data.get(kind, []):
                presets.setdefault(preset["name"], preset)
        for included in data.get("include", []):
            read(path.parent / expand_macros(included, source_dir, ""))

    for file_name in ("CMakeUserPresets.json", "CMakePresets.json"):
        read(source_dir / file_name)
    return table


def preset_value(presets: dict[str, dict], name: str, keys: tuple[str, ...], seen: tuple[str, ...] = ()):
    """inherits 를 따라가며 keys 경로의 값을 찾는다. 앞의 부모가 우선한다."""
    if name in seen:
        raise UsageError(f"프리셋 상속이 순환합니다: {' -> '.join(seen + (name,))}")
    preset = presets.get(name)
    if preset is None:
        raise UsageError(f"프리셋을 찾을 수 없습니다: {name}")
    node = preset
    for key in keys:
        node = node.get(key, _MISSING) if isinstance(node, dict) else _MISSING
        if node is _MISSING:
            break
    if node is not _MISSING:
        return node
    parents = preset.get("inherits", [])
    for parent in [parents] if isinstance(parents, str) else parents:
        value = preset_value(presets, parent, keys, seen + (name,))
        if value is not None:
            return value
    return None


def expand_macros(value: str, source_dir: Path, preset_name: str) -> str:
    macros = {
        "sourceDir": str(source_dir),
        "sourceParentDir": str(source_dir.parent),
        "sourceDirName": source_dir.name,
        "presetName": preset_name,
        "hostSystemName": platform.system(),
        "dollar": "$",
        "pathListSep": os.pathsep,
    }

    def replace(match: re.Match[str]) -> str:
        kind, key = match.group(1), match.group(2)
        if kind in ("$env", "$penv"):
            return os.environ.get(key, "")
        if key not in macros:
            raise UsageError(f"지원하지 않는 프리셋 매크로입니다: ${{{key}}}")
        return macros[key]

    return re.sub(r"(\$env|\$penv|\$)\{([^}]*)\}", replace, value)


@dataclass(frozen=True)
class Target:
    build_dir: Path
    preset: str | None
    exclude: re.Pattern[str] | None
    include: re.Pattern[str] | None


def resolve_target(source_dir: Path, preset: str | None, build_dir: str | None) -> Target:
    # 둘을 함께 받으면 분석한 빌드와 `ctest --preset` 이 실행하는 빌드가 달라질 수 있다.
    if bool(preset) == bool(build_dir):
        raise UsageError("--preset 과 --build-dir 중 하나만 지정하세요.")
    if build_dir:
        return Target(Path(build_dir).resolve(), None, None, None)
    presets = load_presets(source_dir)
    tests = presets["testPresets"]
    configure = preset_value(tests, preset, ("configurePreset",))
    if not configure:
        raise UsageError(f"테스트 프리셋 {preset} 에 configurePreset 이 없습니다.")
    binary_dir = preset_value(presets["configurePresets"], configure, ("binaryDir",))
    if not binary_dir:
        raise UsageError(f"구성 프리셋 {configure} 에 binaryDir 이 없습니다. --build-dir 를 지정하세요.")
    exclude_label = preset_value(tests, preset, ("filter", "exclude", "label"))
    include_label = preset_value(tests, preset, ("filter", "include", "label"))
    return Target(
        (source_dir / expand_macros(binary_dir, source_dir, configure)).resolve(),
        preset,
        re.compile(exclude_label) if exclude_label else None,
        re.compile(include_label) if include_label else None,
    )


# ---------------------------------------------------------------- 외부 도구


def run(command: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(command, cwd=cwd, capture_output=True, text=True)
    except FileNotFoundError as error:
        raise UsageError(f"{command[0]} 를 찾을 수 없습니다.") from error
    if check and result.returncode != 0:
        raise UsageError(f"{shlex.join(command)} 종료 코드 {result.returncode}\n{result.stderr.strip()}")
    return result


def changed_files(source_dir: Path, base: str) -> list[str]:
    if run(["git", "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}"], source_dir, check=False).returncode:
        raise UsageError(f"기준 커밋을 찾을 수 없습니다: {base}")
    diff = run(["git", "diff", "--name-only", "--no-renames", "-z", base, "--"], source_dir).stdout
    untracked = run(["git", "ls-files", "--others", "--exclude-standard", "-z"], source_dir).stdout
    return sorted({p for p in diff.split("\0") + untracked.split("\0") if p})


def unchanged_full_files(source_dir: Path, base: str, changed: list[str], rules: Rules) -> dict[str, str]:
    """full 규칙에 맞는 변경 파일 가운데 의미가 기준 커밋과 같은 파일 → 이유."""
    found = {}
    for path in changed:
        if not Rules.first_match(rules.full, path):
            continue
        shown = subprocess.run(["git", "show", f"{base}:{path}"], cwd=source_dir, capture_output=True)
        old = shown.stdout.decode("utf-8", "surrogateescape") if shown.returncode == 0 else None
        current = source_dir / path
        new = current.read_bytes().decode("utf-8", "surrogateescape") if current.is_file() else None
        reason = unchanged_meaning(path, old, new)
        if reason:
            found[path] = reason
    return found


def _inside(path: str, directory: Path) -> bool:
    return path == str(directory) or path.startswith(str(directory) + os.sep)


def repo_paths(files, source_dir: Path, build_dir: Path) -> frozenset[str]:
    """절대 경로 중 빌드 디렉터리 밖의 저장소 파일을 git 과 같은 `/` 구분 상대 경로로 바꾼다."""
    return frozenset(
        Path(os.path.relpath(f, source_dir)).as_posix()
        for f in files
        if _inside(f, source_dir) and not _inside(f, build_dir)
    )


class NinjaGraph:
    """ninja 의 -t inputs 와 -t deps 로 산출물의 원본 파일 집합을 구한다."""

    def __init__(self, build_dir: Path):
        if not (build_dir / "build.ninja").exists():
            raise UsageError(f"Ninja 빌드 디렉터리가 아닙니다: {build_dir}")
        version = run(["ninja", "--version"], build_dir).stdout.strip()
        if tuple(int(x) for x in re.findall(r"\d+", version)[:2]) < MIN_NINJA:
            raise UsageError(f"ninja {MIN_NINJA[0]}.{MIN_NINJA[1]} 이상이 필요합니다: {version}")
        self.build_dir = build_dir
        self._deps = self._read_deps()
        self._cache: dict[str, frozenset[str] | None] = {}

    def _absolute(self, path: str) -> str:
        return os.path.normpath(os.path.join(self.build_dir, path))

    def _read_deps(self) -> dict[str, list[str]]:
        deps: dict[str, list[str]] = {}
        current = None
        for line in run(["ninja", "-t", "deps"], self.build_dir).stdout.splitlines():
            if not line.strip():
                current = None
            elif line[0].isspace():
                if current is not None:
                    deps[current].append(self._absolute(line.strip()))
            else:
                head, sep, _ = line.partition(": #deps")
                current = self._absolute(head) if sep else None
                if current is not None:
                    deps[current] = []
        return deps

    def closure(self, target: str) -> frozenset[str] | None:
        """target 을 만드는 모든 입력 파일(절대 경로). ninja 대상이 아니면 None."""
        if target not in self._cache:
            result = run(["ninja", "-t", "inputs", target], self.build_dir, check=False)
            if result.returncode != 0:
                self._cache[target] = None
            else:
                files = set()
                for item in result.stdout.splitlines() + [target]:
                    path = self._absolute(item)
                    files.add(path)
                    files.update(self._deps.get(path, ()))
                self._cache[target] = frozenset(files)
        return self._cache[target]

    def ensure_configured(self) -> None:
        """CMake 가 읽은 파일이 마지막 구성보다 새로우면 CTest 등록과 그래프가 오래된 것이다."""
        query = run(["ninja", "-t", "query", "build.ninja"], self.build_dir, check=False)
        if query.returncode != 0:
            return  # build.ninja 를 다시 만드는 규칙이 없는 빌드
        # 형식: "build.ninja:" / "  input: <rule>" / "    [| ||] <path>" / "  outputs:" / ...
        inputs, section = [], None
        for line in query.stdout.splitlines():
            if line.startswith("    "):
                if section == "input":
                    inputs.append(line.strip().lstrip("|").strip())
            elif line.startswith("  "):
                section = "input" if line.strip().startswith("input:") else "other"
        configured = self._logged_mtime("build.ninja") or (self.build_dir / "build.ninja").stat().st_mtime_ns
        for item in inputs:
            # cmake.verify_globs 는 CONFIGURE_DEPENDS glob 검사 표식이라 빌드마다 바뀔 수 있다.
            if os.path.basename(item) == "cmake.verify_globs":
                continue
            path = Path(self._absolute(item))
            if not path.exists() or path.stat().st_mtime_ns > configured:
                raise UsageError(f"CMake 구성이 오래됐습니다({item}). {self.build_dir} 를 빌드한 뒤 다시 실행하세요.")

    def _logged_mtime(self, output: str) -> int | None:
        log = self.build_dir / ".ninja_log"
        if not log.exists():
            return None
        mtime = None
        for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
            fields = line.split("\t")
            if len(fields) >= 4 and fields[3] == output and fields[2].isdigit():
                mtime = int(fields[2])
        return mtime

    def ensure_up_to_date(self, targets: list[str]) -> None:
        if not targets:
            return
        # build.ninja 를 직접 쓰면 CONFIGURE_DEPENDS glob 검사 때문에 dry run 이 늘 CMake 재실행으로 끝난다.
        # include 만 하는 매니페스트로 읽으면 매니페스트 재생성 없이 시험 대상만 검사한다.
        with tempfile.TemporaryDirectory(prefix="affected-tests-") as scratch:
            manifest = Path(scratch) / "check.ninja"
            manifest.write_text("include build.ninja\n", encoding="utf-8")
            output = run(["ninja", "-f", str(manifest), "-n", *targets], self.build_dir).stdout
        if "ninja: no work to do." not in output:
            raise UsageError(f"빌드가 작업 트리보다 오래됐습니다. {self.build_dir} 를 빌드한 뒤 다시 실행하세요.")


def read_ctest_tests(build_dir: Path) -> list[dict]:
    # ctest 는 --show-only 에도 Testing/Temporary/LastTest.log 를 다시 쓰므로 등록 파일만 복사해 읽는다.
    with tempfile.TemporaryDirectory(prefix="affected-tests-") as copy:
        for directory, subdirs, files in os.walk(build_dir):
            subdirs[:] = [d for d in subdirs if d not in ("Testing", "CMakeFiles")]
            if "CTestTestfile.cmake" in files:
                target = Path(copy) / Path(directory).relative_to(build_dir)
                target.mkdir(parents=True, exist_ok=True)
                (target / "CTestTestfile.cmake").write_bytes((Path(directory) / "CTestTestfile.cmake").read_bytes())
        output = run(["ctest", "--test-dir", copy, "--show-only=json-v1"], build_dir).stdout
    tests = json.loads(output).get("tests", [])
    # 작업 디렉터리를 지정하지 않은 항목은 복사본 위치가 들어오므로 원래 빌드 경로로 되돌린다.
    for test in tests:
        for prop in test.get("properties", []):
            if prop["name"] == "WORKING_DIRECTORY" and isinstance(prop["value"], str):
                inside = os.path.relpath(prop["value"], copy)
                if not inside.startswith(".."):
                    prop["value"] = os.path.normpath(os.path.join(build_dir, inside))
    return tests


def js_imports(path: str, source_dir: Path, seen: set[str]) -> set[str]:
    """JS 스크립트가 상대 경로로 import·require 하는 저장소 파일을 재귀로 모은다."""
    found: set[str] = set()
    if path in seen or not path.endswith(JS_SUFFIXES) or not os.path.isfile(path):
        return found
    seen.add(path)
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    for specifier in JS_RELATIVE_IMPORT.findall(text):
        base = os.path.normpath(os.path.join(os.path.dirname(path), specifier))
        candidates = [base, *(base + s for s in JS_SUFFIXES), os.path.join(base, "index.js")]
        target = next((c for c in candidates if os.path.isfile(c)), base)
        if _inside(target, source_dir):
            found.add(target)
            found |= js_imports(target, source_dir, seen)
    return found


def build_entries(tests: list[dict], graph: NinjaGraph, source_dir: Path, target: Target) -> tuple[list[Entry], list[str]]:
    entries = []
    ninja_targets: set[str] = set()
    for test in tests:
        props = {p["name"]: p["value"] for p in test.get("properties", [])}
        if props.get("DISABLED"):
            continue
        labels = props.get("LABELS", [])
        labels = tuple([labels] if isinstance(labels, str) else labels)
        working_dir = props.get("WORKING_DIRECTORY") or str(target.build_dir)
        files: set[str] = set()
        for arg in test.get("command", []):
            if arg.startswith("-"):
                continue
            path = os.path.normpath(os.path.join(working_dir, arg))
            if _inside(path, target.build_dir):
                relative = os.path.relpath(path, target.build_dir)
                closure = graph.closure(relative)
                if closure is not None:
                    ninja_targets.add(relative)
                    files |= closure
            elif _inside(path, source_dir) and not os.path.isdir(path):
                # 삭제된 파일도 입력으로 남겨 해당 항목이 선택되게 한다.
                files.add(path)
                files |= js_imports(path, source_dir, set())
        entries.append(
            Entry(test["name"], labels, repo_paths(files, source_dir, target.build_dir), exclusion(labels, target.exclude, target.include))
        )
    return entries, sorted(ninja_targets)


# ---------------------------------------------------------------- 출력


def ctest_command(target: Target, wrapper: tuple[str, ...], names: list[str] | None, filters: bool = True) -> list[str]:
    """filters=False 면 프리셋 라벨 필터 없이 빌드 디렉터리의 항목을 이름으로 실행한다."""
    if filters and target.preset:
        command = ["ctest", "--preset", target.preset]
    else:
        command = ["ctest", "--test-dir", str(target.build_dir)]
    if names is not None:
        command += ["-R", name_regex(names)]
    return [*wrapper, *command]


def summarize(names, limit: int = 4) -> str:
    names = list(names)
    return ", ".join(names) if len(names) <= limit else f"{', '.join(names[:limit])} 외 {len(names) - limit}개"


def describe_tests(tests: tuple[str, ...], run: set[str]) -> str:
    runnable = [t for t in tests if t in run]
    skipped = len(tests) - len(runnable)
    text = summarize(runnable) if runnable else "실행 항목 없음"
    return f"{text} (라벨 제외 {skipped}개)" if skipped else text


def report_text(result: Result, base: str, target: Target, command, excluded_commands) -> str:
    lines = [f"기준 {base}, 빌드 {target.build_dir}, 변경 파일 {len(result.decisions)}개"]
    width = max((len(d.path) for d in result.decisions), default=0)
    run = {name for d in result.decisions for name in d.tests} - {
        name for names in result.excluded_groups.values() for name in names
    }
    for d in result.decisions:
        if d.kind == "tests":
            detail = describe_tests(d.tests, run)
        else:
            detail = f"{'전체' if d.kind == 'full' else '영향 없음'} ({d.reason})"
        lines.append(f"  {d.path.ljust(width)}  {detail}")
    verdict = {"full": "전체 실행", "partial": f"부분 실행 {len(result.run)}개", "none": "실행할 항목 없음"}
    lines.append(f"판정: {verdict[result.verdict]}")
    if command:
        lines.append(f"실행: {shlex.join(command)}")
    if result.excluded_groups:
        total = sum(len(names) for names in result.excluded_groups.values())
        lines.append(f"프리셋 라벨로 빠진 영향 항목 {total}개")
        for label, names in result.excluded_groups.items():
            lines.append(f"  {label} {len(names)}개: {summarize(names, 8)}")
            lines.append(f"    필요 시: {shlex.join(excluded_commands[label])}")
    return "\n".join(lines)


# ---------------------------------------------------------------- 진입점


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="변경 파일에 영향받는 CTest 항목을 고른다.")
    parser.add_argument("--base", required=True, help="비교 기준 커밋")
    parser.add_argument("--preset", help="CTest 테스트 프리셋 이름")
    parser.add_argument("--build-dir", help="프리셋 없이 쓸 빌드 디렉터리 (라벨 필터 없음)")
    parser.add_argument("--config", help=f"규칙 파일 (기본: <저장소>/{CONFIG_PATH})")
    parser.add_argument("--json", action="store_true", help="JSON 으로 출력")
    parser.add_argument("--run", action="store_true", help="판정한 ctest 명령을 실행")
    parser.add_argument("--wrapper", help="명령 앞에 붙일 실행기 (규칙 파일의 wrapper 대신)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        source_dir = Path(run(["git", "rev-parse", "--show-toplevel"], Path.cwd()).stdout.strip()).resolve()
        target = resolve_target(source_dir, args.preset, args.build_dir)
        rules = load_rules(source_dir, args.config)
        changed = changed_files(source_dir, args.base)
        graph = NinjaGraph(target.build_dir)
        graph.ensure_configured()
        entries, ninja_targets = build_entries(read_ctest_tests(target.build_dir), graph, source_dir, target)
        graph.ensure_up_to_date(ninja_targets)
        build_graph = repo_paths(graph.closure("all") or (), source_dir, target.build_dir)
        result = classify(
            changed, entries, rules, build_graph, unchanged_full_files(source_dir, args.base, changed, rules)
        )
    except UsageError as error:
        print(f"affected_tests: {error}", file=sys.stderr)
        return 2

    wrapper = tuple(shlex.split(args.wrapper)) if args.wrapper is not None else rules.wrapper
    command = {
        "full": ctest_command(target, wrapper, None),
        "partial": ctest_command(target, wrapper, result.run),
        "none": None,
    }[result.verdict]
    excluded_commands = {
        label: ctest_command(target, wrapper, names, filters=False) for label, names in result.excluded_groups.items()
    }

    if args.json:
        report = {
            "base": args.base,
            "build_dir": str(target.build_dir),
            "verdict": result.verdict,
            "command": command,
            "run": result.run,
            "excluded_groups": result.excluded_groups,
            "excluded_commands": excluded_commands,
            "files": [
                {"path": d.path, "kind": d.kind, "reason": d.reason, "tests": list(d.tests)} for d in result.decisions
            ],
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(report_text(result, args.base, target, command, excluded_commands))

    if not args.run or command is None:
        return 0
    sys.stdout.flush()
    return subprocess.run(command, cwd=source_dir).returncode


if __name__ == "__main__":
    sys.exit(main())
