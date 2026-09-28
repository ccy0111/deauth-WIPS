# 1. 입력 계층

## 입력

- `data/processed/awid3/deauth_selected/` 아래의 AWID3 Parquet 파일
- `splits/split-v1/assignment.csv`
- Parquet의 `Label` 열

## 출력

- `development`, `validation`, `test` 역할별 `NormalizedEvent`
- 각 이벤트와 대응하는 평가용 GroundTruth

## 주요 기능

- `assignment.csv`를 읽어 역할별 Parquet 파일을 선택하는 기능을 담당한다.
- AWID3 열을 Detector가 사용하는 `NormalizedEvent`로 변환하는 기능을 담당한다.
- `Label`을 Detector 입력에서 분리하고 Evaluator용 GroundTruth로 제공하는 기능을 담당한다.
- 이벤트를 `source_id`, `event_time`, 원본 `source_row` 기준으로 탐지기가 처리할 수 있는 순서로 제공하는 기능을 담당한다.

## AWID3 열 매핑

`assignment.csv`에서 요청한 `dataset_role`의 행만 선택하고, 각 행의 `parquet_file`을 데이터셋 루트 아래의 상대 경로로 해석한다.

| 출력 필드 | AWID3 원본 | 변환 |
|---|---|---|
| `source_id` | `assignment.csv`의 `source_id` | 문자열 그대로 사용 |
| `source_record_id` | Parquet의 `source_row` | 정수를 문자열로 변환 |
| `event_time` | `frame.time_epoch`, `frame.time` | UTC Unix epoch 초로 변환하고 아래 시간 규칙 적용 |
| `frame_type` | `wlan.fc.type` | 빈 값은 `None`, 나머지는 정수로 변환 |
| `frame_subtype` | `wlan.fc.subtype` | 빈 값은 `None`, 나머지는 정수로 변환 |
| `sa` | `wlan.sa` | 앞뒤 공백 제거 및 소문자 변환, 빈 값은 `None` |
| `da` | `wlan.da` | 앞뒤 공백 제거 및 소문자 변환, 빈 값은 `None` |
| `bssid` | `wlan.bssid` | 앞뒤 공백 제거 및 소문자 변환, 빈 값은 `None` |
| `sequence_number` | `wlan.seq` | 빈 값은 `None`, 나머지는 정수로 변환 |
| `retry` | `wlan.fc.retry` | 아래 boolean 규칙으로 변환 |
| GroundTruth `group_key` | 정규화한 `wlan.bssid` | BSSID가 없으면 `<missing>` 사용 |
| GroundTruth `label` | `Label` | `Normal` 또는 `Deauth`로 변환 |

`NormalizedEvent`와 대응하는 GroundTruth는 동일한 `source_id`, `source_record_id`, `event_time`을 사용한다. GroundTruth의 `group_key`는 Detector가 사용하는 BSSID 그룹과 동일하다. `Label`은 GroundTruth를 만든 뒤 `NormalizedEvent`에서 제외한다.

## 변환 규칙

- `event_time`은 `frame.time_epoch`을 숫자로 변환한다. `frame.time`에 `HH:MM:SS.소수부`가 있으면 `int(frame.time_epoch) + 0.소수부`를 사용해 소수 초 정밀도를 보완하고, 없으면 변환한 `frame.time_epoch`을 그대로 사용한다.
- 문자열은 앞뒤 공백을 제거한 뒤 처리한다. 빈 문자열과 결측값은 nullable 필드에서 `None`으로 변환한다.
- `retry`는 대소문자를 무시한다. `1`, `true`, `yes`, `set`은 `True`, `0`, `false`, `no`, `unset`, `not set`은 `False`, 빈 값은 `None`으로 변환한다. 그 밖의 값은 입력 오류로 처리한다.
- `Label`은 공백을 제거한 결과가 정확히 `Normal` 또는 `Deauth`여야 한다. 다른 값은 임의로 정상 처리하지 않고 입력 오류로 처리한다.
- `source_id`, `source_row`, `frame.time_epoch`, `Label`이 없거나 변환할 수 없으면 해당 파일을 조용히 건너뛰지 않고 입력 오류로 처리한다.
- 정렬은 `source_id`, `event_time`, 숫자형 `source_row` 순서로 수행한다. `source_record_id`는 정렬이 끝난 뒤 문자열로 제공한다.
