# Wi-Fi 패킷 모니터 검증 도구

`libs/wifi_monitor.py`의 IEEE 802.11 관리 프레임 파싱과 PCAP 처리 동작을 오프라인으로 검증한다. 실제 무선 패킷을 송신하거나 네트워크 인터페이스에서 실시간으로 수집하지 않고, Scapy로 생성한 합성 패킷과 임시 PCAP을 사용한다.

검증 기능:

- Deauthentication·Disassociation 프레임 구분
- 대상 BSSID 필터링
- 보호·재전송 플래그, sequence number, RSSI와 주파수 추출
- 잘린 reason code와 비 802.11 패킷 처리
- 제한된 이벤트 이력과 전체 관찰 패킷 수 집계
- PCAP 읽기·쓰기와 기존 파일 덮어쓰기 방지
- 잘못된 입력 경로, BSSID와 실행 옵션 거부

실행:

Scapy가 설치된 Python 환경에서 실행한다.

```bash
python3 -m unittest tools.wifi_monitor_validator.test_monitor -v
```
