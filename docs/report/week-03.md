# 3주차 - 규칙 개발 및 파라미터 튜닝 파이프라인 구현

## 0. 목차

1. [목표](#1-목표)
2. [파이프라인 및 아키텍쳐](#2-파이프라인-및-아키텍쳐)
3. [아키텍쳐간 데이터 계약](#3-아키텍쳐간-데이터-계약-변환)
4. [아키텍쳐 상세](#4-아키텍쳐-상세)
   - [4.1 입력 정규화 아키텍쳐](#41-입력-정규화-아키텍쳐)
   - [4.2 규칙 기반 공격 탐지 아키텍쳐](#42-규칙-기반-공격-탐지-아키텍쳐)
   - [4.3 출력 검증 아키텍쳐](#43-출력-검증-아키텍쳐)
   - [4.4 파라미터 튜닝 및 결과 관리 아키텍쳐](#44-파라미터-튜닝-및-결과-관리-아키텍쳐)
5. [튜닝 대상 파라미터](#5-튜닝-대상-파라미터)
   - [5.1 시간 Window와 Deauth burst 구성](#51-시간-window와-deauth-burst-구성)
   - [5.2 상태 판정 임계값](#52-상태-판정-임계값)
   - [5.3 탐지 상태 안정화](#53-탐지-상태-안정화)
6. [유효 파라미터 조합](#6-유효-파라미터-조합)
7. [최적 설정의 선택 기준](#7-최적-설정의-선택-기준)
8. [구현 및 문서 디렉토리 구조](#8-구현-및-문서-디렉토리-구조)
9. [현재 한계와 다음 작업](#9-현재-한계와-다음-작업)

## 1. 목표

이번 주에는 AWID3 데이터로 Deauthentication 공격 탐지 규칙을 반복 개발하고, 여러 파라미터 조합 중 성능이 좋은 설정을 재현 가능하게 선택할 수 있는 파이프라인을 구축했다. 특정 공격 규칙을 바로 확정하기보다, 앞으로 규칙을 추가하고 비교할 수 있는 공통 입력 형식, 독립 탐지기, 평가 방식, 실험 관리 구조를 먼저 구현하는 데 집중했다.

주요 목표는 다음과 같다.

| 목표 | 설명 | 결과 |
|---|---|---|
| 입력 형식 통합 | CSV와 PCAP의 차이를 제거하고 공통 이벤트로 변환 | 구현 완료 |
| 정답 데이터 분리 | AWID3의 `Label`이 탐지 로직에 유입되지 않도록 분리 | 구현 완료 |
| 규칙 기반 공격 탐지기 | 입력·평가 코드와 분리된 규칙 실행 구조 구현 | 구현 완료 |
| 성능 평가 | Window와 공격 이벤트 단위의 평가 지표 계산 | 구현 완료 |
| 파라미터 탐색 | 이산 후보 조합 생성과 검증 결과 기반 선택 | 구현 완료 |
| 전체 실행 연결 | 각 모듈 파이프라인에 맞게 실행 | 구현 완료 |
| 데이터 분할 | 개발 및 검증용 데이터 분리  | 구현 완료 |
| 평가 정책 분리 | 탐지 설정과 사건 병합 기준을 별도 버전으로 관리 | 구현 완료 |
| 실제 탐지 규칙 도출 | Deauth burst 발생량을 이용한 첫 번째 규칙 구현 | 일부 규칙 구현 완료 |


## 2. 파이프라인 및 아키텍쳐

전체 파이프라인은 크게 네 단계로 구성되며, 각 단계는 대응하는 아키텍쳐가 수행한다.

| 순서 | 파이프라인 | 수행 아키텍쳐 | 기능 |
|---:|---|---|---|
| 1 | 입력·정규화 | 입력 정규화 아키텍쳐 | CSV·PCAP을 공통 이벤트와 평가용 정답으로 변환 |
| 2 | 규칙 기반 공격 탐지 | 규칙 기반 공격 탐지 아키텍쳐 | Window별 규칙 점수와 `NORMAL`·`WARNING`·`ATTACK` 상태 생성 |
| 3 | 출력 검증 | 출력 검증 아키텍쳐 | 탐지 결과와 정답을 비교해 Window·Event 지표 계산 |
| 4 | 파라미터 튜닝 및 결과 관리 | 파라미터 튜닝 및 결과 관리 아키텍쳐 | 후보 설정 생성, 실험 조정, 결과 저장과 최적 설정 선택 |

입력 정규화기, 탐지기와 평가기는 서로의 내부 구현을 직접 참조하지 않고 공개 자료구조와 함수 계약으로 분리했다. Orchestrator(전체 실행 연결기)가 이 4가지 공개 인터페이스를 같은 프로세스에서 호출한다.

Parquet과 JSON은 모듈 사이의 유일한 호출 수단이 아니라 실험 재현과 역추적을 위한 영구적인 산출물이다. 따라서 CSV 파서를 변경하더라도 탐지기를 수정할 필요가 없고, 평가 정책을 바꾸더라도 저장된 탐지 결과를 다시 평가할 수 있다.

```mermaid
flowchart LR
    A[AWID3 CSV] --> C[1. 입력 정규화 아키텍쳐]
    B[PCAP 및 별도 주석] --> C
    C -->|NormalizedEvent| D[2. 규칙 기반 공격 탐지 아키텍쳐]
    C -->|GroundTruth| E[3. 출력 검증 아키텍쳐]
    F[DetectionConfig] --> D
    D -->|DetectionResult| E
    E -->|EvaluationResult| G[4. 파라미터 튜닝 및 결과 관리 아키텍쳐]
    G -->|다음 후보 설정| F
    G --> H[최종 선택 설정]
```

입력 정규화는 최초 수행후, 원본 CSV나 PCAP은 입력 스키마 또는 변환 코드가 바뀔 때만 다시 처리한다. 파라미터를 바꿀 때마다 대용량 원본을 다시 읽지 않고, 한 번 정규화한 데이터를 반복해서 사용한다.

```mermaid
flowchart TD
    subgraph 준비[1. 입력·정규화 파이프라인]
        A[CSV 또는 PCAP] --> B[입력 정규화 아키텍쳐]
        B --> C[(NormalizedEvent)]
        B --> D[(GroundTruth)]
    end

    subgraph 반복[반복 탐색 파이프라인]
        E[후보 DetectionConfig] --> F[2. 규칙 기반 공격 탐지 아키텍쳐]
        C --> F
        F --> G[(DetectionResult)]
        G --> H[3. 출력 검증 아키텍쳐]
        D --> H
        H --> I[EvaluationResult]
        I --> J[4. 파라미터 튜닝 및 결과 관리 아키텍쳐]
        J --> K{다음 후보 존재?}
        K -->|예| E
        K -->|아니요| L[검증 세트 최적 설정 선택]
    end

    L --> M[테스트 세트에서 최종 1회 평가]
```

## 3. 아키텍쳐간 데이터 계약 (변환)

각 모듈은 내부 구현이 아니라 공개 데이터 계약으로 연결된다. 아래 표는 계약의 역할을 요약한 것이며, 정확한 필드·자료형·필수 여부·null 허용 여부와 값 제약은 [`docs/design/tools/detector_development_pipeline/schemas/`](../design/tools/detector_development_pipeline/schemas/)의 JSON Schema를 단일 명세로 사용한다.

| 공개 계약 | 생산자 | 소비자 | 저장 형식 | 역할 |
|---|---|---|---|---|
| [`NormalizedEvent`](../design/tools/detector_development_pipeline/schemas/normalized-event.schema.json) | 입력·정규화기 | 탐지기 | Parquet | 정답을 제외한 공통 패킷 이벤트 |
| [`GroundTruth`](../design/tools/detector_development_pipeline/schemas/ground-truth.schema.json) | 입력·정규화기 | 출력 검증기 | Parquet·JSON Lines | 평가에만 사용하는 정답 구간 |
| [`DetectionConfig`](../design/tools/detector_development_pipeline/schemas/detection-config.schema.json) | 실험 제어기 | 탐지기 | JSON | Window, 규칙, 임계값과 지속성 설정 |
| [`DetectionResult`](../design/tools/detector_development_pipeline/schemas/detection-result.schema.json) | 탐지기 | 출력 검증기 | Parquet | Window별 점수, 상태와 구조화된 판정 근거 |
| [`EvaluationPolicy`](../design/tools/detector_development_pipeline/schemas/evaluation-policy.schema.json) | Orchestrator | 출력 검증기 | JSON | Window·Event 정렬과 평가 기준 |
| [`EvaluationResult`](../design/tools/detector_development_pipeline/schemas/evaluation-result.schema.json) | 출력 검증기 | 실험 제어기 | JSON·오류 사례 Parquet | 지표, 혼동 행렬과 오탐·미탐 사례 |
| [`ExperimentRun`](../design/tools/detector_development_pipeline/schemas/experiment-run.schema.json) | Orchestrator | 실험 제어기 | JSON | 실험 상태와 재현용 해시 기록 |
| [`DatasetAssignment`](../design/tools/detector_development_pipeline/schemas/dataset-assignment.schema.json) | 데이터셋 생성기 | 입력·정규화기·Orchestrator | CSV | source별 개발·검증·테스트 역할 배정 |


## 4. 아키텍쳐 상세

### 4.1 입력 정규화 아키텍쳐

입력 단계는 AWID3 CSV 또는 PCAP을 읽고 탐지기가 이해할 수 있는 동일한 이벤트 구조로 바꾼다. CSV는 행 단위로, PCAP은 `tshark`의 표준 출력을 통해 순차적으로 파싱한다.

| 구성 요소 | 역할 |
|---|---|
| CSV 어댑터 | AWID3 열을 공통 필드로 변환하고 `Label`을 분리한다. |
| PCAP 어댑터 | 필요한 802.11 필드만 `tshark`로 추출한다. |
| 이벤트 모델 | 입력 출처와 무관한 `NormalizedEvent`를 정의한다. |
| 산출물 기록기 | 이벤트, 정답, 스키마와 메타데이터를 저장한다. |
| 명령행 실행기 | 입력 경로, 형식, 출력 경로를 받아 변환을 실행한다. |

CSV의 행 단위 라벨은 시작과 종료 시각이 같은 점 형태의 정답으로 보존한다. 입력 단계에서는 연속된 공격 행을 임의로 하나의 공격 구간이라고 추론하지 않는다. 이러한 병합 기준은 평가 정책에서 명시적으로 관리한다.

```mermaid
flowchart TD
    A{입력 종류} -->|CSV| B[CSV 행 순차 파싱]
    A -->|PCAP| C[tshark 필드 추출]
    B --> D[자료형·시간·결측값 정규화]
    C --> D
    D --> E[원본 추적 식별자 생성]
    E --> F[(NormalizedEvent Parquet)]
    B --> G[Label 분리]
    G --> H[(GroundTruth)]
```

### 4.2 규칙 기반 공격 탐지 아키텍쳐

탐지기는 실제 WIDS의 핵심 필터로 재사용할 수 있도록 AWID3, CSV, PCAP, 정답 라벨과 평가 지표를 알지 못하게 구성했다. 외부에서 전달받는 것은 정규화 이벤트와 탐지 설정뿐이며, 파일 읽기와 결과 저장은 호출자가 담당한다.

```mermaid
flowchart LR
    A[NormalizedEvent] --> B[Window 생성기]
    C[DetectionConfig] --> B
    B --> D[등록된 규칙 실행]
    D --> E[가중 점수 합산 및 정규화]
    E --> F{점수 구간}
    F -->|경고 기준 미만| G[NORMAL]
    F -->|경고 이상·공격 미만| H[WARNING]
    F -->|공격 기준 이상| I[지속성 확인]
    I -->|충족| J[ATTACK]
    I -->|미충족| H
    G --> K[DetectionResult]
    H --> K
    J --> K
```

탐지 상태는 세 단계로 나뉜다.

| 상태 | 의미 |
|---|---|
| `NORMAL` | 정규화 점수가 경고 임계값보다 낮다. |
| `WARNING` | 의심 신호가 있으나 공격 임계값 또는 지속성 조건을 아직 충족하지 못했다. |
| `ATTACK` | 공격 임계값과 필요한 지속성 조건을 충족했다. |

연속 Window 판정은 데이터 파일과 BSSID별로 따로 계산하므로, 서로 다른 파일이나 AP의 탐지 결과가 하나의 연속 공격으로 합쳐지지 않는다.

각 탐지 규칙은 독립된 모듈로 추가하거나 교체할 수 있다. 추후 src/에 추가되어 실제 시스템에서 공격을 탐지하도록 작성했다.

#### 첫 번째 탐지 규칙: Deauth burst 발생량

첫 번째 탐지 규칙으로 `deauth.burst_count`를 구현했다. 이 규칙은 IEEE 802.11 관리 프레임 중 Deauthentication 프레임(`type=0`, `subtype=12`)만 고른 뒤, 짧은 간격으로 이어진 프레임을 하나의 burst로 묶는다. 동일한 송신자·수신자·BSSID·시퀀스 번호를 가진 retry 프레임이 burst 간격 안에 반복되면 중복으로 제외한다.

```mermaid
flowchart LR
    A[Window 내부 프레임] --> B[Deauth 프레임만 선택]
    B --> C[짧은 간격의 retry 중복 제거]
    C --> D[인접 시간 간격으로 burst 분리]
    D --> E[가장 큰 burst 크기 계산]
    E --> F[최대 burst / 개수 기준]
    F --> G[0.0~1.0 연속 점수]
```

| 입력값 | 역할 |
|---|---|
| `burst_gap_seconds` | 인접한 Deauth 프레임을 같은 burst로 볼 최대 시간 간격 |
| `deauth_count_threshold` | Burst 점수가 1.0에 도달하는 기준 프레임 수 |
| `window_size`, `window_stride` | 규칙이 한 번에 관찰하는 범위와 이동 간격 |

규칙 점수는 `min(최대 burst 크기 / deauth_count_threshold, 1.0)`으로 계산한다. 이 연속 점수를 사용하므로 `warning_threshold`와 `attack_threshold` 후보가 서로 다른 판정을 만들 수 있다. Deauth burst가 하나 이상 있으면 해당 규칙을 활성 근거로 기록한다. 규칙의 결과에는 원본 Deauth 수, retry 중복 제거 후 수, 제거된 retry 수, 최대 burst 크기와 사용한 기준값을 근거로 남긴다. AWID3의 `Label`은 규칙에서 읽지 않고 평가 단계에서만 사용한다.

구조를 설계할 때 오픈소스 무선 IDS인 [Kismet](https://github.com/kismetwireless/kismet)의 패킷 상태 누적 및 탐지 구조를 참고하여, 현재 프로젝트의 `NormalizedEvent → Rule → DetectionResult` 로직과 이산 파라미터 탐색 방식에 맞게 독립적으로 구현했다.

#### 후속 두 판정 단계

Burst 규칙 다음의 두 단계는 새로운 패킷 특징을 검사하는 별도 규칙이 아니라, 첫 번째 규칙이 만든 점수를 `NORMAL`, `WARNING`, `ATTACK`으로 변환하고 그 결과가 시간상 지속되는지 확인하는 후처리 단계다.

| 단계 | 역할 | 튜닝값 | 후보 값 | 현재 상태 |
|---:|---|---|---|---|
| 2단계 | Burst 규칙의 점수를 정상·경고·공격 구간으로 분리 | `warning_threshold` | 0.3, 0.4, 0.5, 0.6, 0.7 | 구현 완료, 최적값 미선정 |
| 2단계 | Burst 규칙의 점수를 정상·경고·공격 구간으로 분리 | `attack_threshold` | 0.6, 0.7, 0.8, 0.9 | 구현 완료, 최적값 미선정 |
| 3단계 | 공격 점수가 일시적인 값인지 여러 Window에서 지속되는지 확인 | `persistence_windows` | 1, 2, 3, 5 | 구현 완료, 최적값 미선정 |

2단계에서는 항상 `warning_threshold < attack_threshold`인 조합만 사용한다. 점수가 경고 기준보다 낮으면 `NORMAL`, 경고 기준 이상이면서 공격 기준보다 낮으면 `WARNING`, 공격 기준 이상이면 지속성 확인 대상으로 보낸다.

3단계에서는 같은 데이터 출처와 BSSID에서 공격 기준 이상의 Window가 `persistence_windows`만큼 연속되는지를 확인한다. 필요한 연속 횟수를 충족하면 `ATTACK`, 아직 충족하지 못하면 `WARNING`으로 출력한다. 값을 크게 설정하면 순간적인 오탐을 줄일 가능성이 있지만 탐지가 늦어질 수 있으므로 Event 재현율, 시간당 오탐 및 탐지 지연을 함께 비교한다.

```mermaid
flowchart LR
    A[1단계: Burst 점수] --> B{2단계: 상태 임계값}
    B -->|경고 기준 미만| C[NORMAL]
    B -->|경고 이상·공격 미만| D[WARNING]
    B -->|공격 기준 이상| E{3단계: 지속 Window 충족?}
    E -->|아니요| D
    E -->|예| F[ATTACK]
```

### 4.3 출력 검증 아키텍쳐

출력 검증 아키텍쳐는 공격 탐지기가 생성한 결과와 별도 GroundTruth를 비교한다. 탐지기를 다시 실행하거나 설정을 변경하지 않기 때문에, 같은 예측 결과에 여러 평가 정책을 적용할 수 있다.

```mermaid
flowchart TD
    A[DetectionResult] --> C[시간·source 기준 정렬]
    B[GroundTruth] --> C
    C --> D[Window 단위 비교]
    C --> E[연속 ATTACK Window를 이벤트로 병합]
    C --> F[연속 Deauth 정답을 이벤트로 병합]
    D --> G[Window 지표]
    E --> H[예측·정답 이벤트 일대일 대응]
    F --> H
    H --> I[Event 지표·탐지 지연]
    G --> J[(metrics.json)]
    I --> J
    D --> K[(오탐·미탐 사례)]
```

| 평가 범위 | 기록 지표 | 목적 |
|---|---|---|
| Window 단위 | 정밀도, 재현율, F1, 혼동 행렬 | 각 시간 구간의 분류 성능 확인 |
| Event 단위 | 정밀도, 재현율, F1 | 하나의 공격을 여러 Window가 중복 성공으로 계산하는 문제 방지 |
| 운영 관점 | 정상 관찰 시간당 오탐 | 실제 운영 시 경고 피로도 추정 |
| 지연 관점 | 탐지 지연 중앙값, 95백분위수 | 공격 시작 후 얼마나 빠르게 탐지하는지 확인 |
| 판단 보류 | WARNING 비율, 판정 범위 | 애매한 결과가 지나치게 많지 않은지 확인 |

Window 단위 평가는 `WARNING`을 다음 세 관점으로 모두 계산한다. 평가 정책 v1에서는 이 중 `WARNING`을 정상으로 처리한 결과를 대표 Window 지표로 사용한다.

| 관점 | WARNING 처리 | 해석 |
|---|---|---|
| 판단 완료만 평가 | 평가 대상에서 제외 | 확정 판정 자체의 성능 |
| 정상으로 처리 | `NORMAL`로 간주 | 보수적인 공격 판정 성능 |
| 공격으로 처리 | `ATTACK`으로 간주 | 민감하게 경고했을 때의 성능 |

Event 단위 평가는 세 관점을 반복 계산하지 않는다. `ATTACK`으로 확정된 Window만 탐지 사건으로 구성하며, `WARNING`은 Event 탐지 성공으로 계산하지 않는다.

AWID3 CSV에서 만들어진 점 형태의 Deauth 정답은 해당 시각을 포함하는 Window에 연결한다. 같은 데이터 출처에서 일정 시간 이내에 연속된 공격은 하나의 공격 이벤트로 병합한다. 현재 기본 간격은 1초이고 평가 정책으로 변경할 수 있다.


### 4.4 파라미터 튜닝 및 결과 관리 아키텍쳐

해당 단계는 튜닝 가능한 값의 후보를 선택하고, 각 실험의 설정과 결과를 독립된 디렉터리에 보존한다. 탐지기 내부의 설정 파일을 직접 수정하지 않고 다음 실험에 사용할 새로운 설정을 생성한다.

```mermaid
flowchart TD
    subgraph 튜닝[파라미터 튜닝]
        A[이산 파라미터 Grid] --> B[제약식 검사]
        B --> C[유효한 후보 DetectionConfig 생성]
        C --> D[탐지기 파라미터 수정]
    end

    subgraph 관리[결과 관리]
        G[설정·예측·평가 결과 수신] --> H[설정·데이터·코드 해시 기록]
        H --> I[실험 디렉터리에 산출물 저장]
        I --> J{검증 세트이며 오탐 예산 이내인가?}
        J -->|아니요| K[후보 제외와 사유 기록]
        J -->|예| L[재현율·F1·지연 순위 비교]
        L --> M[다음 Stage 기준 설정 저장]
    end
```

모든 Stage의 튜닝이 완료되면 단계별 선택값을 합친 최종 설정을 `selected-config.json`으로 작성한다.

상세 작업을 하나의 단계로 묶어 보면 파라미터 튜닝과 결과 관리는 다음과 같이 탐지기·검증기 실행을 사이에 두고 반복된다.

```mermaid
flowchart LR
    A[파라미터 튜닝] --> B[탐지기]
    B --> C[검증기]
    C --> D[결과 관리]
    D --> E{모든 stage 완료?}
    E --> |예|F[selected-config.json 생성]
    E --> |아니오|A
```

실험 결과는 다음 구조로 저장한다.

```text
tools/detector_development_pipeline/artifacts/tuning/split-v1/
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

모든 파라미터의 전체 데카르트 곱을 한 번에 실행하지 않고 효율적인 탐색을 위해 관련 변수군을 순서대로 탐색한다. 각 Stage는 이전 Stage에서 선택한 값을 고정한 뒤 다음 변수군만 변경하며, 해당 단계에서 실행한 모든 후보와 그중 선택된 설정을 함께 보존한다.

| 경로 | 역할 |
|---|---|
| `run.json` | 전체 튜닝 실행의 상태, 시작·종료 시각과 실패 정보를 기록 |
| `stage-01/` | Window 크기·이동 간격, Deauth 개수 기준과 burst 간격 후보를 탐색 |
| `stage-02/` | 1단계 선택값을 고정하고 경고·공격 임계값 후보를 탐색 |
| `stage-03/` | 1·2단계 선택값을 고정하고 지속 Window 수 후보를 탐색 |
| `stage-XX/selected.json` | 해당 Stage의 비교 결과와 다음 Stage에 넘길 기준 설정을 기록 |
| `stage-XX/experiments/<experiment_id>/` | 후보 하나의 설정, 실행 상태, 예측과 평가 결과를 독립적으로 보존 |
| `selected-config.json` | 세 Stage가 끝난 뒤 확정된 전체 탐지 설정 |
| `final-test/` | 확정 설정을 테스트 세트에서 최종 1회 평가한 산출물 |
| `result.json` | 전체 탐색의 완료 상태와 Stage별 선택 결과 및 최종 테스트 결과를 요약 |

1·2·3단계 탐색 코드와 후보 범위는 구현되어 있지만 실제 AWID3 Grid 탐색은 아직 실행하지 않았다. 따라서 현재 확정된 최적값은 없다.

후보 하나의 `experiments/<experiment_id>/`에는 다음 문서와 데이터가 저장된다.

| 파일 | 역할 |
|---|---|
| `config.json` | 해당 후보에서 탐지기에 주입한 불변 파라미터 설정 |
| `run.json` | 후보 실험의 실행 상태, 데이터·설정·코드 해시와 실패 원인 |
| `predictions.parquet` | 탐지기가 Window별로 출력한 상태, 점수와 판정 근거 |
| `metrics.json` | Window·Event 단위 평가 지표와 사용한 평가 정책 |
| `confusion-matrix.json` | Window 관점별 혼동 행렬과 Event 대응 결과 |
| `errors/false-positives.parquet` | 정상 정답을 공격으로 판정한 Window와 근거 |
| `errors/false-negatives.parquet` | 공격 정답을 탐지하지 못한 Window와 근거 |

동일한 설정은 정규화된 JSON의 SHA-256 해시로 식별한다. 이미 완료된 동일 설정은 중복 생성하지 않으며, 완료된 설정과 평가 산출물은 덮어쓰지 않는다. 평가 결과에는 `development`, `validation`, `test` 중 데이터 역할을 기록한다. 최적값 선택에는 검증 세트만 사용한다. 3단계에서 선택된 설정은 별도의 최종 validation 재실행 없이 테스트 세트에서 한 번만 평가한다.

## 5. 튜닝 대상 파라미터



### 5.1 시간 Window와 Deauth burst 구성

| 파라미터 | 의미 | 후보 값 | 단위 |
|---|---|---|---|
| `window_size` | 한 번의 규칙 계산에 포함할 시간 범위 | 0.25, 0.5, 1, 2, 5, 10 | 초 |
| `window_stride` | 다음 Window를 시작하는 간격 | Window 조합에 따라 0.125, 0.25, 0.5, 1, 2, 2.5, 5 | 초 |
| `deauth_count_threshold` | Burst 점수가 1.0에 도달하는 기준 Deauth 프레임 수 | 3, 5, 8, 10, 15, 20 | 프레임 |
| `burst_gap_seconds` | 인접 Deauth 프레임을 같은 burst로 묶는 최대 간격 | 0.1, 0.25, 0.5, 1, 2 | 초 |

`window_size`와 `window_stride`는 서로 독립적으로 모든 값을 조합하지 않고 아래의 사전 정의된 조합만 사용한다.

| 번호 | Window 크기 | 이동 간격 | 겹침 여부 |
|---:|---:|---:|---|
| 1 | 0.25초 | 0.125초 | 50% 겹침 |
| 2 | 0.5초 | 0.25초 | 50% 겹침 |
| 3 | 0.5초 | 0.5초 | 겹치지 않음 |
| 4 | 1초 | 0.5초 | 50% 겹침 |
| 5 | 1초 | 1초 | 겹치지 않음 |
| 6 | 2초 | 1초 | 50% 겹침 |
| 7 | 2초 | 2초 | 겹치지 않음 |
| 8 | 5초 | 1초 | 80% 겹침 |
| 9 | 5초 | 2.5초 | 50% 겹침 |
| 10 | 10초 | 5초 | 50% 겹침 |

### 5.2 상태 판정 임계값

| 파라미터 | 의미 | 후보 값 |
|---|---|---|
| `warning_threshold` | `WARNING` 상태가 시작되는 정규화 점수 | 0.3, 0.4, 0.5, 0.6, 0.7 |
| `attack_threshold` | `ATTACK` 상태가 시작되는 정규화 점수 | 0.6, 0.7, 0.8, 0.9 |

점수와 상태의 관계는 다음과 같다.

| 점수 조건 | 상태 |
|---|---|
| `점수 < warning_threshold` | `NORMAL` |
| `warning_threshold ≤ 점수 < attack_threshold` | `WARNING` |
| `점수 ≥ attack_threshold` | `ATTACK` 후보이며 지속성 조건 확인 |

정규화 점수는 활성 규칙의 가중 점수 합을 해당 규칙 집합에서 가능한 최대 점수로 나눈 값이며, 범위는 0부터 1까지다.

### 5.3 탐지 상태 안정화

| 파라미터 | 의미 | 후보 값 | 단위 |
|---|---|---|---|
| `persistence_windows` | 공격 점수가 연속으로 유지되어야 하는 Window 수 | 1, 2, 3, 5 | Window 개수 |

지속성 값을 높이면 순간적인 이상 신호로 인한 오탐을 줄일 수 있지만 탐지 시점이 늦어질 수 있다.


## 6. 유효 파라미터 조합

무의미하거나 상태 구간이 모순되는 조합은 탐지 실행 전에 제외한다.

| 제약식 | 적용 이유 |
|---|---|
| `window_stride ≤ window_size` | Window 사이에 관찰되지 않는 시간 공백이 생기지 않게 한다. |
| `warning_threshold < attack_threshold` | 정상·경고·공격 점수 구간이 뒤집히거나 겹치는 것을 막는다. |
| `burst_gap_seconds ≤ window_size` | 하나의 Window 안에서 관찰할 수 없는 burst 간격 조합을 제외한다. |
| `persistence_windows ≥ 1` | 공격 확정에 필요한 Window 수가 유효하도록 한다. |

## 7. 최적 설정의 선택 기준

실제 WIDS에서는 공격을 놓치지 않는 것과 불필요한 경고를 억제하는 것이 함께 중요하기 때문에 단순히 F1-score가 가장 높은 조합을 선택하지 않는다.

```mermaid
flowchart TD
    A[검증 완료 후보] --> B{시간당 오탐 예산 이내?}
    B -->|아니요| C[제외]
    B -->|예| D[Event Recall 최대]
    D --> E{동률 후보 존재?}
    E -->|예| F[Event F1 최대]
    F --> G[Window F1 최대]
    G --> H[탐지 지연 최소]
    E -->|아니요| I[선택]
    H --> I
```

| 우선순위 | 기준 | 선택 방향 |
|---:|---|---|
| 전제 조건 | 정상 관찰 시간당 오탐 | 운영상 허용 가능한 예산 이내 |
| 1 | Event Recall | 최대화 |
| 2 | Event F1 | 최대화 |
| 3 | Window F1 | 최대화 |
| 4 | 탐지 지연 중앙값 | 최소화 |
| 5 | 탐지 지연 95백분위수 | 최소화 |


## 8. 구현 및 문서 디렉토리 구조

```text
tools/detector_development_pipeline/
├── input/       # CSV·PCAP 입력과 정규화
├── detector/    # 탐지기
├── evaluator/   # 검증기
├── feedback/    # 후보 생성, 실험 기록, 최적 설정 선택
└── orchestrator/# 전체 단계 연결과 단계별 Grid 실행

docs/design/tools/detector_development_pipeline/
├── contracts.md
├── 01-input.md
├── 02-detector-core.md
├── 03-evaluator.md
├── 04-feedback.md
├── rule-tuning-grid.json
└── evaluation-policy-v1.json
```

현재 구현은 규칙 개발용 도구이므로 `tools/detector_development_pipeline/` 아래에 둔다. 실제 규칙과 실행 인터페이스가 확정된 뒤 WIDS 런타임으로 사용할 부분을 `src/`로 옮길 수 있다. (추출 방식은 아직 미정)

## 9. 현재 한계와 다음 작업

이번 주 결과물은 규칙 개발과 파라미터 탐색을 위한 뼈대와 첫 번째 burst 규칙이다. 아직 완성된 Deauthentication 탐지기는 아니다.

| 구분 | 현재 상태 | 다음 작업 |
|---|---|---|
| 실제 탐지 규칙 | 첫 번째 Burst 발생량 규칙 구현 완료 | 연속 점수 방식 반영 후 Grid 탐색으로 파라미터 선정 |
| 대용량 입력 | 파싱은 순차 처리하지만 쓰기 전 메모리에 축적 | 배치 단위 Parquet 기록기 추가 |
| 오탐 예산 | 초기 개발 상한 1.0회/시간을 Orchestrator 선택에 적용 | 운영 배치 전 실제 요구사항으로 재설정 |
| 실환경 연동 | 이번 주 범위에서 제외 | 규칙 확정 후 Linux 실시간 수집 경로와 연결 |

AWID3 개발 세트에는 공격 라벨을 가진 실제 Deauth 프레임이 27,171개 있지만, 정상 라벨의 실제 Deauth 프레임은 2개뿐이다. 전체 행 수가 부족한 문제라기보다 정상적인 Deauth 사례가 극단적으로 부족한 불균형이 핵심이다. 현재 데이터로 공격 burst를 잡는 재현율은 측정할 수 있지만, 정상 연결 해제를 공격으로 오인하지 않는 성능은 일반화할 수 없다. 여기서 얻은 정밀도와 시간당 오탐은 AWID3 내부 결과로만 해석해야 한다.

다음 작업은 단계별 Grid를 실제 개발·검증 세트에 실행해 첫 규칙의 후보 조합을 비교하는 것이다. 동시에 정상 Deauth가 충분한 별도 자료를 확보하거나 직접 수집해 오탐 평가 기반을 보완해야 한다. 그 전까지 선정되는 기준값은 실서비스 임계값이 아니라 제한된 AWID3 데이터에서의 기준값으로 관리한다.
