# Event Handler

Event Handler는 Detector의 탐지 결과와 시스템 구성요소의 오류를 받아 기록과 알림으로 전달하는 구성요소입니다.

## 주요 기능

- Detector의 공격 탐지 결과 처리
- 공격 상태 추적 및 반복 알림 방지
- 공격 탐지 기록 저장
- Packet Capture 또는 Detector의 오류 기록 저장
- 공격 및 시스템 오류 알림 생성
- Notification Bridge로 알림 전달
- 치명적인 오류 발생 시 시스템 종료 요청

## 입력

Event Handler는 공용 `contracts` 패키지에서 정의한 데이터를 입력받습니다.

- `DetectionResult`: Detector가 생성한 공격 탐지 결과
- `ComponentFailure`: Packet Capture 또는 Detector에서 발생한 치명적인 오류

## 출력

Event Handler는 처리 결과로 다음 데이터를 생성합니다.

- `AttackRecord`: 공격 탐지 기록
- 오류 기록 파일
- `NotificationEvent`: 사용자에게 전달할 알림
- 시스템 종료 요청

## 처리 흐름

### 공격 탐지

```text
DetectionResult 수신
→ 공격 여부 확인
→ 공격 상태 갱신
→ 공격 기록 저장
→ 사용자 알림 전달
```
