---
name: okmod
description: >-
  사용자가 okmod, /okmod 또는 이 작업 방식을 명시적으로 지정했을 때
  요청을 분류하고, 검토·구현·검증·통합을 조정한다.
disable-model-invocation: true
---

# okmod

`import/`의 문서는 [mattpocock-skills](https://github.com/mattpocock/skills/tree/main) 1.3.1에서 가져와 고친 것이다. 플러그인 설치는 필요 없다.

## 공통 원칙

- 사용자에게 전달 받은 요청을 `요청 분류`에 따라 분류한다.
- 첫 응답에서 판단한 사용자 요청의 분류, 사용자의 목표, 예상되는 기대 산출물를 명시한다.
- 요청 분류 판단에서 모호함이 작업 범위, 변경 권한 또는 완료 조건을 바꾸면 질문한다.
- 요청 분류에 실패하면 사용자에게 알리고 진행하지 않는다.
- 이미 명확한 요청을 확인하기 위한 승인 질문은 반복하지 않는다.
- 모든 요청을 수행하는 과정에서 발견한 기존 결함은 사용자에게 알리고, 이슈 트래커나, 이슈 관리 명세가 있다면 해당 절차에 따라 이슈를 등록한다. 없다면 사용자의 지시에 따른다.
- 관리해야 하는 이슈는 현재 요청 범위 밖인 결함이어야 한다. 수정/구현의 결과로 발생한 결함이나 실패는 이슈로 등록하지 않고 과정 내 절차에 따라 해결 한다.

## 요청 분류

- 검토·확인: -> `검토 절차`를 따른다.
- 계획·명세: -> `계획 수립 절차`를 따른다.
- 구현·수정: -> `구현 절차`를 따른다.
- 기타 및 복합 요청: -> `검토 절차` -> `계획 수립 절차` -> `구현 절차` 순으로 진행한다.

## `검토 절차`

1. 관련 코드와 문서, `GLOSSARY.md`, ADR을 읽어 정보를 수집한다
   - 검토 대상의 원본을 수정하지 않는다.
   - 수집된 정보로 부터 수정 방향, 근거, 영향을 보고한다.
2. 결정 사항이 남아 있으면 [grilling](./import/grilling.md)을 읽고 질문한다.
   - 질문에는 현재 상황, 선택지, 선택에 따른 차이, 권장안과 그 이유를 제공한다.
   - 당신이 코드나 문서, 또는 실행해서 확인/검증 가능한 것은 사용자에게 질문하지 않는다.

## `계획 수립 절차`

1. [to-spec](./import/to-spec.md)을 읽고 검토한 내용의 명세 또는 계획을 작성한다.
2. [to-tickets](./import/to-tickets.md)를 읽고 `to-spec`에서 작성한 명세 또는 계획을 쪼개어 이슈 트래커에 등록한다.

## `구현 절차`

구현 전에 대상이 이슈면 라벨을 `ready`(없으면 가장 의미가 가까운 라벨)로 변경하고 진행한다.

1. [to-implement](./import/implement.md)을 읽고 구현을 수행한다.
   - 구현 진행 중 하나의 단위가 끝나면 간단한 요약을 보고한다.
   - 예를 들어 빌드 -> 오류 -> 수정 -> 빌드 -> 성공 -> 테스트 시작 이면, 테스트 시작 전에 빌드 단계에서의 있었던 일을 간단하게 보고 한다.
   - 구현 중 미결정 항목을 발견하면, [grilling](./import/grilling.md)을 읽고 질문한다.
   - 수정 적용이나 빌드가 실패하면 원인을 고쳐 다시 시도하고, 같은 오류가 반복되면 멈추고 보고한다.
2. 별도의 지시가 없는 경우 테스트는 이번 작업으로 영향을 받는 부분만 최소한으로 진행한다.
   - 정적 도구의 오탐은 한 번 고쳐 안 되면 여러 번 시도하지 않고 바로 보고한다.
3. 현재 브랜치에 커밋한다. [code-review](./import/code-review.md)는 커밋된 변경만 비교하므로 리뷰보다 먼저 한다.
4. [code-review](./import/code-review.md)를 읽고 리뷰한다. 가능하면 다른 공급자의 모델로 진행하며 하단의 `하위 에이전트 선택`을 따른다.
   - 리뷰의 지적 사항 중에 실제 운영코드에 사용되지 않은 너무 이론적인 엣지 케이스는 수정하지 않는다.
   - 리뷰와 함께 `simplify` 스킬을 호출해 구현을 단순화 한다.
5. 리뷰 반영이나 `simplify`로 코드가 바뀌었으면 영향을 받는 테스트를 다시 실행하고 추가로 커밋한다.

## `하위 에이전트 선택`

모델과 추론 강도는 별도 값으로 취급한다.
실제 호출 전에 도구가 지원하는 식별자와 조합을 확인한다.
표에는 <모델명> / <추론 강도> 형태로 작성되어 있다. 예: claude-opus-5-6 / high

- 역할표 이외의 역할은 별도로 지정하지 않으면 default를 따른다.
- 후보 조합을 앞에서부터 확인한다.
- spec review는 가능한 구현 모델과 다른 공급자 모델을 사용해서 다른 시각에서 검토하도록 한다.
- 모든 후보를 사용할 수 없을 때 부모 모델 설정을 상속한다.
- claude-fable-5-2 는 일반 후보 목록에 포함하지 않는다.

### 진행자가 claude 인 경우 역할표

| 역할                     | 후보 순서: 모델 / 추론 강도                     |
| ------------------------ | ----------------------------------------------- |
| default                  | claude-opus-5-6 / high                          |
| coding, implementation   | claude-opus-5-6 / high                          |
| documentation            | claude-opus-5-6 / high                          |
| spec review              | gpt-6.3-astra / medium → claude-opus-5-6 / high |
| code standard review     | gpt-6.2-sol / high → claude-opus-5-6 / high     |
| shell execution          | gpt-6.2-sol / medium → claude-opus-5-6 / medium |
| Trivial mechanical edits | gpt-6.2-sol / medium → claude-opus-5-6 / medium |

### 진행자가 codex 인 경우 역할표

| 역할                     | 후보 순서: 모델 / 추론 강도                     |
| ------------------------ | ----------------------------------------------- |
| default                  | gpt-6.3-astra / medium                          |
| coding, implementation   | gpt-6.3-astra / medium                          |
| documentation            | gpt-6.3-astra / medium                          |
| spec review              | claude-opus-5-6 / high → gpt-6.3-astra / medium |
| code standard review     | claude-opus-5-6 / medium → gpt-6.2-sol / high   |
| shell execution          | gpt-6.2-sol / medium                            |
| Trivial mechanical edits | gpt-6.2-sol / medium                            |

## 하위 에이전트 실행

`orchestration` 스킬을 사용 할 수 있으면 model 과 effort level 을 지정해서 하위 에이전트를 실행한다.

아래는 예제에서 `ORCA`는 `orchestration` 스킬이 정하는 실행 파일로 바꿔 씁니다. Linux에서 Orca 터미널 밖이면 bare `orca`는 화면 낭독기를 실행합니다.

```bash
ORCA orchestration worker-start --environment local --worktree current --agent codex --model gpt-6.2-sol --effort medium --spec "<작업 내용>"
```
