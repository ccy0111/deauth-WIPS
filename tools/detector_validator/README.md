# Detector Validator

실시간 Detector가 시스템 아키텍처 명세와 파라미터 튜너의 Detector Core 규칙을 따르는지 검증한다. 합성 `NormalizedEvent`와 제어 가능한 단조 시계만 사용하며 실제 무선 인터페이스나 패킷 캡처를 사용하지 않는다.

## 검증 범위

- 튜너 Detector Core와 retry 중복 제거, burst 점수 및 후보 상태 판정 일치
- `contracts/params.py`의 현재 튜닝 파라미터 사용
- 최초 이벤트 기준 Window, 겹치는 Window와 양끝 포함 경계
- 패킷 공백 중 Window 확정과 빈 Window 미출력
- 같은 시각 입력의 FIFO 처리와 확정된 Window에 대한 늦은 이벤트 제외
- Detector의 `ATTACK`이 시스템 확정이나 알림이 아닌 Window/BSSID 후보임을 확인
- 단조 시계 위반 및 잘못된 입력의 `ComponentFailure` 변환
- 종료 시 미완료 Window 폐기

## 실행

저장소 루트에서 실행한다.

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. python3 -m unittest \
  tools.detector_validator.test_detector -v
```
