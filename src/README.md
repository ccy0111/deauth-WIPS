# src

Deauth 탐지·차단 서비스의 핵심 구현을 둔다. 실행 진입점이나 실험용 코드는 넣지 말고, 재사용 가능한 도메인 로직과 무선 패킷 처리 코드를 중심으로 구성한다.

- [`contracts/`](contracts/): Packet Capture, Detector, Event Handler, Desktop App과 Notification Bridge가 공유하는 공개 데이터 모델 및 파일 저장 위치
- [`notification_bridge/`](notification_bridge/): 사용자 세션에서 NotificationEvent를 받아 Freedesktop D-Bus 알림으로 변환하는 어댑터
- [`release_builder/`](release_builder/): 제품 코드를 Debian 패키지와 GPL 대응 소스 릴리스로 조립하는 빌더
