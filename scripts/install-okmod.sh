#!/usr/bin/env bash
# skills/okmod 를 ~/.claude/skills, ~/.codex/skills 로 복사한다. (기존 폴더는 덮어씀)
# Python 실행 산출물(__pycache__, *.pyc, *.pyo)은 복사하지 않는다.
set -euo pipefail

trap 'rc=$?; echo "[$(date "+%F %T %Z")] 작업 종료 (exit=$rc)"' EXIT

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/skills/okmod"

if [[ ! -d "$SRC" ]]; then
  echo "소스 폴더가 없습니다: $SRC" >&2
  exit 1
fi

for dest in "$HOME/.claude/skills" "$HOME/.codex/skills"; do
  mkdir -p "$dest"
  rm -rf "$dest/okmod"
  cp -R "$SRC" "$dest/okmod"
  find "$dest/okmod" -name __pycache__ -type d -prune -exec rm -rf {} +
  find "$dest/okmod" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete
  echo "복사 완료: $dest/okmod"
done
