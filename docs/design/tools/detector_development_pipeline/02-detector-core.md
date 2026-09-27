# 2. Detector Core 요구사항

Detector Core는 실제 WIDS에 재사용될 핵심 계층이다. 입력 형식, AWID3, Label, 평가 지표, 실험 저장 위치를 알면 안 된다. 공개 인터페이스는 `NormalizedEvent + DetectionConfig -> DetectionResult`로 제한한다. CSV·PCAP Adapter와 Pandas·Scapy 객체에 직접 의존하지 않으며, iterable 또는 명시된 이벤트 모델을 받아 순서대로 처리한다. 파일 읽기와 결과 저장은 호출자가 담당한다.

모든 Window, 규칙, 점수와 상태 전이 파라미터는 `DetectionConfig`로 주입한다. Deauth 발생량 규칙은 `deauth_count_threshold`와 `burst_gap_seconds`를 입력받으며 코드에 실험용 임계값을 고정하지 않는다. 실행 시작 시 설정의 스키마와 제약을 검증하고, 유효하지 않은 조합은 처리 전에 실패시킨다. 같은 이벤트 순서와 같은 설정에서는 동일한 결과를 생성해야 하며 난수가 필요하면 seed를 설정에 포함한다. 서로 다른 `source_id` 사이에서 Window 상태나 이전 프레임 상태가 누출되지 않도록 세션 초기화 경계를 명시한다.

출력은 `NORMAL`, `WARNING`, `ATTACK` 상태만이 아니라 정규화 점수, Window 범위, 그룹 키, 발동한 규칙 ID와 구조화된 근거를 포함한다. Label을 읽거나 자체 성능을 계산하지 않는다. 이벤트의 nullable 필드는 각 규칙이 명시적으로 처리한다. 반면 `DetectionConfig`에 지정된 규칙이 Registry에 등록되어 있지 않으면 해당 규칙을 건너뛰지 않고 실행 전에 오류로 처리한다. 입력 순서 오류나 너무 늦게 도착한 이벤트의 처리 정책도 결정적이어야 한다.

상태 판정은 점수 임계값과 지속성 조건을 순서대로 적용한다. 정규화 점수가 `warning_threshold`보다 낮으면 `NORMAL`, `warning_threshold` 이상이면서 `attack_threshold`보다 낮으면 `WARNING`으로 판정한다. `attack_threshold` 이상인 Window는 즉시 `ATTACK`으로 확정하지 않고 지속성 확인 대상으로 보낸다. 동일한 판정 그룹에서 공격 임계값 이상의 Window가 `persistence_windows`만큼 연속되지 않았다면 `WARNING`을 출력하고, 필요한 연속 횟수를 충족한 시점부터 `ATTACK`을 출력한다. 따라서 공격 임계값 이상이라는 조건만으로는 `ATTACK` 상태가 되지 않으며, 공격 임계값과 지속성 조건을 모두 충족해야 한다.

지속성 판정 그룹의 기본 키는 `source_id + BSSID`다. 각 그룹은 공격 임계값 이상인 연속 Window 수와 이전 Window 상태를 독립적으로 관리한다. `source_id` 또는 BSSID가 다르면 한쪽 그룹의 Window를 다른 그룹의 연속 횟수에 포함하거나 상태를 공유하지 않는다. 새로운 `source_id + BSSID` 조합을 처음 처리할 때는 지속성 상태를 초기화하며, BSSID가 없는 이벤트의 처리 방식은 실행 전에 검증 가능한 설정 또는 결측 필드 정책으로 명시해야 한다.

## 최초 기준 규칙: Deauth burst count

`deauth.burst_count`는 `type=0`, `subtype=12`인 Deauthentication 프레임만 사용한다. Window 안에서 송신자·수신자·BSSID·시퀀스 번호가 같고 `burst_gap_seconds` 이내에 반복된 retry 프레임은 한 번만 센다. 이후 인접 프레임의 시간 차가 `burst_gap_seconds` 이하인 연속 묶음 가운데 가장 큰 크기를 구한다. 시퀀스 번호는 재사용될 수 있으므로 gap을 넘겨 나타난 동일 번호는 새 프레임으로 센다.

규칙 점수는 `min(최대 묶음 크기 / deauth_count_threshold, 1.0)`으로 정의해 `0.0~1.0`의 연속값을 만든다. `deauth_count_threshold`는 즉시 공격을 확정하는 하드 기준이 아니라 점수가 `1.0`에 도달하는 기준 burst 크기다. Deauth burst가 하나 이상 있으면 규칙을 활성 근거로 기록하고, 최종 `NORMAL`, `WARNING`, `ATTACK` 상태는 점수와 상태 임계값 및 지속성 조건으로 결정한다. 규칙 근거에는 원본·중복 제거 후 Deauth 수, 제거된 retry 수, 최대 묶음 크기 및 사용한 두 파라미터를 포함한다. 이 규칙은 AWID3 Label을 읽지 않는다.

이 계층의 단위 테스트는 합성된 익명 이벤트와 고정 설정만 사용한다. CSV 파일이나 AWID3 설치가 없어도 Window 경계, 상태 전이, 설정 검증과 재현성을 검증할 수 있어야 한다. 완료 조건은 평가기 없이 독립 실행 가능하고, 라이브 캡처 Adapter로 교체해도 코어 코드가 바뀌지 않는 상태다.
