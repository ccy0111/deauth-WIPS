# 단계 연결 계약

입력 정규화기, Detector Core와 Evaluator는 서로의 내부 구현을 참조하지 않고 버전이 지정된 공개 자료구조와 함수 계약에만 의존한다. 각 모듈은 다른 단계 없이 독립적으로 구현하고 테스트할 수 있어야 한다.

Orchestrator는 각 모듈의 공개 인터페이스를 호출하고 단계 사이의 데이터를 전달하는 조립 책임만 가진다. 개별 모듈의 내부 처리 방식이나 비공개 자료구조에 의존하지 않는다.

정확한 필드, 자료형, 필수 여부, null 허용 여부와 값 제약은 [`schemas/`](schemas/)의 JSON Schema를 단일 원본으로 사용한다.

| 계약 | 생산자 | 소비자 | 스키마 |
|---|---|---|---|
| 정규화 이벤트 | Input Adapter | Detector Core | [`normalized-event.schema.json`](schemas/normalized-event.schema.json) |
| 평가 정답 | Input Adapter | Evaluator | [`ground-truth.schema.json`](schemas/ground-truth.schema.json) |
| 탐지 설정 | Experiment Controller | Detector Core | [`detection-config.schema.json`](schemas/detection-config.schema.json) |
| 탐지 결과 | Detector Core | Evaluator | [`detection-result.schema.json`](schemas/detection-result.schema.json) |
| 평가 정책 | Orchestrator | Evaluator | [`evaluation-policy.schema.json`](schemas/evaluation-policy.schema.json) |
| 평가 결과 | Evaluator | Experiment Controller | [`evaluation-result.schema.json`](schemas/evaluation-result.schema.json) |
| 실험 실행 기록 | Orchestrator | Experiment Controller | [`experiment-run.schema.json`](schemas/experiment-run.schema.json) |
| 데이터 분할 배정 | Dataset Generator | Input Adapter·Orchestrator | [`dataset-assignment.schema.json`](schemas/dataset-assignment.schema.json) |
