#!/usr/bin/env bash
# skills/okmod 를 ~/.claude/skills, ~/.codex/skills 로 복사한다. (기존 폴더는 덮어씀)
set -euo pipefail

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
  echo "복사 완료: $dest/okmod"
done
