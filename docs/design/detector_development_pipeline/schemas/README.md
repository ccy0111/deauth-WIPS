# 공개 데이터 스키마

이 디렉터리의 JSON Schema는 탐지기 개발 파이프라인 모듈 사이에서 교환하는 공개 데이터의 단일 명세다. 각 파일은 JSON 객체 또는 JSON으로 표현한 레코드 한 건을 정의한다. Parquet과 CSV는 동일한 필드명, 자료형, 필수 여부와 null 제약을 적용한다.

| 파일 | 정의 대상 |
|---|---|
| [`normalized-event.schema.json`](normalized-event.schema.json) | 정답을 제외한 정규화 패킷 이벤트 |
| [`ground-truth.schema.json`](ground-truth.schema.json) | 평가 전용 정답 구간 |
| [`detection-config.schema.json`](detection-config.schema.json) | 탐지 코어에 주입하는 불변 설정 |
| [`detection-result.schema.json`](detection-result.schema.json) | Window별 탐지 상태와 판정 근거 |
| [`evaluation-policy.schema.json`](evaluation-policy.schema.json) | Window·Event 평가 방식 |
| [`evaluation-result.schema.json`](evaluation-result.schema.json) | 성능 지표, 혼동 행렬과 오류 사례 |
| [`experiment-run.schema.json`](experiment-run.schema.json) | 실험 상태와 재현 정보 |
| [`dataset-assignment.schema.json`](dataset-assignment.schema.json) | split의 source별 역할 배정 레코드 |
