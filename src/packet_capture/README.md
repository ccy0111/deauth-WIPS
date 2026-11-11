# Packet Capture

준비된 Linux monitor 인터페이스에서 관리 프레임을 읽어 `contracts.NormalizedEvent`를 Detector 입력 큐에 전달한다. 치명적 실패는 별도 큐에 `ComponentFailure` 한 건으로 전달한다. Python 3.10 이상과 Scapy가 필요하다.

`wipsd`를 `source = "local"`로 설정하면 같은 수집 계층이 [로컬 합성 입력 채널](../../docs/design/system_architecture/packet_capture/local-input.md)을 읽는다.

## 공개 인터페이스

서비스 실행기는 `src/`를 Python import 경로에 추가한다. 저장소 루트에서 직접 호출할 때는 `export PYTHONPATH="$PWD/src"`로 준비한다. Event Handler와 동일하게 `from contracts import ...`, `from packet_capture import ...`를 사용한다. `src.contracts`와 혼용하면 같은 파일도 서로 다른 클래스로 로딩될 수 있다. 검증기는 패키지 초기화에서 이 경로를 준비한다.

```python
import time
from queue import Queue, SimpleQueue
from packet_capture import LinuxMonitorSource, PacketCapture

events = Queue(maxsize=1024)
failures = SimpleQueue()
origin = time.monotonic()
clock = lambda: time.monotonic() - origin  # Detector에도 같은 함수를 전달
capture = PacketCapture(LinuxMonitorSource("mon0", channel=1), events, failures, clock)
capture.start()
# Detector가 events를, Event Handler가 failures를 지속적으로 소비해야 한다.
# 종료 시:
capture.stop()
capture.join()
```

`PacketCapture` 객체 하나는 세션 하나다. 새 객체마다 새로운 `source_id`가 생긴다. 같은 시각의 이벤트도 관찰 순서로 전달하며 `source_record_id`는 관찰 순번의 문자열이다.

- `frame_scope="deauth"`는 Deauth(type=0, subtype=12)만 전달한다. `management` 기본값은 모든 관리 프레임, `disconnect`는 Deauth와 Disassoc를 전달한다. 이 이름들은 프로젝트에서 정한 필터 옵션이며, `disconnect`는 IEEE 802.11의 별도 프레임 유형이 아니다. `wipsd` Bootstrap과 제품 CLI는 `deauth`를 사용한다.
- Deauth 전용 필터도 재전송을 보존하고 같은 공용 `NormalizedEvent`를 전달한다. Deauth만 입력하면 첫 Deauth가 첫 Window의 시작점이 되며 이벤트가 없는 구간은 탐지 결과를 만들지 않는다.
- 관리 프레임에 한정하여 addr2/addr1/addr3를 SA/DA/BSSID로 사용한다. 알 수 없는 주소는 `None`이다. retry 제거와 공격 판정은 수행하지 않는다.
- 크기가 제한된 큐가 지정 시간 안에 비워지지 않으면 실패를 알리고 종료한다. `wipsd`는 런타임 큐 계약에 따라 1,024건과 0.25초를 사용하며, 독립 검증 도구는 부하 시험을 위해 이 값을 덮어쓸 수 있다.
- Linux 입력은 모드와 채널을 시작 시와 약 1초마다 확인한다. 인터페이스가 사라지거나 채널이 바뀌면 실패한다. 외부 명령의 대기는 최대 2초이며, 패킷 수신 대기는 0.2초다.
- 패킷을 전체 보관하지 않고 한 건씩 처리한다. 캡처 중 원시 소켓은 계속 열어 두며 출력 통계는 별도 스레드가 조회한다.
- `PcapSource`는 파일을 한 번 순회한다. `clock=lambda: source.event_time`으로 주입하면 첫 패킷을 0초로 하여 원본 시간 간격을 유지한다. 기본 `timestamp_policy="strict"`는 역순 시각을 실패로 처리한다. `timestamp_policy="clamp"`는 뒤로 가는 객체 시각을 직전 객체 시각으로 보정하며 파일 순서와 원본 패킷 시각은 보존한다. CLI에서는 `--read`에 `--pcap-time-policy clamp`를 추가한다. 계속 쓰는 중인 PCAP은 입력하지 않는다.
- PCAP 재분석 통계의 `timestamp_adjustments`는 객체 시각을 보정한 입력 패킷 수, `max_timestamp_adjustment_seconds`는 최대 보정량이다. 필터에서 제외된 입력도 포함한다. 원본 시각이 이전 최댓값을 따라잡을 때까지 여러 패킷이 같은 객체 시각을 가질 수 있어 burst·Window 판정에 영향을 준다. 보정한 재분석 결과가 실시간 탐지와 동일하다고 가정하지 않는다. 유효하지 않은 NaN·무한대 시각은 두 정책 모두 실패한다.
- 선택적으로 PCAP을 저장한다. 기존 파일을 덮어쓰지 않고 파일 권한은 0600으로 생성한다. 기본 64 MiB 상한 도달 시 실패로 종료하고 앞서 기록된 패킷은 유지한다. 빈 캡처도 유효한 PCAP 헤더를 가진다.
- PCAP에는 원본 주소가 포함된다. 테스트 CLI는 주소를 출력하지 않고 건수만 출력한다.

테스트 소비자가 포함된 실행 예제와 합성 테스트는 [검증 도구](../../tools/packet_capture_validator/README.md)를 참고한다. 실제 `wipsd` 조립과 Event Handler의 영구 기록·알림 처리는 별도 구현이다.
