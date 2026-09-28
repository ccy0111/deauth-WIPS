# 3. Evaluator 계층

## 입력

- `DetectionResult`
- GroundTruth
- `DetectorParams`

## 출력

- `EvaluationResult`

## 주요 기능

- Window별 탐지 결과와 GroundTruth를 비교하는 기능을 담당한다.
- 같은 `source_id`, `window_start`, `window_end`의 BSSID별 결과를 하나의 전역 Window로 합치는 기능을 담당한다. 하나라도 `ATTACK`이면 전역 `ATTACK`, 그다음은 `WARNING`, 모두 정상이면 `NORMAL`로 본다.
- 같은 `source_id`의 Window 안에 `Deauth` GroundTruth가 하나 이상 있으면 `group_key`와 관계없이 실제 공격 Window로 판단하는 기능을 담당한다.
- Window와 GroundTruth의 시간 비교는 `window_start <= event_time <= window_end`인 양끝 포함 구간을 사용한다.
- `ATTACK`만 공격 예측으로 보고, `WARNING`은 혼동행렬에서 `NORMAL` 예측으로 처리하는 기능을 담당한다.
- `WARNING` 개수와 비율을 계산하는 기능을 담당한다.
- TP, TN, FP, FN과 Precision, Recall, F1을 계산하는 기능을 담당한다.
- 사용한 `DetectorParams`와 계산한 지표를 `EvaluationResult`로 제공하는 기능을 담당한다.

GroundTruth의 `group_key`는 현재 평가에는 사용하지 않지만 이후 BSSID별 차단·예방 평가를 위해 유지한다.

한 Window 안에 `Normal`과 `Deauth` GroundTruth가 함께 있을 수 있다. 이 경우 `Deauth`가 하나라도 있으므로 실제 공격 Window로 평가한다.

## 계산 규칙

- `evaluated_windows`는 BSSID별 결과를 합친 전역 Window 수이며 `TP + TN + FP + FN`과 같다.
- `warning_count`는 BSSID별 결과를 합친 뒤 전역 상태가 `WARNING`인 Window 수다.
- `precision = TP / (TP + FP)`, `recall = TP / (TP + FN)`, `f1 = 2TP / (2TP + FP + FN)`, `warning_rate = warning_count / evaluated_windows`로 계산한다.
- 각 지표의 분모가 0이면 해당 값을 `null`로 기록한다.
