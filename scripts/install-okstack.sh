#!/usr/bin/env bash
# skills/okstack 을 ~/.claude/skills, ~/.codex/skills 로 복사한다. (기존 폴더는 덮어씀)
# 이전에 단독으로 설치된 okmod 는 삭제한다. (okstack 에 병합됨)
# Python 실행 산출물(__pycache__, *.pyc, *.pyo)은 복사하지 않는다.
#
# Claude 는 중첩된 스킬을 .claude-plugin/plugin.json 의 skills 목록으로만 인식한다.
# 스킬을 추가하면 이 목록에도 추가해야 한다. (호출 이름: /okstack:<스킬>)
set -euo pipefail

trap 'rc=$?; echo "[$(date "+%F %T %Z")] 작업 종료 (exit=$rc)"' EXIT

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/skills/okstack"
MANIFEST="$SRC/.claude-plugin/plugin.json"

if [[ ! -f "$MANIFEST" ]]; then
  echo "소스 폴더가 없거나 불완전합니다: $MANIFEST" >&2
  exit 1
fi

for skill_md in "$SRC"/*/SKILL.md; do
  name="$(basename "$(dirname "$skill_md")")"
  if ! grep -qF "\"./$name\"" "$MANIFEST"; then
    echo "plugin.json 의 skills 목록에 없습니다: ./$name" >&2
    exit 1
  fi
done

for dest in "$HOME/.claude/skills" "$HOME/.codex/skills"; do
  mkdir -p "$dest"
  if [[ -e "$dest/okmod" || -L "$dest/okmod" ]]; then
    rm -rf "$dest/okmod"
    echo "기존 okmod 삭제: $dest/okmod"
  fi
  rm -rf "$dest/okstack"
  cp -R "$SRC" "$dest/okstack"
  find "$dest/okstack" -name __pycache__ -type d -prune -exec rm -rf {} +
  find "$dest/okstack" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete
  echo "복사 완료: $dest/okstack"
done
