# okstack

`검토` -> `계획` -> `구현` -> `검증` 작업에서 반복해서 요청하는 지침을 절차로 정리한 Claude Code / Codex 스킬 모음입니다. [mattpocock-skills](https://github.com/mattpocock/skills) 1.3.1의 문서를 가져와 고쳐 쓰며, 해당 플러그인을 따로 설치할 필요는 없습니다.

## 설치

### Claude Code

```bash
claude plugin marketplace add RushDx/okstack
claude plugin install okstack@okstack
```

### Codex

```bash
codex plugin marketplace add RushDx/okstack
codex plugin add okstack@okstack
```

설치 후 Claude Code 또는 Codex를 새로 시작하세요.

예전에 단독으로 설치한 `okmod`가 있으면 직접 삭제하세요.

```bash
rm -rf ~/.claude/skills/okmod ~/.codex/skills/okmod
```

### 업데이트

```bash
# Claude Code
claude plugin marketplace update okstack
claude plugin update okstack@okstack

# Codex
codex plugin marketplace upgrade okstack
codex plugin add okstack@okstack
```

### 로컬 설치 (개발용)

푸시하지 않은 내용을 시험할 때 씁니다. 저장소의 스킬을 `~/.claude/skills`와 `~/.codex/skills`로 복사하고, 예전 `okmod`는 삭제합니다.

```bash
scripts/install-okstack.sh
```

마켓플레이스 설치와 함께 쓰면 같은 플러그인이 중복되므로 한 가지 방식만 쓰세요.

## 스킬

Claude Code에서는 `/okstack:okmod`, Codex에서는 `$okstack:okmod`처럼 호출합니다.

| 스킬 | 하는 일 | 자동 호출 |
| --- | --- | --- |
| `okmod` | 요청을 검토·계획·구현으로 분류하고 해당 절차에 따라 진행합니다. 복합 요청은 세 절차를 순서대로 진행합니다. | 안 함 |
| `okpreview` | 원본을 수정하지 않고 코드와 문서를 조사해 결과를 보고합니다. 결정할 사항이 남아 있으면 질문합니다. | 함 |
| `okplan` | 검토한 내용으로 명세나 계획을 쓰고, 작업 단위로 쪼개 이슈 트래커에 등록합니다. | 함 |
| `okimpl` | 구현하고 영향받는 부분을 테스트한 뒤 커밋합니다. 이어서 코드 리뷰와 단순화를 하고, 바뀐 내용을 다시 테스트해 커밋합니다. | 함 |
| `okissue` | 이슈 하나를 `okpreview`로 검토하고 `okimpl`로 구현합니다. | 함 |
| `oksequence` | 여러 이슈를 순서대로 처리합니다. 이슈마다 새 에이전트와 워크트리를 만들어 검토·구현하고, 완료되면 기준 브랜치에 병합합니다. 전체 테스트는 마지막에 한 번 실행합니다. | 안 함 |
| `okquestion` | 사용자에게 질문하거나 답할 때 지킬 형식을 정합니다. | 함 |

자동 호출이 `안 함`인 스킬은 Claude Code에서 사용자가 직접 호출할 때만 실행됩니다. `함`인 스킬은 요청 내용에 맞으면 에이전트가 스스로 호출할 수 있습니다.

검토·계획·구현 중에 요청 범위 밖의 기존 결함을 발견하면 사용자에게 알리고 이슈 트래커에 등록합니다.

## 사용 예

모든 단계를 한 번에 맡기지 말고 단계별로 결과를 확인하며 진행하세요. 검증은 구현 단계에 포함됩니다.

```text
/okstack:okmod 주제A를 검토해주세요.
/okstack:okmod 검토된 내용을 바탕으로 구현 계획을 작성해주세요.
/okstack:okmod @구현계획A.md 를 구현합니다.
```

이슈를 처리할 때는 다음과 같이 씁니다.

```text
/okstack:okissue #12
/okstack:oksequence #12, #15, #18
```

## 함께 쓰는 스킬

- `simplify`: `okmod`와 `okimpl`이 리뷰 단계에서 호출합니다. Claude Code에는 기본으로 들어 있습니다.
- `orchestration` (Orca): 선택 사항입니다. 있으면 모델과 effort level을 지정해 하위 에이전트를 실행합니다.

## 주의 사항

C++, Rust 같이 build 가 필요한 프로젝트에서 병렬 빌드 시 자칫 잘못하면 시스템이 멈출 수 있습니다.(WSL은 데몬이 뻗음) 게다가 더 큰 문제는 대부분 그런 상황이 오면 실행 중인 빌드가 어마어마하게 느려진다는 것입니다.

이럴 때는 리눅스의 경우 cgroup 으로 빌드 슬라이스를 나누어 빌드 시 사용 메모리를 공유 + 제한 하도록 하고, 컴파일러의 동시 진행 컴파일 수를 제한하는 것이 좋습니다. 빌드 스크립트를 만들어 슬라이스와 빌드 프로필을 지정해서 수행하라고 저장소 지침에 넣어두세요.

## 라이선스

[MIT](LICENSE). `skills/okstack/reference/`에는 mattpocock-skills에서 가져와 고친 문서가 있으며, 원본 라이선스는 [LICENSE-mattpocock-skills](skills/okstack/reference/LICENSE-mattpocock-skills)에 있습니다.
