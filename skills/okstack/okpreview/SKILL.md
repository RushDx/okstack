---
name: okpreview
description: >-
  작업 요청이 검토, 확인, 조사 같이 코드 변경이 필요하지 않은 작업일 때 호출 한다.
---

[new_issue_detected](../reference/new_issue_detected.md)를 아직 읽지 않았다면 먼저 읽는다.

# 검토 절차

1. `PRODUCT.md` 가 있으면 읽고 제품의 목적과 범위를 이해한다.
2. 관련 코드와 문서, `GLOSSARY.md`, ADR을 읽고 실행해서 확인/검증 가능한 것은 미리 실행해서 정보를 수집한다.
   - 검토 대상의 원본을 수정하지 않는다.
3. [codebase-design](../reference/codebase-design.md)에 따라 검토하여 사용자에게 보고한다.
4. 결정 사항이 남아 있으면 [grilling](../reference/grilling.md)을 읽고 질문한다.
   - 질문에는 현재 상황, 선택지, 선택에 따른 차이, 권장안과 그 이유를 제공한다.
5. 검토 결과를 사용자와 공유하여 구현 결정에 따라 [triage-labels](../reference/triage-labels.md) 을 참고하여 이슈 라벨을 `ready` 상태로 만든다.
