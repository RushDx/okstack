---
name: okimpl
description: >-
  사용자 요청이 구현, 수정, 개선 같이 코드 변경이 필요한 작업일 때 호출 한다.
---

[new_issue_detected](../reference/new_issue_detected.md)를 아직 읽지 않았다면 먼저 읽는다.

# `구현 절차`

1. 구현 전에 대상이 이슈면 [triage-labels](../reference/triage-labels.md) 을 참고하여 이슈 라벨을 `ready` 상태로 만든다.

2. . [to-implement](../reference/implement.md)을 읽고 구현을 수행한다.
   - 구현 진행 중 하나의 단위가 끝나면 간단한 요약을 보고한다.
   - 예를 들어 빌드 -> 오류 -> 수정 -> 빌드 -> 성공 -> 테스트 시작 이면, 테스트 시작 전에 빌드 단계에서의 있었던 일을 간단하게 보고 한다.
   - 구현 중 미결정 항목을 발견하면, [grilling](../reference/grilling.md)을 읽고 질문한다.
   - 수정 적용이나 빌드가 실패하면 원인을 고쳐 다시 시도하고, 같은 오류가 반복되면 멈추고 보고한다.
3. 별도의 지시가 없는 경우 테스트는 이번 작업으로 영향을 받는 부분만 최소한으로 진행한다.
   - 정적 도구의 오탐은 한 번 고쳐 안 되면 여러 번 시도하지 않고 바로 보고한다.
4. 현재 브랜치에 커밋한다. [code-review](../reference/code-review.md)는 커밋된 변경만 비교하므로 리뷰보다 먼저 한다.
5. [code-review](../reference/code-review.md)를 읽고 리뷰한다.
   - 리뷰의 지적 사항 중에 실제 운영코드에 사용되지 않은 너무 이론적인 엣지 케이스는 수정하지 않는다.
   - 리뷰와 함께 `simplify` 스킬을 호출해 구현을 단순화 한다.
6. 리뷰 반영이나 `simplify`로 코드가 바뀌었으면 영향을 받는 테스트를 다시 실행하고 추가로 커밋한다.

## 하위 에이전트 실행

`orchestration` 스킬을 사용 할 수 있으면 model 과 effort level 을 지정해서 하위 에이전트를 실행한다.

아래는 예제에서 `ORCA`는 `orchestration` 스킬이 정하는 실행 파일로 바꿔 씁니다. Linux에서 Orca 터미널 밖이면 bare `orca`는 화면 낭독기를 실행한다.

```bash
ORCA orchestration worker-start --environment local --worktree current --agent codex --model gpt-6.2-sol --effort medium --spec "<작업 내용>"
```
