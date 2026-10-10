# Fake D-Bus Notification Service

Kali Linux의 private session bus에서 `org.freedesktop.Notifications`를 모사한다. Notification Bridge가 보낸 `Notify` 인자를 JSON Lines로 기록하고 성공, 지연, 오류 또는 연결 종료 응답을 재현한다.

## 요구 환경

- Linux와 `dbus-run-session` (`dbus-daemon` 패키지)
- 루트 `requirements.txt`의 `dbus-next`

저장소 루트에서 다음과 같이 실행한다.

```bash
dbus-run-session -- python3 -m tools.fake_dbus_notification_service \
  --mode success \
  --events-file /tmp/deauth-wips-fake-notifications.jsonl
```

서비스 이름을 확보하면 `ready` 이벤트를 기록하고 종료 신호까지 기다린다. `Notify` 호출마다 원래 인자와 선택한 동작을 `notify` 이벤트로 기록한다. `--events-file`을 생략하면 표준 출력에 기록한다.

`delay`는 `--delay-seconds`, `success`와 `delay`는 `--first-notification-id`로 동작을 조절한다. 출력 파일은 테스트별 임시 디렉터리에 두며 합성 title과 body만 사용한다.

Bridge와 함께 테스트할 때는 하나의 `dbus-run-session` 안에서 이 서비스와 `cmd/notification-bridge`를 별도 프로세스로 시작한다. 테스트 종료 시 두 프로세스에 `SIGTERM`을 보내고 private bus 세션을 끝낸다.
