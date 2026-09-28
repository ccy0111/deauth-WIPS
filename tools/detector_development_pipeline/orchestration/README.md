# Orchestration Capsule

Input, Detector, Evaluator와 Feedback을 호출해 3단계 파라미터 탐색과 최종 test 평가를 실행한다.

AWID3 Parquet 입력을 읽으려면 실행 환경에 `pyarrow`가 필요하다.

```bash
python3 -m tools.detector_development_pipeline.orchestration \
  data/processed/awid3/deauth_selected \
  data/processed/awid3/deauth_selected/splits/split-v1/assignment.csv \
  tuning-result
```

실행은 validation에서 `246 → 상위 5`, `85 → 상위 3`, `12 → 최종 1` 순서로 후보를 선택한 뒤, 최종 설정을 test에서 한 번 평가한다. 반환값은 최종 test의 `EvaluationResult`다.
