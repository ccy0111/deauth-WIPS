# 탐지 규칙 개발 파이프라인 설계

이 디렉터리는 발표나 결과 보고가 아니라, 구현을 담당하는 개발자와 코딩 에이전트가 따라야 할 설계 요구사항을 기록한다. 각 단계는 파일과 명시적 자료구조를 경계로 독립 실행할 수 있어야 한다.

읽는 순서:

1. [`contracts.md`](contracts.md): 단계 연결 규약과 공통 산출물
2. [`01-input.md`](01-input.md): 입력·정규화 단계 요구사항
3. [`02-detector-core.md`](02-detector-core.md): 독립 탐지 코어 요구사항
4. [`03-evaluator.md`](03-evaluator.md): 출력 검증 단계 요구사항
5. [`04-feedback.md`](04-feedback.md): 실험 기록·파라미터 탐색 단계 요구사항
6. [`rule-tuning-grid.json`](rule-tuning-grid.json): 1차 이산 파라미터 탐색 범위와 조합 제약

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
