# 4. 피드백·실험 제어 단계 요구사항

Experiment Controller는 튜닝 탐색 공간에서 후보 `DetectionConfig`를 만들고 Detector Core와 Evaluator 실행을 조정하며 모든 산출물을 실험 단위로 보존한다. Detector Core의 현재 설정을 직접 덮어쓰지 않는다. 각 후보는 불변 JSON으로 생성하고 단계 번호와 정규화된 설정 hash의 앞 12자리로 `experiment_id`를 부여한다. 동일한 dataset, code, config hash의 완료 실험은 재실행하지 않으며 실패·중단 실험은 `run.json` 상태를 통해 안전하게 재개할 수 있어야 한다.

탐색 범위는 `docs/design/tools/detector_development_pipeline/rule-tuning-grid.json`을 단일 출처로 사용한다. 제약식을 통과한 조합만 만들고 전체 Cartesian product를 기본 실행하지 않는다. 먼저 Window 구조, Deauth 개수 기준과 burst 간격을 함께 탐색하고, 선택된 값에서 상태 임계값을 탐색한 뒤 지속 Window 수를 조정하는 staged grid search를 따른다. 단계마다 고정된 값과 변경된 값을 기록하고, 후보 탈락 이유를 보존한다. 병렬 실행 시에도 서로 다른 실험 디렉터리를 사용해 산출물 충돌을 방지한다.

설정 선택은 검증 세트에서만 수행한다. `rule-tuning-grid.json`의 `false_alerts_per_hour_budget`을 초과하거나 해당 지표를 계산할 수 없는 후보는 선택 대상에서 제외한다. 초기 개발 상한은 1.0회/시간이며 운영 배치 전 실제 요구사항으로 다시 버전 관리한다. 예산 안의 후보 중 `event_recall`을 최대화하며, 동률이면 event F1, Window F1, 탐지 지연 순으로 비교한다. 오탐 예산이 없으면 무제한으로 간주하지 않고 설정 선택을 실패시킨다.

3단계에서 선택된 설정은 별도 `selected-config.json`으로 복사하고 원본 실험 설정을 유지한다. 별도의 최종 validation 재실행 없이 해당 설정을 테스트 세트에서 한 번만 평가한다. 테스트 결과는 새 후보 생성에 사용하지 않으며, 테스트를 보고 수정하면 새 split·threshold 버전으로 실험을 다시 시작한다. 완료 조건은 임의 실험의 설정, 데이터, 코드, 예측과 지표를 역추적하고 동일 조건으로 재현할 수 있는 상태다.
