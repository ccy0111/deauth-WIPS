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

저장소를 클론한 폴더의 루트에서 실행한다. Python 3.10 이상과 Scapy·Rich가 필요하다. `wifi_monitor`는 pip 패키지가 아니라 저장소의 `libs/wifi_monitor.py`다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install 'scapy>=2.6,<3' 'rich>=13,<15'
.venv/bin/python -m unittest tools.wifi_monitor_validator.test_monitor -v
```

정상 결과는 `Ran 8 tests`, `OK`다. 제품 서비스에는 포함하지 않는 개발용 도구이며, 역할·입출력·경로 문제 확인은 [설계 명세](../../docs/design/tools/wifi_monitor_validator/README.md)를 따른다.

파일 직접 실행도 지원한다: `.venv/bin/python tools/wifi_monitor_validator/test_monitor.py -v`.

VS Code에서 `Import could not be resolved`가 보이면 리포 루트를 열고 **Python: Select Interpreter**에서 이 리포의 `.venv/bin/python`을 선택한다. 패키지를 다른 Python에 설치해도 현재 편집기가 사용하는 환경에는 적용되지 않는다.
