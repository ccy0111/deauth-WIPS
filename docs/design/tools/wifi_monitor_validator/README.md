# Wi-Fi 프레임 관찰 도구와 검증기

## 1. 무엇을 하는가

`wifi_monitor.py`는 무선 인터페이스에서 **Deauthentication·Disassociation 프레임을 수신**해 터미널에 표시하고 PCAP으로 저장하는 개발용 관찰 도구다. 저장된 PCAP을 읽어 같은 필드를 확인할 수도 있다. 패킷을 송신하지 않는다.

`test_monitor.py`는 이 관찰 도구의 파싱·필터·저장 기능을 합성 패킷으로 확인하는 자동 테스트다. 두 파일은 입력과 실행 목적이 다르다.

| 파일 | 역할 | 입력·결과 |
|---|---|---|
| `libs/wifi_monitor.py` | 실제 수신 또는 파일 분석 | 무선 인터페이스/PCAP → 최근 이벤트 표·누적 개수·선택적 PCAP 저장 |
| `tools/wifi_monitor_validator/test_monitor.py` | 관찰 도구의 자동 검증 | 합성 패킷·임시 PCAP → 테스트 8개의 성공/실패 |

서비스용 Capture는 `src/packet_capture/`에 있다. 이 문서의 관찰 도구와 검증기는 개발 중 수신·필드 처리를 확인할 때 사용하며 제품 실행 흐름에 포함하지 않는다.

## 2. 기능과 확인할 수 있는 내용

### 1) 관찰 도구의 기능

| 기능 | 확인할 수 있는 내용 |
|---|---|
| 프레임 구분 | 수신한 연결 해제 프레임이 Deauth인지 Disassoc인지 |
| BSSID 필터 | 지정한 AP의 BSSID와 일치하는 프레임. 생략하면 모든 BSSID를 대상으로 처리 |
| 최근 이벤트 표 | 시각, 유형, 출발지·목적지 MAC, Reason code, RSSI(dBm) |
| 추가 필드 | 터미널 너비가 120열 이상이면 주파수(MHz), sequence number, retry도 표시 |
| 누적 통계 | 입력으로 관찰한 전체 개수(Observed), 필터를 통과한 Deauth·Disassoc 개수 |
| 저장·재분석 | 선택된 원본 프레임을 PCAP으로 저장하고 다시 읽어 필드·개수를 확인 |
| 예외 처리 | 누락된 RSSI는 N/A, 해석할 수 없는 Reason은 Unreadable, 보호된 본문은 Protected로 표시 |

최근 이벤트 행 수는 `--rows`로 제한하지만 누적 개수는 계속 증가한다. `--write`로 저장할 때도 화면에 남은 행만 저장하는 것이 아니라 필터를 통과한 프레임을 기록한다. 기존 출력 파일은 덮어쓰지 않는다.

### 2) 결과 해석

- Deauth 또는 Disassoc가 표시되면 해당 프레임을 입력에서 관찰하고 필드를 추출한 것이다. 실제 무선 수신 여부를 보려면 `--iface`로 실행한다.
- 개수가 0이어도 오류라고 단정할 수 없다. 해당 프레임 발생 여부와 BSSID·채널·신호·장치 상태를 함께 확인한다. Beacon은 이 도구의 이벤트 표에 표시하지 않는다.
- Deauth 강조 표시는 유형 구분이다. 정상 연결 해제에서도 발생할 수 있으므로 이 도구는 공격 여부를 판정하지 않는다.
- `Frame`은 화면 표시용 모델이다. Detector에 전달하는 공용 `NormalizedEvent`와 큐·실패 전달은 별도 [Packet Capture 검증기](../../../../tools/packet_capture_validator/README.md)가 다룬다.

### 3) 자동 테스트로 확인하는 내용

8개 테스트는 프레임 구분·BSSID 필터·메타데이터 추출, 보호되거나 잘린 Reason 처리, 최근 이력 제한·누적 집계, PCAP 왕복·빈 파일·덮어쓰기 방지, 잘못된 실행 인수를 확인한다.

정상 결과는 `Ran 8 tests`, `OK`다. 이때 입력은 코드로 만든 패킷과 임시 파일이며 무선 장비를 열지 않는다. 따라서 자동 테스트 결과와 실제 인터페이스 수신 결과는 각각 기록한다.

## 3. 사용 방법

명령은 모두 **저장소 루트**에서 실행한다. `--help`로 관찰 도구의 전체 옵션을 볼 수 있다.

### 1) 환경 설치

Kali에서 Python 도구가 없다면 먼저 설치한다. macOS에서 오프라인 테스트만 할 경우 Python 3.10 이상을 준비한다.

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip
```

가상환경이 없다면 생성하고 필요한 패키지를 설치한다. requirements 파일과 가상환경은 각자 로컬에서 관리한다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install 'scapy>=2.6,<3' 'rich>=13,<15'
.venv/bin/python libs/wifi_monitor.py --help
```

### 2) 무선 장비 없이 자동 테스트

```bash
.venv/bin/python -m unittest tools.wifi_monitor_validator.test_monitor -v
```

파일을 직접 실행하는 방식도 지원한다.

```bash
.venv/bin/python tools/wifi_monitor_validator/test_monitor.py -v
```

### 3) 실제 무선 프레임 수신·저장

Linux에서 USB 무선 장치를 연결하고 monitor mode와 대상 AP 채널을 먼저 설정한다. 아래 `mon0`는 준비한 인터페이스 이름으로 바꾼다. BSSID 입력에는 본인 소유 테스트 AP의 주소를 사용한다.

```bash
iface="mon0"
iw dev "$iface" info
printf '대상 AP의 BSSID: '
read -r bssid
capture_dir=$(mktemp -d "$HOME/wifi-monitor.XXXXXX")
sudo .venv/bin/python libs/wifi_monitor.py \
  --iface "$iface" --bssid "$bssid" \
  --duration 60 --rows 15 \
  --write "$capture_dir/monitor.pcap"
```

`iw` 출력에서 `type monitor`와 대상 AP의 채널을 확인한 뒤 실행한다. 도구는 채널·모드를 설정하지 않는다. `--duration`은 수신 시간이며 생략하면 Ctrl+C 등 종료 요청까지 실행한다. `--write`를 생략하면 파일을 저장하지 않는다. 같은 파일명으로 다시 저장하려면 새 출력 경로를 사용한다.

### 4) 저장한 PCAP 재분석

위 명령과 같은 터미널에서 실행한다. root로 저장한 파일을 읽기 위해 sudo를 사용한다. 일반 사용자에게 읽기 권한이 있는 파일은 sudo 없이 분석할 수 있다.

```bash
sudo .venv/bin/python libs/wifi_monitor.py \
  --read "$capture_dir/monitor.pcap" --plain
```

`--plain`은 중간 화면 갱신 없이 마지막 표와 누적 통계만 출력한다. 별도 파일을 분석할 때는 `--read` 뒤를 실제 PCAP/PCAPNG 경로로 바꾼다. 파일 분석에는 `--duration`을 사용하지 않는다.

## 4. 실행 전 검토 사항과 환경 점검

| 항목 | 자동 테스트·PCAP 분석 | 실제 무선 수신 |
|---|---|---|
| Python | 프로젝트 기준 3.10 이상, 리포의 .venv 사용 | 동일 |
| Python 패키지 | 위 설치 명령으로 Scapy·Rich 설치 | 동일 |
| OS·장비 | 무선 장비 불필요. macOS에서 자동 테스트 확인 | Linux, monitor mode 지원 어댑터·드라이버 |
| 인터페이스·채널 | 필요 없음 | 실제 인터페이스 이름, monitor mode, 대상 AP와 같은 채널 |
| VM | 일반 파일 접근 가능 여부 | USB 무선 장치가 게스트 Linux에 연결되어 있는지 확인 |
| 권한 | 입력 파일 읽기·출력 폴더 쓰기 권한 | 캡처 권한 필요. 위 예시는 sudo 사용 |
| 화면·저장 공간 | 넓은 터미널에서 추가 열 표시 | 장시간 저장 전 용량 확인. 자동 파일 분할·순환 저장 기능 없음 |

Kali에서 실수신 점검 명령이 없다면 `sudo apt install -y iw usbutils`로 설치한다. `lsusb`로 USB 연결을, `iw dev`로 무선 인터페이스를 확인한다. 다른 프로그램이 같은 무선 장치의 채널을 바꾸지 않는지도 확인한다.

### Import 경고 확인

`wifi_monitor`는 pip로 설치하는 외부 패키지가 아니라 저장소 내부 모듈이다.

```bash
ls libs/wifi_monitor.py
.venv/bin/python -c 'import libs.wifi_monitor as m; print(m.__file__)'
```

VS Code에서 `Import could not be resolved`가 표시되면 저장소 루트를 열고 **Python: Select Interpreter**에서 해당 리포의 `.venv/bin/python`을 선택한다. `scapy`·`rich`를 찾지 못하면 같은 가상환경에 위 Scapy·Rich 설치 명령을 실행했는지 확인한다.
