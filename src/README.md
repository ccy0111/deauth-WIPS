# src

Deauth 탐지·차단 서비스의 핵심 구현을 둔다. 실행 진입점이나 실험용 코드는 넣지 말고, 재사용 가능한 도메인 로직과 무선 패킷 처리 코드를 중심으로 구성한다.

- [`contracts/`](contracts/): Packet Capture, Detector, Event Handler, Desktop App과 Notification Bridge가 공유하는 공개 데이터 모델 및 파일 저장 위치
- [`detector/`](detector/): 공용 튜닝 파라미터를 사용하는 실시간 Window·BSSID별 Deauthentication 후보 판정과 단일 FIFO Worker
