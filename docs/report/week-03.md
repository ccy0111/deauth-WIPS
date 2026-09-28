# 3주차 - 탐지기 파라미터 튜너 구현

## 0. 목차

1. [목표](#1-목표)
2. [파라미터 튜너 구조](#2-파라미터-튜너-구조)
3. [아키텍쳐간 데이터 계약](#3-아키텍쳐간-데이터-계약)
4. [아키텍쳐 상세](#4-아키텍쳐-상세)
   - [4.1 입력 정규화 아키텍쳐](#41-입력-정규화-아키텍쳐)
   - [4.2 규칙 기반 공격 탐지 아키텍쳐](#42-규칙-기반-공격-탐지-아키텍쳐)
   - [4.3 출력 검증 아키텍쳐](#43-출력-검증-아키텍쳐)
   - [4.4 파라미터 튜닝 및 결과 관리 아키텍쳐](#44-파라미터-튜닝-및-결과-관리-아키텍쳐)
   - [4.5 오케스트레이션 캡슐](#45-오케스트레이션-캡슐)
5. [튜닝 대상 파라미터](#5-튜닝-대상-파라미터)
   - [5.1 시간 Window와 Deauth burst 구성](#51-시간-window와-deauth-burst-구성)
   - [5.2 상태 판정 임계값](#52-상태-판정-임계값)
   - [5.3 공격 상태 확정](#53-공격-상태-확정)
6. [유효 파라미터 조합과 단계별 탐색](#6-유효-파라미터-조합과-단계별-탐색)
7. [구현 및 문서 디렉토리 구조](#7-구현-및-문서-디렉토리-구조)
8. [현재 한계와 다음 작업](#8-현재-한계와-다음-작업)

## 1. 목표

실제 시스템에서 사용할 Deauthentication 공격 탐지 규칙을 개발하고, 여러 하이퍼 파라미터 조합을 반복 평가할 수 있는 개발 파이프라인을 구현한다.

| 목표 | 내용 |
|---|---|
| 입력 준비 | 가공된 AWID3 데이터를 탐지용 이벤트와 평가용 정답으로 분리한다. |
| 규칙 개발 | Deauthentication burst를 이용해 Window별 상태를 판단한다. |
| 성능 검증 | 탐지 결과를 GroundTruth와 비교해 혼동행렬 기반 지표를 계산한다. |
| 파라미터 탐색 | 관련 파라미터를 세 Stage로 나누어 후보를 비교한다. |
| 전체 실행 | 한 번의 실행으로 validation 탐색과 최종 test 평가를 완료한다. |

## 2. 파라미터 튜너 구조

파이프라인은 네 개의 처리 계층과 이를 반복 실행하는 Orchestration Capsule로 구성한다.

| 계층 | 역할 |
|---|---|
| Input | 가공된 AWID3 데이터를 `NormalizedEvent`와 `GroundTruth`로 읽는 역할이다. |
| Detector Core | 시간 Window마다 탐지 규칙을 실행하고 상태를 출력하는 역할이다. |
| Evaluator | 탐지 결과와 정답을 비교해 평가 지표를 계산하는 역할이다. |
| Feedback | 후보 결과를 저장하고 평가 순위에 따라 다음 후보를 선택하는 역할이다. |
| Orchestration Capsule | 네 계층을 Stage별로 반복 실행하고 최종 설정을 test에서 평가하는 역할이다. |

```mermaid
flowchart TD
    A[가공된 AWID3 데이터] --> B[Input]
    B -->|NormalizedEvent| C[Detector Core]
    B -->|GroundTruth| D[Evaluator]
    E[Orchestration Capsule] -->|DetectorParams| C
    C -->|DetectionResult| D
    D -->|EvaluationResult| F[Feedback]
    F -->|다음 Stage 후보| E
    F -->|최종 후보| G[Test 1회 평가]
```

`development` 데이터는 규칙 개발과 디버깅에 사용한다. 후보 탐색과 선택은 `validation` 데이터에서 수행하고, 선택된 설정은 `test` 데이터에서 한 번만 평가한다.

## 3. 아키텍쳐간 데이터 계약

계층은 공통 모델과 JSON Schema로 연결된다.

| 계약 | 생산자 | 소비자 | 역할 |
|---|---|---|---|
| `NormalizedEvent` | Input | Detector Core | 라벨을 제외한 패킷 이벤트 |
| `GroundTruth` | Input | Evaluator | 패킷 이벤트의 실제 라벨 |
| `DetectorParams` | Orchestration Capsule | Detector Core, Evaluator | 탐지에 사용할 일곱 개 파라미터 |
| `DetectionResult` | Detector Core | Evaluator | BSSID와 Window별 상태, 점수, 판단 근거 |
| `EvaluationResult` | Evaluator | Feedback | 파라미터와 혼동행렬 기반 평가 결과 |

정확한 필드는 [`contracts.md`](../design/tools/detector_parameter_tuner/contracts.md)와 [`schemas/`](../design/tools/detector_parameter_tuner/schemas/)에서 관리한다. `DetectorParams`는 별도 스키마 대신 공통 Python 모델로 전달하며, 평가 결과 안에도 같은 값을 기록한다.

## 4. 아키텍쳐 상세

### 4.1 입력 정규화 아키텍쳐

Input 계층은 가공된 AWID3 Parquet과 데이터 분할 정보를 읽어 `development`, `validation`, `test` 데이터를 준비한다. 원본의 `Label`은 탐지 입력에서 제거하고 별도의 `GroundTruth`로 전달한다.

### 4.2 규칙 기반 공격 탐지 아키텍쳐

Detector Core는 `frame_type=0`, `frame_subtype=12`인 Deauthentication 프레임을 골라 retry 중복을 제거하고, 시간상 인접한 프레임을 burst로 묶는다. 가장 큰 burst 크기로 다음 점수를 계산한다.

```text
score = min(maximum_burst_count / deauth_count_threshold, 1.0)
```

| 단계 | 규칙 | 결과 |
|---:|---|---|
| 1 | Window 안에서 가장 큰 Deauthentication burst를 계산한다. | 0~1 점수 |
| 2 | 점수를 `warning_threshold`, `attack_threshold`와 비교한다. | `NORMAL`, `WARNING`, `ATTACK` 후보 |
| 3 | 같은 source에서 최근 1초 동안 발생한 후보 수를 확인한다. | 최종 `ATTACK` 또는 `WARNING` |

탐지 결과는 BSSID별 `group_key`를 유지하지만, 최종 공격 상태는 출발지와 BSSID를 구분하지 않고 같은 `source_id` 전체에서 확정한다.

### 4.3 출력 검증 아키텍쳐

Evaluator는 같은 source와 시간 범위의 BSSID별 결과를 하나의 전역 Window로 합친 뒤 GroundTruth와 비교한다. 하나라도 `ATTACK`이면 공격 예측으로 보고, `WARNING`은 혼동행렬에서 정상 예측으로 처리한다. GroundTruth는 Window 안에 `Deauth`가 하나라도 있으면 실제 공격으로 본다.

| 지표 | 의미 |
|---|---|
| TP | 공격 Window를 공격으로 탐지한 수 |
| TN | 정상 Window를 정상으로 판단한 수 |
| FP | 정상 Window를 공격으로 잘못 판단한 수 |
| FN | 공격 Window를 놓친 수 |
| Precision | 공격이라고 판단한 결과 중 실제 공격의 비율 |
| Recall | 실제 공격 중 탐지한 비율 |
| F1 | Precision과 Recall의 조화평균 |
| WARNING 비율 | 최종 판정을 보류한 Window의 비율 |

후보 순위는 F1이 높은 순서, Recall이 높은 순서, 후보 번호가 낮은 순서로 결정한다. 나머지 지표는 결과 확인과 디버깅에 사용한다.

### 4.4 파라미터 튜닝 및 결과 관리 아키텍쳐

Feedback 계층은 각 후보의 `EvaluationResult`를 JSON으로 저장하고, 동일한 평가 순위로 후보를 정렬해 Stage별 상위 후보를 선택한다. 별도의 해시 ID나 실행 메타데이터를 만들지 않고 결과 안의 `detector_params`로 조합을 확인한다.

### 4.5 오케스트레이션 캡슐

Orchestration Capsule은 Input을 한 번 호출한 뒤 Detector, Evaluator, Feedback을 후보 수만큼 반복한다. Stage 1에서 상위 5개, Stage 2에서 상위 3개, Stage 3에서 최종 1개를 선택하고, 마지막 후보만 test 데이터에서 평가한다.

## 5. 튜닝 대상 파라미터

### 5.1 시간 Window와 Deauth burst 구성

| 파라미터 | 의미 | 후보 값 |
|---|---|---|
| `window_size` | 한 번에 관찰하는 시간 범위 | 0.25, 0.5, 1, 2, 5, 10초 |
| `window_stride` | 다음 Window가 시작되는 간격 | Window 조합에 따라 결정 |
| `deauth_count_threshold` | burst 점수가 1.0에 도달하는 프레임 수 | 3, 5, 8, 10, 15, 20 |
| `burst_gap_seconds` | 같은 burst로 묶을 최대 시간 간격 | 0.1, 0.25, 0.5, 1, 2초 |

`window_size`와 `window_stride`는 다음 조합만 탐색한다.

| `window_size` | `window_stride` | 겹침 |
|---:|---:|---:|
| 0.25 | 0.125 | 50% |
| 0.5 | 0.25 | 50% |
| 0.5 | 0.5 | 없음 |
| 1 | 0.5 | 50% |
| 1 | 1 | 없음 |
| 2 | 1 | 50% |
| 2 | 2 | 없음 |
| 5 | 1 | 80% |
| 5 | 2.5 | 50% |
| 10 | 5 | 50% |

### 5.2 상태 판정 임계값

| 파라미터 | 의미 | 후보 값 |
|---|---|---|
| `warning_threshold` | `WARNING`이 시작되는 최소 점수 | 0.3, 0.4, 0.5, 0.6, 0.7 |
| `attack_threshold` | `ATTACK` 후보가 시작되는 최소 점수 | 0.6, 0.7, 0.8, 0.9 |

### 5.3 공격 상태 확정

| 파라미터 | 의미 | 후보 값 |
|---|---|---|
| `attack_count_threshold` | 같은 source에서 최근 1초 안에 필요한 ATTACK 후보 수 | 1, 2, 3, 5 |

집계 범위인 `attack_count_window_seconds`는 1초로 고정한다. 이는 데이터 튜닝 대상이 아니라 실제 알림 경험에 따라 조정할 제품 설정이다.

## 6. 유효 파라미터 조합과 단계별 탐색

다음 조건을 만족하지 않는 조합은 실행 전에 제외한다.

| 조건 | 의미 |
|---|---|
| `window_stride <= window_size` | Window 사이에 관찰 공백이 없어야 한다. |
| `warning_threshold < attack_threshold` | 상태 점수 구간이 올바른 순서여야 한다. |
| `burst_gap_seconds <= window_size` | burst 간격을 한 Window 안에서 관찰할 수 있어야 한다. |
| `attack_count_threshold >= 1` | 공격 확정에 필요한 후보 수가 유효해야 한다. |

탐색은 관련 파라미터를 세 Stage로 나누어 수행한다.

| Stage | 탐색 대상 | 고정값 또는 입력 | 다음 단계 |
|---:|---|---|---:|
| 1 | Window와 burst 파라미터 | 임계값 기본값 | 상위 5개 |
| 2 | WARNING과 ATTACK 임계값 | Stage 1의 5개 후보 | 상위 3개 |
| 3 | ATTACK 후보 수 기준 | Stage 2의 3개 후보 | 최종 1개 |

Stage 1은 246개, Stage 2는 85개, Stage 3은 12개 후보를 평가해 총 343회 실행한다.

## 7. 구현 및 문서 디렉토리 구조

```text
tools/detector_parameter_tuner/
├── models.py
├── input/
├── detector/
├── evaluator/
├── feedback/
├── orchestration/
└── tuning-result/
    ├── stage-01-window-and-burst/
    ├── stage-02-thresholds/
    ├── stage-03-attack-count/
    └── final-test.json

docs/design/tools/detector_parameter_tuner/
├── README.md
├── contracts.md
├── 01-input.md
├── 02-detector-core.md
├── 03-evaluator.md
├── 04-feedback.md
├── 05-orchestration.md
└── schemas/
```

현재 구현은 규칙 개발용 도구이므로 `tools/detector_parameter_tuner/`에 둔다. 실제 시스템에 사용할 규칙과 인터페이스가 확정되면 필요한 부분을 `src/`로 옮길 수 있다.

## 8. 현재 한계와 다음 작업

이번 주 결과물은 규칙 개발과 파라미터 탐색을 위한 뼈대와 첫 번째 burst 규칙이다. 아직 완성된 Deauthentication 탐지기는 아니다.

| 구분 | 현재 상태 | 다음 작업 |
|---|---|---|
| 실제 탐지 규칙 | 첫 번째 Burst 발생량 규칙 구현 완료 | 연속 점수 방식 반영 후 Grid 탐색으로 파라미터 선정 |
| 대용량 입력 | 파싱은 순차 처리하지만 쓰기 전 메모리에 축적 | 배치 단위 Parquet 기록기 추가 |
| 오탐 예산 | 초기 개발 상한 1.0회/시간을 Orchestrator 선택에 적용 | 운영 배치 전 실제 요구사항으로 재설정 |
| 실환경 연동 | 이번 주 범위에서 제외 | 규칙 확정 후 Linux 실시간 수집 경로와 연결 |

AWID3 개발 세트에는 공격 라벨을 가진 실제 Deauth 프레임이 27,171개 있지만, 정상 라벨의 실제 Deauth 프레임은 2개뿐이다. 전체 행 수가 부족한 문제라기보다 정상적인 Deauth 사례가 극단적으로 부족한 불균형이 핵심이다. 현재 데이터로 공격 burst를 잡는 재현율은 측정할 수 있지만, 정상 연결 해제를 공격으로 오인하지 않는 성능은 일반화할 수 없다. 여기서 얻은 정밀도와 시간당 오탐은 AWID3 내부 결과로만 해석해야 한다.

다음 작업은 단계별 Grid를 실제 개발·검증 세트에 실행해 첫 규칙의 후보 조합을 비교하는 것이다. 동시에 정상 Deauth가 충분한 별도 자료를 확보하거나 직접 수집해 오탐 평가 기반을 보완해야 한다. 그 전까지 선정되는 기준값은 실서비스 임계값이 아니라 제한된 AWID3 데이터에서의 기준값으로 관리한다.
