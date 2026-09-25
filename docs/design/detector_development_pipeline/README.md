# 탐지기 개발 파이프라인 설계

이 디렉터리는 서비스 전체 데이터 흐름이 아니라 탐지 규칙을 만들고, 검증하고, 파라미터를 선택하는 오프라인 개발 절차만 정의한다. 이후 수집·저장·알림 등 다른 개발 파이프라인이 추가되더라도 의미가 겹치지 않도록 이 범위를 `detector_development_pipeline`으로 명명한다.

발표나 결과 보고가 아니라, 구현을 담당하는 개발자와 코딩 에이전트가 따라야 할 설계 요구사항을 기록한다. 입력 정규화기, Detector Core와 Evaluator는 서로의 내부 구현을 참조하지 않고 공개 자료구조와 함수 계약만 사용하며 각각 독립적으로 테스트할 수 있어야 한다. 실제 전체 실행은 Orchestrator가 세 모듈의 공개 인터페이스를 같은 프로세스에서 호출해 조립한다. Parquet·JSON은 모듈 사이의 유일한 호출 수단이 아니라 재현과 추적을 위한 영속 산출물 계약이다.

읽는 순서:

1. [`contracts.md`](contracts.md): 단계 연결 규약과 공통 산출물
2. [`01-input.md`](01-input.md): 입력·정규화 단계 요구사항
3. [`02-detector-core.md`](02-detector-core.md): 독립 탐지 코어 요구사항
4. [`03-evaluator.md`](03-evaluator.md): 출력 검증 단계 요구사항
5. [`04-feedback.md`](04-feedback.md): 실험 기록·파라미터 탐색 단계 요구사항
6. [`rule-tuning-grid.json`](rule-tuning-grid.json): 1차 이산 파라미터 탐색 범위와 조합 제약
7. [`evaluation-policy-v1.json`](evaluation-policy-v1.json): 탐색과 분리해 고정한 Window·Event 평가 기준

파이프라인은 최초 입력 준비와 반복 튜닝을 분리한다.

```text
최초 또는 입력 스키마 변경 시:
CSV / PCAP + annotation
        -> Input Adapter
        -> NormalizedEvent + GroundTruth

반복 튜닝 시:
NormalizedEvent + DetectionConfig
        -> Detector Core
        -> DetectionResult
        -> Evaluator + GroundTruth
        -> EvaluationResult
        -> Experiment Controller
        -> 다음 DetectionConfig
```

테스트 세트 평가는 피드백 반복문 밖에서 한 번만 수행한다.
