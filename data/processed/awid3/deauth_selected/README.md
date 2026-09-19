# AWID3 deauthentication subset

AWID3의 Deauth 구간에서 탐지 규칙 개발과 평가에 필요한 열을 선별한 가공 데이터셋이다.

- `parquet/`: Zstandard 압축 Parquet 파티션
- `metadata/schema.json`: 선택한 열, 출력 형식, 전체 행 수
- `metadata/manifest.csv`: 원본 파일과 각 파티션의 대응 및 레이블 분포
- `metadata/label_counts.csv`: 전체 레이블 집계

`Label`은 평가용 정답으로만 사용하고 탐지 규칙의 입력으로 사용하지 않는다. MAC 주소 등 네트워크 식별자가 포함될 수 있으므로 로그와 문서에는 익명화한 값만 기록한다.
