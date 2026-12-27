---
name: okissue
description: >-
  사용자 요청의 대상이 이슈일 때, 이슈를 처리하는 절차를 정의한다.
---

[new_issue_detected](../reference/new_issue_detected.md)를 아직 읽지 않았다면 먼저 읽는다.

# 이슈 처리 절차

1. 검토: `okpreview` 스킬을 호출하여 이슈를 검토한다.
2. 구현: `okimpl` 스킬을 호출하여 이슈를 구현한다.
