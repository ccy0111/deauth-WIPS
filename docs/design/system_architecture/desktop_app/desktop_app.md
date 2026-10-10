# Desktop App 기능 명세

## 계층별 역할

Desktop App은 사용자의 조작을 받아 WIPS 시스템 실행과 사용자 환경 설정을 제공하고 기록된 공격 결과를 표시하는 그래픽 프로그램 계층이다.

## 입력

- 시스템 실행과 환경 설정에 관한 사용자 조작
- `/var/lib/deauth-wips/records/attacks/`에 기록된 `AttackRecord` JSON 파일

## 출력

- `systemd`에 전달하는 `wipsd` 서비스 등록·활성화·실행 요청
- Desktop App 내부에서 관리하는 자동 실행 및 언어 설정
- 공격 횟수와 최근 공격 기록의 화면 표시

Desktop App이 실행을 요청하는 systemd unit 이름은 공용 값 `WIPSD_SYSTEMD_UNIT`으로 표현한다.

## 데몬과의 관계

- Desktop App의 시스템 실행 동작은 Event Handler가 아니라 `systemd`에 전달된다.
- Desktop App과 Event Handler 사이에는 직접적인 요청·응답 상호작용이 존재하지 않는다.
- 공격 및 감시 실패 알림은 Desktop App을 통하지 않고 Notification Bridge와 Linux 데스크톱 알림 서비스를 통해 표시된다.
- Notification Bridge는 별도 systemd user service이므로 Desktop App이 시작·종료하거나 생존 상태를 감시하지 않는다. Desktop App 종료도 Bridge 생명주기에 영향을 주지 않는다.

## 공격 기록 조회

- Desktop App은 공격 기록 디렉터리의 완성된 `AttackRecord` 파일을 읽어 전체 공격 횟수와 최근 공격을 표시한다.
- 기록 파일은 Event Handler가 한 번 생성한 뒤 수정하지 않으므로 Event Handler의 기록과 Desktop App의 조회가 동시에 이루어질 수 있다.
- Desktop App의 파일 접근 범위에는 개발자용 감시 실패 기록 디렉터리가 포함되지 않는다.
