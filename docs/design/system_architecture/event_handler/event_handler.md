# Event Handler 기능 명세

## 계층별 역할

Event Handler는 Detector의 판정 결과와 계층의 실패를 수용해 로그와 사용자 알림으로 변환하는 계층이다. 감시 기능을 지속할 수 없는 실패를 처리한 뒤 `wipsd` 데몬의 실행을 종료한다.

## 입력

- Detector가 생성한 `DetectionResult`
- Packet Capture 또는 Detector가 생성한 `ComponentFailure`

## 출력

- `/var/lib/deauth-wips/records/attacks/`의 공격 기록
- `/var/log/deauth-wips/failures/`의 개발자용 감시 실패 기록
- Notification Bridge에 전달하는 `NotificationEvent`
- 실패 처리 이후의 `wipsd` 프로세스 종료

Notification Bridge와의 Unix socket 위치는 사용자 세션 식별자를 기준으로 `notification_socket_path()`가 계산한다.

## 공격 확정과 알림

- `DetectionResult.state`가 `ATTACK`인 결과는 실제 공격 알림을 판단하는 공격 후보로 사용된다.
- Event Handler는 같은 `source_id`에서 후보의 `window_end`를 기준으로 최근 `1.0`초 안에 들어온 공격 후보 수를 집계한다.
- 후보 수가 `attack_count_threshold` 이상이면 실제 공격으로 확정하며, 현재 확정값은 `attack_count_threshold=1`이다.
- 실제 공격으로 처음 확정된 시점에는 공격 로그를 기록하고 `NotificationEvent`를 전송한다.
- 같은 공격 상태의 후보가 계속 들어오는 경우 마지막 공격 알림으로부터 `5.0`초가 지난 뒤 들어온 후보에서 알림을 다시 전송한다.
- 5초 재전송을 위한 별도 예약 알림은 생성하지 않는다. 이후 공격 후보가 들어오지 않거나 실제 공격 조건이 더 이상 성립하지 않으면 추가 알림도 발생하지 않는다.

## 파일 기록

- 확정된 공격 한 건은 `AttackRecord` JSON 파일 하나로 공격 기록 디렉터리에 저장된다.
- 수용한 실패 한 건은 `ComponentFailure` JSON 파일 하나로 감시 실패 기록 디렉터리에 저장된다.
- 각 파일은 발생 시각 순서로 정렬할 수 있는 고유한 이름을 가진다.
- Event Handler만 새 파일을 생성하며 생성된 레코드의 내용은 다시 쓰지 않는다.
- 완성된 파일만 소비자에게 보이도록 게시되므로 기록과 조회가 동시에 이루어질 수 있다.
- Desktop App의 읽기 권한은 공격 기록 디렉터리로 한정된다.

## 실패 처리

- `ComponentFailure`는 패킷이 잠시 관찰되지 않는 상태가 아니라 생산 계층이 감시 기능을 더 이상 지속할 수 없는 상태를 나타낸다.
- Event Handler는 실패의 진단 메시지를 감시 실패 로그에 기록하고 사용자 알림을 전송한 뒤 데몬 실행을 종료한다.
- 종료 시 Detector에 남아 있는 미완료 Window의 결과는 Event Handler 입력으로 다루지 않는다.
