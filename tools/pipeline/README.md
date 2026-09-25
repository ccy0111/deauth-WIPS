# 독립 실행형 규칙 개발 파이프라인

이 디렉터리는 `docs/design/pipeline/`의 파일 계약을 구현하는 개발 도구를 둔다. 각 단계는 다른 단계의 내부 모듈을 import하지 않고 Parquet·JSON 산출물로 연결한다.

- `input/`: CSV·PCAP 입력을 `NormalizedEvent`와 GroundTruth로 변환
- `detector/`: 설정을 주입받아 `DetectionResult` 생성
- `evaluator/`: DetectionResult와 GroundTruth를 비교해 평가 산출물 생성
- `feedback/`: 이산 탐색 후보 생성, 실험 이력 관리, 검증 결과 기반 설정 선택

실제 서비스 런타임으로 승격할 코드는 인터페이스가 확정된 뒤 `src/`로 이동한다. 현재 도구는 AWID3 기반 규칙 개발과 재현 가능한 파라미터 탐색에 한정한다.
