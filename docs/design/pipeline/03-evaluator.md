# 3. 출력 검증 단계 요구사항

Evaluator는 `DetectionResult`와 별도로 보관된 GroundTruth를 결합해 성능을 계산한다. Detector Core를 호출하거나 파라미터를 변경하지 않으며, 이미 생성된 결과를 반복 평가할 수 있어야 한다. 결합 키는 `source_id`와 시간 범위 또는 안정적인 원본 식별자를 사용한다. Window 정답 부여, 이벤트 병합, 경계 구간과 label 불명 구간 처리 정책은 평가 설정으로 버전 관리한다. 평가 전에 데이터 split과 결과의 dataset hash가 일치하는지 확인한다.

평가는 Window와 Event 두 단위로 수행한다. Window 단위로 Precision, Recall, F1과 confusion matrix를 만들고, Event 단위로 Precision, Recall, F1, 정상 관찰 시간당 오탐, 탐지 지연의 중앙값과 95 percentile을 계산한다. 하나의 공격에서 반복된 ATTACK Window를 여러 성공으로 중복 계산하지 않는다. `WARNING`은 기본적으로 판단 보류로 취급해 decision coverage와 warning rate를 기록하고, 별도 관점으로 WARNING을 NORMAL 또는 ATTACK으로 매핑한 민감도 결과를 함께 낼 수 있다. 어떤 매핑을 대표 지표로 사용했는지 반드시 남긴다.

분모가 0인 지표는 임의로 0이나 1로 두지 않고 null과 사유를 기록한다. 프레임 수가 많은 공격이 결과를 지배하지 않도록 이벤트 지표를 별도로 유지한다. 오류 사례는 원본으로 역추적 가능한 최소 키와 판정 근거를 포함한 Parquet으로 저장하되 외부 보고용 출력에서는 네트워크 식별자를 익명화한다.

개발·검증·테스트 결과를 섞지 않는다. 검증 지표는 파라미터 선택에 사용할 수 있지만 테스트 지표는 최종 확정 설정을 한 번 평가하는 용도다. 완료 조건은 동일한 결과와 평가 설정에서 동일한 metrics를 만들고, 모든 수치를 confusion matrix 또는 이벤트 대응표로 재계산할 수 있는 상태다.
