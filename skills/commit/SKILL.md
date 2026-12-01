---
name: commit
description: 변경 사항을 git 커밋할 때 사용. 포맷, 빌드·테스트 확인, 커밋 분리, 커밋 메시지 형식 규칙을 다룸.
---

# 커밋 절차

1. 변경을 논리 단위로 나눕니다. 기능 추가와 버그 수정은 절대 한 커밋에 섞지 않습니다.
2. 이번 작업에서 생성·수정한 파일을 포맷합니다: `bash scripts/formatting.sh write`
   - 관련 없는 파일, 생성물, 외부 라이브러리는 포맷하지 않습니다.
   - 실패하면 수정하고, 실행할 수 없으면 원인을 사용자에게 보고합니다.
3. 빌드와 변경 범위의 테스트를 실행합니다 (`CMakePresets.json`과 활성 프리셋을 먼저 확인).
   - 같은 변경을 이미 빌드·테스트했고 그 이후 코드가 바뀌지 않았다면 다시 실행하지 않습니다.
   - 빌드 대상이 아닌 수정(문서 등)은 빌드·테스트를 생략할 수 있습니다.
   - 빌드 또는 테스트가 실패하면 커밋하지 않습니다.
4. 커밋 메시지를 작성합니다.
   - 형식: `feat(moduleA): 설명`, `fix(appB): 설명`, `docs(repository-name): 설명`
   - 접두어는 feat, fix, refactor, docs, chore 등을 쓰고, 괄호에는 앱 이름 또는 라이브러리 이름을 씁니다. 저장소 전체에 영향을 주는 커밋에는 `docs(repository-name): 설명`을 씁니다. repository-name는 실제 저장소 이름입니다.
   - 설명은 한글로 쓰되, 코드에 쓰이는 단어는 원문 그대로 씁니다.
5. 커밋합니다.
   - pre-commit / commit-msg 훅이 실패하면 원인을 수정하고 다시 커밋합니다. `--no-verify`는 쓰지 않습니다.
   - GPG 서명 오류(`gpg: signing failed: Inappropriate ioctl for device`)가 나면 서명 설정을 임의로 끄지 말고 오류를 사용자에게 보고합니다.

## 하지 않는 것

- remote push
- `Co-authored-by` 추가
