# 1. 입력·정규화 단계 요구사항

이 단계의 목적은 CSV와 PCAP의 저장 방식 차이를 제거하고 Detector Core가 동일하게 소비할 수 있는 `NormalizedEvent`를 만드는 것이다. CSV Adapter와 PCAP Adapter는 같은 출력 스키마를 구현해야 하며, 파싱 라이브러리의 객체를 다음 단계로 노출하지 않는다. AWID3 CSV의 `Label`은 이벤트에서 분리해 GroundTruth 생성 경로로만 전달한다. PCAP에는 정답이 내장돼 있다고 가정하지 않으며, 공식 annotation이나 CSV 대응 정보가 없으면 평가 가능한 데이터로 표시하지 않는다.

변환기는 원본을 수정하지 않고 chunk 또는 stream 방식으로 처리해야 한다. 각 이벤트에는 원본 파일과 행·프레임으로 돌아갈 수 있는 `source_id`, `source_record_id`를 부여한다. 여러 파일에서 `frame.number`가 반복될 수 있으므로 이를 단독 식별자로 사용하지 않는다. 시간은 `event_time`으로 정규화하되 원본의 시간대, 정밀도, 캡처 시작점을 metadata에 기록한다. 자료형 변환 실패와 결측값은 조용히 임의 값으로 치환하지 않고 null 및 품질 통계로 남긴다.

산출물은 `NormalizedEvent` Parquet, GroundTruth, schema, manifest, 품질 보고서로 구성한다. manifest에는 원본 해시, 행 수, 시간 범위, 파티션과 label 분포를 기록한다. 정규화 실행은 결정적이어야 하며 동일한 원본과 변환기 버전으로 생성한 산출물의 행 수·스키마·해시를 검증한다. 데이터 누수 방지를 위해 Label, 공격 파일명, 공식 공격 frame 범위처럼 정답을 직접 드러내는 값은 탐지용 이벤트 필드에 포함하지 않는다.

이 단계는 입력 스키마나 변환 코드가 바뀔 때만 다시 수행한다. 파라미터 튜닝 반복마다 CSV나 PCAP을 재파싱하지 않는다. 완료 조건은 CSV와 PCAP이 동일한 계약을 만족하고, Detector Core 없이도 스키마·시간 정렬·원본 추적·GroundTruth 분리를 자동 검증할 수 있는 상태다.
