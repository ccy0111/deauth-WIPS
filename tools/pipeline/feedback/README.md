# Feedback Experiment Controller

`feedback_controller.py`는 `docs/design/pipeline/rule-tuning-grid.json`을 읽어 단계별 후보 설정을 만들고, 불변 실험 디렉터리를 생성하며, 검증 결과에서 다음 설정을 선택한다. Detector나 Evaluator 구현을 import하지 않는다.

```bash
python3 tools/pipeline/feedback/feedback_controller.py generate \
  --stage 1 \
  --experiments-dir artifacts/experiments

python3 tools/pipeline/feedback/feedback_controller.py select \
  --experiments-dir artifacts/experiments \
  --false-alerts-budget 1.0 \
  --output artifacts/selected-config.json
```

2·3단계 후보를 만들 때는 이전 단계가 선택한 설정을 `--base-config`로 전달한다. `select`는 `metrics.json`의 `dataset_role`이 `validation`인 완료 실험만 사용하며 테스트 결과를 튜닝에 사용하지 않는다.
