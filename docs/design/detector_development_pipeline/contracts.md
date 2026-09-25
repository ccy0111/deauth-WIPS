# 단계 연결 계약

## 공통 원칙

입력 정규화기, Detector Core와 Evaluator는 서로의 내부 구현이 아니라 버전이 명시된 공개 자료구조와 함수 계약에 의존한다. 전체 실행에서는 Orchestrator가 이 공개 인터페이스를 호출하며, 단계 구현이 서로를 직접 import하지 않도록 조립 책임을 갖는다. Parquet·JSON 계약은 독립 실행을 강제하기 위한 프로세스 경계가 아니라 실험 재현과 역추적을 위한 영속 형식이다. 같은 입력·설정·코드 버전은 같은 출력을 만들어야 한다. 원본 데이터와 완료된 실험 산출물은 수정하지 않으며, 변경이 필요하면 새 버전을 생성한다. 시간은 UTC Unix epoch 초를 기본으로 저장하고 원본 시간 문자열은 추적용으로만 보존한다. MAC·IP 등 네트워크 식별자는 외부 문서와 로그에서 익명화한다.

`Label`과 GroundTruth는 평가 경로에만 존재한다. Detector Core가 받는 이벤트와 설정에는 정답이 포함되면 안 된다.

## NormalizedEvent

입력 단계가 생성하고 탐지 코어가 소비하는 공통 이벤트다. 저장 형식은 Zstandard 압축 Parquet이며, 파티션 내부는 `event_time`, `source_record_id` 순으로 정렬한다.

| 필드 | 형식 | 설명 |
|---|---|---|
| `schema_version` | string | 이벤트 스키마 버전 |
| `source_id` | string | 원본 CSV·PCAP 또는 캡처 세션 식별자 |
| `source_record_id` | string | 원본 행·프레임을 유일하게 찾는 값 |
| `event_time` | float64 | UTC Unix epoch 초 |
| `frame_type`, `frame_subtype` | nullable int | 802.11 유형·하위 유형 |
| `sa`, `da`, `bssid`, `ta`, `ra` | nullable string | 원본 주소 필드 |
| `sequence_number` | nullable int | sequence number |
| `retry`, `protected` | nullable bool | 프레임 상태 |
| `reason_code` | nullable int | 관리 프레임 reason code |
| `signal_dbm`, `channel`, `frequency` | nullable number | 무선 메타데이터 |

결측은 빈 문자열, `0` 같은 대체값이 아니라 null로 유지한다. 입력에 없는 필드는 null이며 필드 누락 자체로 실행을 중단하지 않는다.

## GroundTruth

평가기만 소비하는 별도 Parquet 또는 JSON Lines 산출물이다. 필수 필드는 `source_id`, `event_id`, `start_time`, `end_time`, `label`, `label_source`다. CSV 행 label을 시간 구간으로 변환한 기준과 PCAP annotation 출처를 metadata에 기록한다.

## DetectionConfig

탐지 코어에 주입하는 불변 JSON이다. `config_schema_version`, 네 가지 버전 식별자, Window 크기와 이동 간격, Deauth 개수 기준, burst 간격, 상태 임계값, 지속 Window 수와 활성 규칙 설정을 포함한다. 실행 전에 정규화된 JSON의 SHA-256을 `config_hash`로 계산한다. 탐지 코어는 실행 중 이 파일을 수정하지 않는다. 예측 이벤트 병합 간격은 탐지 설정이 아니라 버전이 지정된 평가 정책에 둔다.

## DetectionResult

탐지 코어가 출력하는 Parquet이다. 필수 필드는 `experiment_id`, `source_id`, `window_start`, `window_end`, `group_key`, `state`, `normalized_score`, `activated_rule_ids`, `config_hash`다. `state`는 `NORMAL`, `WARNING`, `ATTACK` 중 하나다. 판정 근거는 재평가할 수 있는 구조화된 값으로 저장하며 자유 형식 메시지만 남기지 않는다.

## EvaluationResult와 실험 산출물

평가기 출력은 `metrics.json`, `confusion-matrix.json`, 오류 사례 Parquet으로 구성한다. 실험 하나의 표준 구조는 다음과 같다.

```text
tools/detector_development_pipeline/artifacts/tuning/<split_version>/
├── run.json
├── stage-01/
│   ├── selected.json
│   └── experiments/<experiment_id>/
│       ├── config.json
│       ├── run.json
│       ├── predictions.parquet
│       ├── metrics.json
│       ├── confusion-matrix.json
│       └── errors/
│           ├── false-positives.parquet
│           └── false-negatives.parquet
├── stage-02/
├── stage-03/
├── selected-config.json
├── final-test/
└── result.json
```

`run.json`에는 상태, 시작·종료 시각, 데이터·설정·코드 해시와 실패 원인을 기록한다. 완료된 디렉터리는 덮어쓰지 않는다. 공식 실험 실행과 산출물 배치는 Orchestrator만 담당한다.
