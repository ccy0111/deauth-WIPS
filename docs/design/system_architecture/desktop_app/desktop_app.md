# Desktop App 기능 명세

## 계층별 역할

Desktop App은 사용자의 조작을 받아 WIPS 시스템 실행과 사용자 환경 설정을 제공하고 기록된 공격 결과를 표시하는 그래픽 프로그램 계층이다.

## 입력

- 시스템 실행과 환경 설정에 관한 사용자 조작
- `/var/lib/deauth-wips/records/attacks/`에 기록된 `AttackRecord` JSON 파일

## 출력

- `systemd`에 전달하는 `wipsd` 서비스 활성화·시작·정지 요청
- Desktop App 내부에서 관리하는 자동 실행 및 언어 설정
- 공격 횟수와 최근 공격 기록의 화면 표시

Desktop App이 제어하는 systemd unit 이름은 공용 값 `WIPSD_SYSTEMD_UNIT`으로 표현한다.

## 감시 시작과 정지

- 감시 버튼은 하나다. `wipsd.service`가 실행 중이면 **감시 정지**, 비활성 또는 실패 상태이면 **감시 시작**을 표시한다.
- 앱은 실행 직후와 이후 2초마다 시스템 서비스 상태를 백그라운드에서 조회한다. 앱 밖에서 서비스를 시작하거나 정지해도 버튼에 반영한다. 상태를 아직 확인하지 못했거나 전환 중이거나 요청을 처리 중이면 버튼을 잠근다.
- 시작과 정지는 제한된 `wipsctl` helper를 Polkit으로 실행한다. 명령이 끝나면 systemd에서 상태를 다시 조회해 버튼을 갱신한다. 정지는 현재 실행을 멈추며 데몬의 부팅 활성화 설정과 Desktop App의 로그인 자동 실행 설정은 유지한다.
- 서비스 실행 상태와 부팅 활성화 상태를 별도 줄로 표시하지 않는다. 로그인 시 앱 자동 실행은 기존 체크박스로 관리하고, 명령 또는 상태 조회 오류는 상태 메시지로 표시한다.
- 입력 소스는 `wipsd` 설정에서 선택한다. 어떤 소스를 사용해도 같은 버튼으로 `wipsd.service`를 시작하고 정지한다.

## 데몬과의 관계

- Desktop App의 시스템 실행 제어는 `systemd`에 전달된다.
- Desktop App과 Event Handler 사이에는 직접적인 요청·응답 상호작용이 존재하지 않는다.
- 공격 및 감시 실패 알림은 Desktop App을 통하지 않고 Notification Bridge와 Linux 데스크톱 알림 서비스를 통해 표시된다.
- Notification Bridge는 별도 systemd user service이므로 Desktop App이 시작·종료하거나 생존 상태를 감시하지 않는다. Desktop App 종료도 Bridge 생명주기에 영향을 주지 않는다.

## 공격 기록 조회

- Desktop App은 공격 기록 디렉터리의 완성된 `AttackRecord` 파일을 읽어 전체 공격 횟수와 최근 공격을 표시한다.
- 로컬 입력으로 설정하면 같은 목록에서 해당 입력의 분리된 공격 기록 디렉터리를 읽는다. 입력 설정은 감시를 정지한 상태에서 변경한다.
- 기록 파일은 Event Handler가 한 번 생성한 뒤 수정하지 않으므로 Event Handler의 기록과 Desktop App의 조회가 동시에 이루어질 수 있다.
- Desktop App의 파일 접근 범위에는 개발자용 감시 실패 기록 디렉터리가 포함되지 않는다.
