# 4주차 - 탐지기 파라미터 튜닝 결과

## 1. 목표

실제 시스템에서 동작할 Deauthentication 공격 탐지기의 여러 하이퍼 파라미터 조합을 탐색해 성능이 좋은 설정을 선택한다.

## 2. 파라미터 튜너 구조

| 계층 | 역할 |
|---|---|
| Input | AWID3 데이터를 탐지용 이벤트와 평가용 정답으로 변환 |
| Detector | 시간 Window별로 탐지 규칙을 실행하고 `NORMAL`, `WARNING`, `ATTACK` 상태를 생성 |
| Evaluator | 탐지 결과와 정답을 비교해 후보의 성능을 계산 |
| Feedback | 후보별 평가 결과를 저장하고 다음 Stage로 넘길 후보를 선택 |
| Orchestration Capsule | 네 계층을 순서대로 반복 실행하고 최종 설정을 test 데이터에서 평가하는 역할 |

## 3. 탐지 규칙과 튜닝 파라미터

탐지기는 Window 안의 Deauthentication 프레임을 짧은 시간 간격의 burst로 묶고, 가장 큰 burst의 크기로 공격 점수를 계산한다. 이 점수를 임계값에 따라 상태로 구분한 뒤, 최근 1초 동안 발생한 ATTACK 후보 수로 최종 공격 상태를 확정한다.

| 구분 | 파라미터 | 의미 |
|---|---|---|
| Window | `window_size` | 한 번에 관찰하는 시간 범위 |
| Window | `window_stride` | 다음 Window로 이동하는 시간 간격 |
| Burst | `deauth_count_threshold` | burst 점수가 최댓값에 도달하는 Deauthentication 프레임 수 |
| Burst | `burst_gap_seconds` | 인접 프레임을 같은 burst로 묶는 최대 시간 간격 |
| 상태 판정 | `warning_threshold` | WARNING 상태가 시작되는 점수 |
| 상태 판정 | `attack_threshold` | ATTACK 후보가 시작되는 점수 |
| 공격 확정 | `attack_count_threshold` | 최근 1초 안에 최종 ATTACK 판정에 필요한 후보 수 |

## 4. 검증과 후보 선택

검증기는 Window별 탐지 상태와 GroundTruth를 비교해 혼동행렬과 평가 지표를 계산한다. 후보 순위는 다음 기준을 차례대로 적용했다.

| 순위 | 평가 기준 | 선택 방향 |
|---:|---|---|
| 1 | F1 | 높은 값 우선 |
| 2 | Recall | 높은 값 우선 |
| 3 | 후보 번호 | 앞서 실행된 후보 우선 |

Precision, TP, TN, FP, FN과 WARNING 비율은 결과 확인과 디버깅에 사용했다.

## 5. 휴리스틱 탐색과 결과 저장

전체 조합을 한 번에 탐색하지 않고 다음 세 Stage로 나누었다.

| Stage | 탐색 대상 | 선택 결과 |
|---:|---|---:|
| 1 | Window와 burst 파라미터 | 상위 5개 |
| 2 | WARNING과 ATTACK 임계값 | 상위 3개 |
| 3 | ATTACK 후보 수 기준 | 최종 1개 |

후보와 선택 결과는 다음 구조로 유지한다.

```text
tools/detector_parameter_tuner/tuning-result/
├── stage-01-window-and-burst/
│   ├── candidates/
│   └── selected.json
├── stage-02-thresholds/
│   ├── candidates/
│   └── selected.json
├── stage-03-attack-count/
│   ├── candidates/
│   └── selected.json
└── final-test.json
```

## 6. 수행 결과

최종 선택된 파라미터는 다음과 같다.

| 파라미터 | 선택값 |
|---|---:|
| `window_size` | 0.5초 |
| `window_stride` | 0.25초 |
| `deauth_count_threshold` | 3 |
| `burst_gap_seconds` | 0.1초 |
| `warning_threshold` | 0.3 |
| `attack_threshold` | 0.6 |
| `attack_count_threshold` | 1 |

선택된 조합을 test 데이터에 한 번 적용한 결과는 다음과 같다.

| TP | TN | FP | FN | Precision | Recall | F1 |
|---:|---:|---:|---:|---:|---:|---:|
| 109 | 927 | 0 | 0 | 1.0 | 1.0 | 1.0 |

총 1,036개 Window에서 공격 Window 109개를 모두 찾았고, 정상 Window 927개를 공격으로 잘못 판단하지 않았다.

## 7. 결론

이번 결과만 보면 선택된 규칙과 파라미터 조합은 AWID3 test 데이터에서 Deauthentication 공격을 매우 잘 구분했다. 실제 탐지기에 적용할 첫 번째 기본 설정으로 사용하기에 충분한 결과라고 판단한다.

다만 여러 후보가 동일한 최고 점수를 기록했으므로, 선택된 숫자들이 유일한 최적값이라기보다는 성능이 좋은 넓은 후보군 중 하나라고 보는 편이 정확하다. 

또한 학습용 데이터 셋에 공격/정상 데이터 불균형이 많았기에, 추가적인 데이터셋으로 다시 한번 검증할 필요성이 있다.


그럼에도 복잡한 통계 장치를 추가하지 않고 단순한 burst 규칙과 단계적 탐색만으로 공격과 정상을 완전히 구분했다는 점은 상당히 만족스러운 결과라고 생각한다.

---

# 4주차 - 팀원 코드 리뷰

# 1. 목표

각 팀원들이 작성한 코드를 리뷰하고, main 브랜치로 병합 가능한지 판단한다.

# 2. 팀원별 역할

정주 - desk_app 계층 개발
상혁 - packet capture 계층 개발
승민 - detector 계층 개발
지민 - event handler 계층 개발


# 3. 코드 리뷰 및 병합 근황

## 3.1 desk_app
문법 테스트/공개 인터페이스 구현 테스트 통과 + 기능 요구사항 충족도 테스트 통과 
-> 아직 main 브랜치에 merge하지 않음. 새 브랜치에 merge후 packet capture와의 통신 테스트 후 main에 병합할 계획
-> 리눅스 환경에서 UI 테스트 필요해보임. 현재 최소 기능 요구사항만 충족하므로, UI 디자인이 아직 밤티임. 프로젝트명을 정한 후 컨셉에 맞는 리팩토링 필요해 보임

## 3.2 packet capture
개별 패킷 캡쳐 validator 작성후 통과. AWID3 데이터셋으로 테스트 필요해보임
validator가 detector와의 파이프라인까지 테스트 후 성공했으나, 튜닝할 때 사용한 detector core와 실제 시스템의 detector의 구현이 다름
-> 아직 main 브랜치에 merge하지 않음. 새 브랜치에 merge후 detector와의 통신 테스트 후 main에 병합할 계획

## 3.3 detector 
문법 테스트/공개 인터페이스 구현 테스트 통과 + 기능 요구사항 충족도 테스트 통과
-> main 브랜치에 merge한 상태. 별도의 브랜치 x

## 3.4 event handler
문법 테스트/공개 인터페이스 구현 테스트 통과 + 기능 요구사항 충족도 테스트 통과
detector와의 통신 테스트 통과. 아직 desk_app이 제공하는 'ComponentFailure'를 요구사항에 맞게 잘 처리하는지 모름
-> main 브랜치에 merge한 상태. 별도의 브랜치 x

-> 현재 main branch에는 detector 및 event handler가 구현된 상태

# 4. 추후 할 일

1. 모든 계층 테스트 완료 후 main branch에 병합 
2. 각 계층을 연결하고 실제 환경에서 테스트 가능하도록 bootstrap 개발
     -> 실질적인 리눅스 프로그램 직전 단계
     -> 각 기능들이 유기적으로 연결되고, 의도한 유스케이스에 맞게 동작하는지 검토
3. 실제 실행 가능한 프로그램화
     -> 여기서부터는 [가명]-v0.0.1과 같이 버전 단위로 리팩토링 및 저장소 관리

# 5. 오늘 할 일

중간 발표 내용 정하고, 발표 자료 만들 계획짜기