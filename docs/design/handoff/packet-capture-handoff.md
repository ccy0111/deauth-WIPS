# Packet Capture 인수인계

2026-10-03 · integration/packet-capture · 기능 명세 / 공개 인터페이스 / 검증 결과
Packet capture기의 기능을 독립적으로 수행 가능한 packet_capture_validator를 동작하는 방법과 출력을 기술한 문서이다.

## 1. 구현한 기능

Linux 모니터 인터페이스 또는 완료된 PCAP을 읽고, 선택한 관리 프레임을 공용 Python 객체로 변환해 큐로 전달한다. 구현은 `src/packet_capture/`, 독립 검증 실행기는 `tools/packet_capture_validator/validate.py`에 있다.

| 기능 | 동작과 제약 |
|---|---|
| 실시간 입력 | 준비된 monitor 인터페이스에서 수집한다. 지정 채널을 시작 시와 실행 중 확인하며 직접 변경하지 않는다. |
| 프레임 필터 | management(기본): 모든 관리 프레임. disconnect: Deauth + Disassoc. deauth: type=0, subtype=12만 선택한다. |
| 대상 제한 | BSSID를 선택적으로 지정한다. 프레임 필터와 BSSID 조건을 모두 만족해야 전달한다. |
| 객체·순서 | 패킷별 NormalizedEvent를 생성하고 크기가 제한된 큐에 FIFO로 넣는다. 재전송은 보존한다. |
| PCAP 저장 | 선택한 원본 프레임을 새 파일로 저장한다. 덮어쓰기를 막고 기본 64 MiB 상한을 적용한다. |
| PCAP 재분석 | 실시간 입력과 같은 정규화 함수를 사용한다. strict는 시각 역전 시 실패, clamp는 객체 시각을 직전 최댓값으로 보정한다. |
| 실패·종료 | 권한·장치·채널·입출력 오류, 큐 포화 등을 ComponentFailure로 전달한다. stop() 후 자원을 닫고 스레드를 종료한다. |

### 1) 필터와 출력의 의미

`disconnect`는 프로젝트가 만든 필터 이름이며 IEEE 802.11의 별도 프레임 종류가 아니다. `--frames deauth`도 패킷 선택 옵션이며 공격 여부를 판정하지 않는다.

검증기 JSON은 약 2초마다 출력하는 누적 통계다. Detector 입력은 패킷별 Python 객체다.

### 2) 연결 파이프라인

| 실행 경로 | 흐름과 현재 상태 |
|---|---|
| validate | 무선/PCAP → Capture → NormalizedEvent → 큐 → 검증기 건수 집계 |
| check_detector | 완료된 PCAP → 같은 Capture·객체·큐 → 튜닝용 detect() → 구간별 판정. 오프라인 연결 확인 완료 |
| 서비스 통합 | 실시간 Capture → Detector Worker → 공용 DetectionResult → Event Handler. 후속 연결 작업 |

`check_detector`는 파일의 객체를 모두 모은 뒤 판정한다. 두 검증기는 각각 자체 Capture·큐를 구성한다.

### 3) 사용 조건과 범위

Python 3.10 이상·Scapy가 필요하다. Linux 실수신은 monitor mode·고정 채널·권한을 준비한다. duration 생략 시 계속 수집하며 백그라운드 실행은 systemd 등에서 관리한다.

clamp는 원본을 보존하고 객체 시각만 보정한다. 판정에 영향을 줄 수 있어 보정 건수·최대 보정량을 확인한다.

실수신·백그라운드 절차는 `tools/packet_capture_validator/README.md`를 따른다.

<!-- page -->

## 2. 공개 인터페이스와 호출 준비

공용 정의는 `src/contracts/`에 있다. `packet_capture/interaction-schema.json`과 공용 `schemas/normalized-event.schema.json`은 `docs/design/system_architecture/` 아래에서 확인한다. import는 Event Handler와 같은 `contracts`로 통일한다.

### 1) 전달 객체

| NormalizedEvent 필드 | 자료형·내용 |
|---|---|
| source_id / source_record_id | str / str: 세션 ID / 관찰 순번. 필터 제외 시 번호가 건너뜀 |
| event_time | float: 실시간 공용 시계 / PCAP 첫 패킷 기준 경과 초 |
| frame_type / frame_subtype | int 또는 None: 관리 프레임 0 / Deauth 12·Disassoc 10·Beacon 8 |
| sa / da / bssid | str 또는 None: addr2 / addr1 / addr3. 소문자 MAC |
| sequence_number / retry | int 또는 None: 순번 0~4095 / bool 또는 None: 재전송 여부 |

10개 필드를 가진 불변 객체를 같은 프로세스의 큐에 FIFO로 전달한다. JSON 변환은 없다. retry 제거는 Detector 책임이다. RSSI·Reason code는 공용 필드에 없으며 오류는 별도 큐의 `ComponentFailure`로 전달한다.

### 2) 실행 전 준비

3쪽의 의존성 설치 후, Linux 인터페이스의 monitor mode·채널·캡처 권한을 준비한다. 리포 루트에서 다음 경로를 설정한다. `src.contracts`와 혼용하지 않는다.

```bash
export PYTHONPATH="$PWD/src"
```

mon0·채널 6은 실제 값으로 바꾼다. events·failures는 이벤트·실패 큐, clock은 경과 초를 반환한다.

```python
import time
from queue import Queue, SimpleQueue
from packet_capture import LinuxMonitorSource, PacketCapture
source = LinuxMonitorSource("mon0", channel=6)
events = Queue(maxsize=1024)
failures = SimpleQueue()
started = time.monotonic()
clock = lambda: time.monotonic() - started
capture = PacketCapture(
    source, events, failures, clock, frame_scope="deauth",
)
```

### 3) 연결·시작·종료 순서

| 순서 | 통합 실행부(Bootstrap)가 할 일 |
|---|---|
| 1. 소비자 연결 | Bootstrap이 같은 events·clock을 양쪽에 전달한다. Capture는 events.put(event), Worker는 events.get(timeout=...)을 수행한다. |
| 2. 수집·처리 | 소비 루프 준비 후 capture.start(). Worker가 판정하고 failures는 Event Handler로 전달한다. |
| 3. 종료 | capture.stop() → capture.join() 순서로 종료한다. 소비자도 종료 정책에 따라 정리한다. |

**Detector Worker 연결은 별도 구현이 필요하다.** 위 코드는 준비까지만 수행한다. start 직후 stop을 호출하지 않는다. 소비자가 없으면 큐 포화로 실패한다. Detector와 검증기가 같은 큐를 함께 소비하지 않도록 한다.

<!-- page -->

## 3. 검증기 실행과 결과

### 1) 클론 후 설치·자동 검증

클론한 저장소 루트에서 실행한다. Python 3.10 이상이 필요하며 공유 폴더 복사·rsync는 생략한다.

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m tools.packet_capture_validator.validate --help
.venv/bin/python -m unittest tools.packet_capture_validator.test_capture \
  tools.packet_capture_validator.test_detector_bridge \
  tools.wifi_monitor_validator.test_monitor -v
```

위 테스트는 무선 장비 없이 실행한다. Kali 실수신 도구 설치: `sudo apt install -y iw iproute2 usbutils aircrack-ng`. monitor mode·채널·권한도 준비한다.

### 2) PCAP 왕복·Detector 연결 확인

```bash
test_dir=$(mktemp -d /tmp/wips-check.XXXXXX)
.venv/bin/python -m tools.packet_capture_validator.make_fixture \
  "$test_dir/fixture.pcap"
.venv/bin/python -m tools.packet_capture_validator.validate \
  --read "$test_dir/fixture.pcap" --frames deauth \
  --write "$test_dir/deauth.pcap"
.venv/bin/python -m tools.packet_capture_validator.validate \
  --read "$test_dir/deauth.pcap" --frames deauth
.venv/bin/python -m tools.packet_capture_validator.check_detector \
  --read "$test_dir/deauth.pcap"
```

| 실행 | 기대 결과 |
|---|---|
| 자동 테스트 | Capture 24 + 오프라인 연결 4 + 초기 모니터 8 = 36개 통과 |
| 합성 입력·저장 | observed=7, ignored=5, emitted=consumed=deauth=2 |
| 저장 PCAP 재분석 | completed, observed=emitted=consumed=deauth=2, queued=0 |
| 튜닝용 Detector 연결 | completed, detector_input_events=2, detection_results=1, WARNING=1. 원본·retry 2건 중 중복 1건 제거 |

`check_detector`는 저장된 final-test.json을 사용한다. states는 BSSID별 구간 판정 수다. 실제 PCAP은 --read 경로를 바꾸며 시각 역전 시 --pcap-time-policy clamp를 선택한다. 최대 Deauth 10만 건·1시간 제한이 있다.

### 3) 확인한 결과와 남은 작업

| 구분 | 확인 내용 |
|---|---|
| 사용자 Kali 실측 | Deauth 15,273건 저장·재분석 및 공용 클래스 일치 확인. 이전 5,120건은 튜닝용 Detector에 입력해 205개 ATTACK 구간 확인 |
| 후속 검증 | 서비스용 Detector·알림 연결, AWID3 기대값 비교, Wireshark 필드 대조·USB 분리·장시간 수집 |

Detector 연결 상세: `tools/packet_capture_validator/README.md` 6절. 초기 모니터 명세: `docs/design/tools/wifi_monitor_validator/README.md`.
