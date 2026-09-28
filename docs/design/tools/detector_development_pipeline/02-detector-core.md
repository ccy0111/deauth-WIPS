# 2. Detector Core 계층

## 입력

- `NormalizedEvent`
- `DetectorParams`

## 출력

- Window별 `DetectionResult`

## 주요 기능

- 정규화된 이벤트를 설정된 크기와 겹침을 가진 시간 Window로 묶는 기능을 담당한다.
- `source_id`와 `bssid` 조합별로 Window 점수를 계산하고, 최종 공격 확정은 `source_id` 단위로 관리하는 기능을 담당한다.
- 탐지 규칙은 `deauth.burst_count` 하나를 사용하며 규칙 선택이나 가중치 튜닝은 하지 않는다.
- Deauthentication 프레임의 retry를 중복 제거하고 burst 크기를 계산하는 기능을 담당한다.
- `deauth_count_threshold`와 `burst_gap_seconds`를 사용해 `deauth.burst_count` 규칙 점수를 계산하는 기능을 담당한다.
- `warning_threshold`, `attack_threshold`, `attack_count_threshold`를 사용해 `NORMAL`, `WARNING`, `ATTACK` 상태를 결정하는 기능을 담당한다.
- 상태, 점수와 판단 근거를 `DetectionResult`로 제공하는 기능을 담당한다.

각 `source_id`의 첫 Window는 Detector가 해당 Capture Session의 첫 이벤트를 받은 시각부터 시작한다. 이후 Window는 `window_stride`만큼 이동하며 `window_start <= event_time <= window_end`인 양끝 포함 구간으로 처리한다. 입력은 `event_time`, `source_record_id` 순서로 도착한다고 가정하고, 현재 시각이 `window_end`를 지난 Window부터 결과를 확정한다. source 입력이 끝나면 이벤트가 남은 Window를 모두 확정한다.

이벤트가 하나 이상 들어온 Window만 출력한다. Window 안에 등장한 각 BSSID마다 `DetectionResult` 하나를 만들며, Deauthentication 프레임이 없는 그룹도 0점의 `NORMAL` 결과를 출력한다. BSSID가 없는 이벤트의 `group_key`는 `<missing>`으로 통일한다. 완전히 비어 있는 Window와 현재 Window에 등장하지 않은 과거 BSSID의 결과는 만들지 않는다.

## 판정 단계

Detector는 다음 세 단계의 규칙을 순서대로 적용한다.

| 단계 | 규칙 | 사용하는 파라미터 | 기능 |
|---:|---|---|---|
| 1 | Deauthentication burst 점수 | `window_size`, `window_stride`, `deauth_count_threshold`, `burst_gap_seconds` | Window 안의 프레임을 burst로 묶고 가장 큰 burst를 0~1 점수로 변환한다. |
| 2 | 상태 임계값 | `warning_threshold`, `attack_threshold` | 점수를 `NORMAL`, `WARNING`, `ATTACK` 후보로 구분한다. |
| 3 | 전역 공격 확정 | `attack_count_threshold` | 같은 `source_id`에서 최근 1초 안에 발생한 ATTACK 후보 수가 기준 이상이면 최종 `ATTACK`으로 판정한다. |

### 1단계: Deauthentication burst 점수

Deauthentication 프레임은 `frame_type == 0`이고 `frame_subtype == 12`인 이벤트다. GroundTruth의 `Label`은 Detector에 전달되지 않으며 이 판정에 사용하지 않는다.

retry 중복 제거는 각 Window와 `group_key` 안에서 독립적으로 수행한다. Deauthentication 프레임을 시간순으로 보면서 `(sa, da, bssid, sequence_number)`가 앞서 등장했고 현재 프레임의 `retry`가 `True`이면 현재 프레임을 중복으로 제거한다. 서명의 필드 중 하나라도 `None`이면 확실한 중복으로 보지 않고 유지한다. 겹치는 Window는 각자 포함한 프레임으로 중복 제거를 다시 계산한다.

`raw_deauth_count`는 제거 전 프레임 수, `deduplicated_deauth_count`는 제거 후 프레임 수, `duplicate_retry_count`는 두 값의 차이, `maximum_burst_count`는 가장 큰 burst의 프레임 수다.

중복 제거 후 인접 프레임의 시간 차이가 `burst_gap_seconds` 이하이면 같은 burst로 묶는다. 가장 큰 burst의 프레임 수를 사용해 다음 점수를 계산한다. Deauthentication 프레임이 없으면 모든 evidence 개수와 점수는 0이다.

```text
score = min(maximum_burst_count / deauth_count_threshold, 1.0)
```

### 2단계: 상태 임계값

| 점수 조건 | 중간 판정 |
|---|---|
| `score < warning_threshold` | `NORMAL` |
| `warning_threshold <= score < attack_threshold` | `WARNING` |
| `score >= attack_threshold` | `ATTACK` 후보 |

### 3단계: 전역 공격 확정

먼저 같은 Window의 모든 BSSID에 대해 1·2단계를 끝낸다. 그다음 해당 Window의 ATTACK 후보를 한꺼번에 같은 `source_id`의 집계에 추가한다. BSSID 처리 순서에 따라 결과가 달라지지 않도록 후보 하나씩 최종 판정하지 않는다.

집계에는 `group_key`와 관계없이 ATTACK 후보의 `window_end`를 사용한다. 현재 `window_end`를 기준으로 `window_end - 1.0 <= candidate_time <= window_end`인 후보 수가 `attack_count_threshold` 이상이면 현재 Window의 ATTACK 후보를 최종 `ATTACK`으로 판정하고, 부족하면 `WARNING`으로 판정한다. 2단계에서 `NORMAL` 또는 일반 `WARNING`이었던 결과는 그대로 유지한다. `source_id`가 바뀌면 집계 상태를 공유하지 않는다.

집계 시간인 `attack_count_window_seconds`는 `1.0`초로 고정하며 튜닝하지 않는다. 이 값은 실제 사용자의 알림 경험을 바탕으로 제품에서 조정할 운영 설정이다. `group_key`는 현재의 전역 공격 확정에는 사용하지 않지만, 이후 BSSID별 차단·예방 기능에서 활용할 수 있도록 `DetectionResult`에 유지한다.
