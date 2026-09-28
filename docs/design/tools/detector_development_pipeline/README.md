# 탐지기 개발 파이프라인 설계

이 디렉터리는 Deauthentication 기반 flooding·DoS 탐지기의 파라미터 조합을 탐색하는 오프라인 개발 파이프라인을 정의한다.

파이프라인은 Input, Detector Core, Evaluator, Feedback의 4개 계층과 이들을 반복 실행하는 Orchestration Capsule로 구성한다. 각 계층은 입력과 출력으로 연결되며 Orchestration Capsule이 전체 실행 순서를 관리한다.

읽는 순서:

1. [`contracts.md`](contracts.md): 모듈 연결 원칙과 공개 JSON Schema 목록
2. [`01-input.md`](01-input.md): 입력·정규화 단계 요구사항
3. [`02-detector-core.md`](02-detector-core.md): 독립 탐지 코어 요구사항
4. [`03-evaluator.md`](03-evaluator.md): 출력 검증 단계 요구사항
5. [`04-feedback.md`](04-feedback.md): 후보 결과 저장·비교·선택 계층
6. [`05-orchestration.md`](05-orchestration.md): 전체 파라미터 탐색을 한 번에 실행하는 캡슐

```text
Orchestration Capsule
    ├─ Input: validation 데이터와 GroundTruth 준비
    ├─ Stage 1: Window와 burst 파라미터 탐색
    │    └─ Detector → Evaluator → Feedback
    ├─ Stage 2: 상위 5개 조합에서 상태 임계값 탐색
    │    └─ Detector → Evaluator → Feedback
    ├─ Stage 3: 상위 3개 조합에서 ATTACK 후보 수 기준 탐색
    │    └─ Detector → Evaluator → Feedback
    ├─ Feedback: 최종 DetectorParams 선택
    └─ 선택된 설정을 test에서 한 번 평가
```

`development`는 규칙 개발과 디버깅에 사용한다. 파라미터 탐색과 선택은 `validation`에서 수행하고, 선택된 설정은 `test`에서 한 번 평가한다.
