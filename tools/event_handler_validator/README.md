# Event Handler Validator

Event Handler가 시스템 아키텍처 명세에 정의된 상태 전이와 이벤트별 동작을 따르는지 검증한다. 실제 시스템 디렉터리, Unix socket 또는 데몬을 사용하지 않고 테스트 대역과 임시 디렉터리만 사용한다.

## 검증 범위

- `NORMAL`에서 `ATTACK`으로 진입하는 임계값과 BSSID 비의존성
- 공격 상태 유지, 5초 회복 조건과 새 공격 재진입
- 공격 최초 기록, 최초 알림과 5초 반복 알림
- `ComponentFailure` 기록, 사용자 알림과 감시 중단 요청
- 기록 또는 알림 전달 실패 시 나머지 실패 처리의 지속
- 공격 및 실패 레코드의 독립 JSON 파일 저장

## 실행

저장소 루트에서 실행한다.

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m unittest \
  tools.event_handler_validator.test_event_handler -v
```

테스트는 실제 네트워크 인터페이스나 Notification Bridge에 연결하지 않는다.
