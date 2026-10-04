# wifi_monitor_validator

## 1. 역할과 위치

초기 프레임 관찰 도구인 `libs/wifi_monitor.py`의 동작을 확인하는 개발용 회귀 테스트다. 서비스용 Packet Capture나 Detector Worker를 실행하는 코드가 아니며, 제품 실행 과정에 포함하지 않는다.

| 파일 | 역할 |
|---|---|
| `libs/wifi_monitor.py` | Deauth·Disassoc 필드를 추출하고 Rich 화면·PCAP 입출력을 제공하는 초기 관찰 도구 |
| `tools/wifi_monitor_validator/test_monitor.py` | 위 도구의 `Monitor`, `parse_frame` 및 CLI를 검증하는 unittest 8개 |
| `requirements.txt` | 공용 외부 Python 패키지. 이 검증은 Scapy·Rich를 사용하며 pyarrow는 데이터 처리용 |

`wifi_monitor`는 저장소 내부 모듈이다. pip로 설치할 의존성은 Scapy와 Rich이며, `wifi_monitor`라는 외부 패키지를 설치하지 않는다. 테스트는 저장소 루트에서 `libs.wifi_monitor`를 가져오고 CLI는 실제 파일 경로로 실행한다.

## 2. 입력·출력과 검증 범위

| 구분 | 내용 |
|---|---|
| 입력 | Scapy로 생성한 익명 합성 프레임과 임시 PCAP |
| 파싱 | Deauth·Disassoc 구분, BSSID 필터, RSSI·주파수·sequence·retry·보호 비트 |
| 예외 입력 | 누락 메타데이터, 잘린 reason code, 비 802.11 프레임, 잘못된 CLI 인수 |
| 기록 | 최근 이력 크기 제한, 누적 건수, PCAP 왕복, 빈 PCAP, 덮어쓰기 방지 |
| 결과 | unittest의 성공·실패와 오류 설명. 정상 시 `Ran 8 tests`, `OK` |

테스트 자체는 실제 무선 장비를 열거나 패킷을 송신하지 않는다. 모니터의 `Frame`은 공용 `contracts.NormalizedEvent`와 다른 모델이다. 공용 객체·큐·실패 전달은 `tools/packet_capture_validator/`가 검증한다. 이 테스트 통과는 실장비 수신이나 공격 탐지 정확도 검증을 의미하지 않는다.

## 3. 재현 방법

저장소를 클론한 폴더의 루트에서 실행한다. Python 3.10 이상을 사용하며 무선 장비와 sudo는 필요 없다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest tools.wifi_monitor_validator.test_monitor -v
```

Kali에서 venv 생성 도구가 없다면 먼저 `sudo apt install -y python3-venv python3-pip`를 실행한다. 실제 무선 수집에 필요한 `iw`·드라이버·monitor mode 설정은 이 오프라인 테스트의 전제 조건이 아니다.

## 4. 모듈 경로 문제 확인

```bash
ls libs/wifi_monitor.py
.venv/bin/python -c 'import libs.wifi_monitor as m; print(m.__file__)'
```

파일이 없다면 저장소 버전과 이동 이력을 확인한다. 파일이 있는데 편집기에 경고만 보인다면 저장소 루트를 작업 폴더로 열고 `.venv/bin/python`을 인터프리터로 선택한다. 실제 예외가 `No module named scapy` 또는 `rich`이면 위 의존성 설치를 다시 확인한다. 내부 모듈 이동 문제는 pip 의존성 추가만으로 해결되지 않는다.
