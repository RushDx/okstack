# okstack

[mattpocock](https://github.com/mattpocock/skills) 스킬을 활용해 작업 절차를 정의 합니다.

okmod / okmulti

## okmod

사용자 요청을 분류해서 정해놓은 절차에 따라 작업을 수행합니다.

## okmulti

`Orca 의 ochestration skill 스킬이 미리 설치되어 있어야 합니다.`

okmod 의 확장입니다. 병렬 실행을 하기 위한 절차를 담고 있습니다. okmod 에 비해 훨씬 복잡합니다.
Orca 와 함께 작업 할 때 요청의 역할 별로 임무를 수행하는 절차를 정의 합니다.

## 공통

mattpocok 의 스킬을 활용해서 `요구 사항 검토` -> `계획 수립` -> `구현` -> `검증` 각 단계에서 반복적으로 요청하는 지침을 담고 있습니다. 각 단계를 통째로 맡기지 말고 각 단계를 아래와 같이 실행하세요.

1. /okmod 주제A 를 검토해주세요.
2. /okmod 검토된 내용을 바탕으로 구현 계획을 작성해주세요.
3. /okmod @구현 계획 A.md 를 구현 합니다.
4. 검증은 구현 단계에 포함입니다.

### 영향 범위 테스트 선택

`skills/okmod/scripts/affected_tests.py`는 CMake·Ninja·CTest 저장소에서 기준 커밋 이후 바뀐 파일에 영향받는 CTest 항목만 골라 실행 명령을 만듭니다. 병렬 작업 중 전체 테스트를 기준 검증과 최종 통합 검증으로 줄이는 데 씁니다. Python 표준 라이브러리만 씁니다.

대상 저장소를 Ninja(1.11 이상)로 빌드한 뒤, 그 저장소 안에서 실행합니다. 빌드가 작업 트리보다 오래됐으면 종료 코드 2로 끝납니다.

```bash
python3 skills/okmod/scripts/affected_tests.py --base <기준 커밋> --preset <테스트 프리셋> [--run]
```

저장소별 설정은 `<저장소>/.okmod/affected-tests.json`에 둡니다. `full`·`none`은 기본 규칙에 더할 glob 목록이고(`**`, `*`, `?`만 지원), `wrapper`는 출력 명령 앞에 붙일 실행기입니다.

```json
{ "wrapper": "scripts/build-limited.sh", "none": ["deploy/**"] }
```

시험은 `python3 -m unittest discover -s tests/okmod`로 실행합니다.

## 주의 사항

C++, Rust 같이 build 가 필요한 프로젝트에서 병렬 빌드 시 자칫 잘못하면 시스템이 멈출 수 있습니다.(WSL은 데몬이 뻗음) 게다가 더 큰 문제는 대부분 그런 상황이 오면 실행 중인 빌드가 어마어마하게 느려진다는 것입니다.

이럴 때는 리눅스의 경우 cgroup 으로 빌드 슬라이스를 나누어 빌드 시 사용 메모리를 공유 + 제한 하도록 하고, 컴파일러의 동시 진행 컴파일 수를 제한하는 것이 좋습니다. 빌드 스크립트를 만들어 슬라이스와 빌드 프로필을 지정해서 수행하라고 저장소 지침에 넣어두세요.
