# Desktop App

Linux에서 WIPS 데몬을 제어하고 확정 공격 기록을 조회하는 Tkinter 앱이다. UI는 `app.py`, 실행 진입점은 `__main__.py`다.

## 구현

- **서비스 제어:** `systemd.py`가 공개 상수 `WIPSD_SYSTEMD_UNIT`으로 서비스 상태를 확인하고, 감시 시작 시 Polkit으로 설치된 `wipsctl` helper의 승인을 요청한다. helper만 `systemctl enable --now`를 수행하며 호출은 UI를 멈추지 않도록 백그라운드에서 실행한다.
- **공격 기록:** `records.py`가 `ATTACK_RECORD_DIRECTORY`만 읽고 `decode_attack_record()`로 각 JSON을 검증한다. 전체 건수와 최신순 기록을 표시하며 5초마다 새로 고친다. 실패 기록 디렉터리는 읽지 않는다.
- **사용자 설정:** `settings.py`가 언어(`ko`, `en`)를 `${XDG_CONFIG_HOME:-~/.config}/deauth-wips/desktop.json`에 저장한다. 로그인 자동 실행은 XDG `autostart/deauth-wips.desktop` 항목으로 관리한다.
- **계층 경계:** 공격 기록은 contracts의 `AttackRecord` 스키마와 codec을 따른다. 앱은 Event Handler와 직접 통신하지 않으며 공격·감시 실패 알림은 Notification Bridge의 책임이다.
- **시연:** **시연 시작**은 사용자 권한의 `wipsd --demo`를 시작하고 같은 목록에서 시연 기록을 표시한다. 별도 터미널에서 `deauth-wips-mock-streamer --once`를 실행하면 제품이 합성 입력을 처리한다. 알림은 같은 사용자 세션의 Notification Bridge로 전달하며 `[DEMO]`로 표시한다. 시연 종료나 창 닫기는 시연 프로세스를 중지한다.

## 실행

저장소 루트에서 제품 진입점을 실행한다.

```bash
python3 cmd/desk-app
```

`python3 -m desk_app`은 개발 중 모듈 실행을 위한 동일 기능의 보조 경로다.

Python `tkinter`, Linux `systemctl`과 Polkit이 필요하다. 패키지 설치 후 감시 시작에는 관리자 인증이 필요하다.

로컬 요구사항 테스트:

```bash
python3 -m unittest discover -s tests -p "test_desk_app.py" -v
```
