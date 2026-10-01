# Desktop App

Linux에서 WIPS 데몬을 제어하고 확정 공격 기록을 조회하는 Tkinter 앱이다. UI는 `app.py`, 실행 진입점은 `__main__.py`다.

## 구현

- **서비스 제어:** `systemd.py`가 공개 상수 `WIPSD_SYSTEMD_UNIT`으로 서비스 상태를 확인하고, 감시 시작 시 `systemctl enable --now`를 요청한다. 호출은 UI를 멈추지 않도록 백그라운드에서 실행한다. 서비스 unit 파일은 별도로 설치되어 있어야 한다.
- **공격 기록:** `records.py`가 `ATTACK_RECORD_DIRECTORY`만 읽고 `decode_attack_record()`로 각 JSON을 검증한다. 전체 건수와 최신순 기록을 표시하며 5초마다 새로 고친다. 실패 기록 디렉터리는 읽지 않는다.
- **사용자 설정:** `settings.py`가 언어(`ko`, `en`)를 `${XDG_CONFIG_HOME:-~/.config}/deauth-wips/desktop.json`에 저장한다. 로그인 자동 실행은 XDG `autostart/deauth-wips.desktop` 항목으로 관리한다.
- **계층 경계:** 공격 기록은 contracts의 `AttackRecord` 스키마와 codec을 따른다. 앱은 Event Handler와 직접 통신하지 않으며 공격·감시 실패 알림은 Notification Bridge의 책임이다.

## 실행

저장소 루트에서 실행한다.

```bash
PYTHONPATH=src python3 -m desk_app
```

Python `tkinter`와 Linux `systemctl`이 필요하다. Tk가 별도 패키지인 배포판에서는 시스템 패키지를 설치한다. 서비스 시작에는 권한 승인이 필요할 수 있다.

로컬 요구사항 테스트:

```bash
python3 -m unittest discover -s tests -p "test_desk_app.py" -v
```