# Packet Capture 테스트

서비스용 수집기의 정규화·큐 전달·실패·종료와 PCAP 왕복 처리를 검증한다. 자동 테스트는 합성 패킷과 가짜 입력을 사용하며 무선 패킷을 송신하지 않는다.

처음 사용하는 팀원은 [인수인계 PDF](../../docs/packet-capture-handoff.pdf)와 [명령 복사용 원문](../../docs/packet-capture-handoff.md)을 먼저 따른다. 이 README는 상세 검증과 개발 이력을 위한 문서다.

## 1. 환경 준비

macOS 또는 Kali의 저장소 루트에서 Python 3.10 이상으로 실행한다. Kali에서는 공유 폴더의 코드를 로컬 디스크에 복사한 뒤 가상환경을 새로 만든다. [VMware 전달 절차](../../docs/design/system_architecture/packet_capture/kali-vmware-runtime.md)

```bash
python3 -m venv .venv
.venv/bin/python -m pip install 'scapy>=2.6,<3' 'rich>=13,<15'
.venv/bin/python -m unittest tools.packet_capture_validator.test_capture tools.wifi_monitor_validator.test_monitor -v
```

Scapy는 새 수집기에서, Rich는 기존 모니터 테스트에서 사용한다. 오프라인 수집기 검증에는 AWID3나 pyarrow가 필요하지 않다.

저장소 루트에서 `.venv/bin/python cmd/packet_capture.py --help` 또는 `-h`로 사용 가능한 옵션과 설명을 확인한다.

## 2. 무선 장비 없이 실행

아래 PCAP 경로가 이미 존재하면 다른 이름으로 바꾼다. 합성 파일의 BSSID는 익명 예시다.

```bash
.venv/bin/python -m tools.packet_capture_validator.make_fixture /tmp/wips-fixture.pcap
.venv/bin/python cmd/packet_capture.py \
  --read /tmp/wips-fixture.pcap --bssid 02:00:00:00:00:01 \
  --write /tmp/wips-selected.pcap
.venv/bin/python cmd/packet_capture.py --read /tmp/wips-selected.pcap
```

첫 실행의 최종 JSON은 `status=completed`, `observed=7`, `emitted=4`, `consumed=4`, `deauth=2`, `disassoc=1`, `beacon=1`이어야 한다. retry 프레임도 그대로 전달하므로 Deauth는 2건이다. 재읽기는 관찰·전달·소비가 모두 4건이어야 한다.

`--frames disconnect`를 추가하면 Deauth·Disassoc 3건만 전달한다. 기본 `management`는 Beacon을 포함해 평상시 수신 상태도 확인할 수 있다. 이 CLI는 Detector 대신 이벤트를 세고 버리는 테스트 소비자를 연결한다. 출력은 공격 판정 결과가 아니다.

Deauth만 전달하려면 다음과 같이 실행한다.

```bash
.venv/bin/python cmd/packet_capture.py \
  --read /tmp/wips-fixture.pcap --frames deauth
```

최종 통계는 `observed=7`, `ignored=5`, `emitted=consumed=deauth=2`, `disassoc=beacon=queued=0`, `status=completed`여야 한다. 재전송도 별도 객체로 전달하므로 Deauth는 2건이다. 실시간 입력에도 같은 `--frames deauth` 옵션을 사용한다.

`management`, `disconnect`, `deauth`는 프로젝트에서 정한 필터 옵션이다. 특히 `disconnect`는 IEEE 802.11의 별도 프레임 유형이 아니다. 옵션은 큐에 넣는 공용 `NormalizedEvent`와 선택적 PCAP 저장 범위를 결정한다. 화면의 JSON은 기본 약 2초마다 출력되는 누적 통계이며 패킷별 객체의 JSON 직렬화가 아니다. Deauth만 입력할 때 Detector의 첫 Window는 첫 Deauth부터 시작한다. 실제 Detector 연결 시 이 입력 범위와 무통신 중 Window 완료 동작을 함께 확인한다.

## 3. Kali에서 airodump-ng와 수신 확인

확인된 환경은 RTL8188FTV / `rtl8xxxu` / `mon0` / monitor mode / 채널 1이다. **실제 대상 AP의 채널을 먼저 확인한다.**

`airodump-ng`는 기본적으로 채널을 순회한다. 병행 테스트에서는 `--channel`에 단일 채널을 지정한다. 프로그램 수집기는 모드·채널을 바꾸지 않으며, 요청한 채널과 다르면 실패로 종료한다. [airodump-ng 공식 사용법](https://www.aircrack-ng.org/doku.php?id=airodump-ng)

터미널 A에서 대상 AP가 1번 채널인 경우:

```bash
sudo airodump-ng --channel 1 mon0
```

특정 AP만 보려면 `--bssid`에 본인 소유 AP의 실제 주소를 지정한다. 터미널 B에서 저장소 루트로 이동한 뒤:

```bash
iw dev mon0 info
sudo .venv/bin/python cmd/packet_capture.py \
  --iface mon0 --channel 1 --duration 30
```

2초 간격으로 익명 JSON 통계가 출력된다. `observed`는 소켓에서 받은 전체 프레임 수, `emitted`는 필터를 통과해 큐에 전달한 수, `consumed`는 테스트 소비자가 읽은 수다. `queued`는 아직 소비하지 않은 이벤트 수다. 무통신 중에는 건수가 그대로이며, 30초 후 정상 종료한다.

- Beacon 수가 증가하면 관리 프레임 수신을 확인할 수 있다.
- Deauth·Disassoc가 0이어도 수집 실패를 의미하지 않는다. 해당 프레임이 실제로 관찰되어야 증가한다.
- `airodump-ng`와 프로그램은 필터와 시작 시점이 다르므로 화면의 전체 건수가 같을 필요는 없다.
- 두 프로그램을 함께 실행했을 때 수신 문제가 생기면 `airodump-ng`를 종료하고 같은 고정 채널에서 수집기를 단독 검증한다. 해당 어댑터의 병행 실행은 Kali에서 확인해야 한다.
- `failed`이면 함께 출력되는 `diagnostic`을 확인한다. USB 연결, monitor mode, 채널, 권한, `iw` 설치 상태를 점검한다.

## 4. 실제 PCAP 저장과 종료 확인

Kali 내부 디렉터리에 최대 64 MiB까지 기록한다. BSSID를 지정하려면 `--bssid` 옵션을 추가한다.

```bash
sudo .venv/bin/python cmd/packet_capture.py \
  --iface mon0 --channel 1 --duration 30 --write /tmp/wips-live.pcap
sudo .venv/bin/python cmd/packet_capture.py --read /tmp/wips-live.pcap
```

원본 PCAP에는 실제 네트워크 식별자가 포함되며 소유자만 읽고 쓸 수 있다. root로 캡처한 파일을 재읽을 때도 접근 권한이 필요하다. Wireshark로 열어 프레임 종류·주소·시퀀스를 비교할 때는 캡처 파일의 읽기 권한을 가진 일반 사용자로 실행한다.

### PCAP timestamps must be nondecreasing 오류

기본 정책 `strict`는 파일 순서에서 기록 시각이 뒤로 가면 중단한다. 사용자의 실제 Deauth PCAP 재분석에서도 이 검사가 발생했다. 로그만으로 시각 역전의 원인이나 크기는 확인할 수 없다. 원본 파일을 보존하면서 끝까지 읽으려면 다음과 같이 명시적으로 `clamp`를 선택한다.

```bash
sudo .venv/bin/python cmd/packet_capture.py \
  --read /tmp/wips-live.pcap --frames deauth --pcap-time-policy clamp
```

- `clamp`는 프로젝트의 재분석 옵션이다. 파일 순서대로 읽고, 객체의 `event_time`만 직전 값보다 작아지지 않도록 보정한다. 패킷을 버리거나 정렬하지 않으며 원본 파일과 패킷 시각을 바꾸지 않는다. `--write`로 다시 저장해도 원본 패킷 시각이 유지된다.
- 최종 `status=completed`와 캡처 당시 저장 건수를 비교한다. `timestamp_adjustments`는 보정한 입력 패킷 수, `max_timestamp_adjustment_seconds`는 최대 보정량이다. 이 통계에는 필터에서 제외된 패킷도 포함된다.
- 보정은 시간 간격을 줄여 Detector의 burst·Window 판정에 영향을 줄 수 있다. 전체 패킷 읽기 성공과 원래 타이밍의 탐지 결과 재현은 구분한다. 실제 시각 역전 원인 분석에는 원본 PCAP이 필요하다.
- 이 옵션은 `--read` 전용이다. 실시간 캡처의 공용 단조 시계 검증은 유지한다. NaN·무한대 시각은 보정하지 않고 실패한다.

별도 새 파일로 다시 캡처하면서 Ctrl+C로 중단한 뒤 재읽기도 확인한다. 이미 존재하는 파일은 덮어쓰지 않는다. 크기 상한에 도달하면 `failed`로 종료하며 그 이전에 쓴 파일은 읽을 수 있어야 한다. `airodump-ng`의 `.cap`도 프로그램을 종료해 기록을 마친 후 `--read`로 입력할 수 있다.

## 5. Kali 백그라운드 테스트

다음은 로그인 세션과 독립적으로 60초 동안 동작하는 임시 systemd 서비스다. 실제 `wipsd.service`와 구분해 `wips-capture-check`라는 이름을 사용한다. 이 명령은 root 권한으로 실행하는 개발용 검증이며 전용 사용자·권한을 갖춘 제품 배치는 별도다. [systemd-run 공식 명세](https://github.com/systemd/systemd/blob/main/man/systemd-run.xml)

```bash
run_dir="$PWD"
sudo systemd-run --unit=wips-capture-check --collect \
  --property=Type=exec --property="WorkingDirectory=$run_dir" \
  --property=TimeoutStopSec=10s \
  "$run_dir/.venv/bin/python" "$run_dir/cmd/packet_capture.py" \
  --iface mon0 --channel 1 --duration 60
sudo journalctl -u wips-capture-check -f
```

`journalctl`만 Ctrl+C로 종료하거나 터미널을 닫아도 수집 프로세스는 유지된다. `--duration 60`을 생략하면 명시적으로 중지할 때까지 실행한다. PCAP 저장은 기본으로 꺼져 있다. 종료 후 같은 명령을 다시 실행할 수 있으며 아직 실행 중이면 기존 서비스를 먼저 중지한다.

```bash
systemctl status wips-capture-check
sudo systemctl stop wips-capture-check
sudo journalctl -u wips-capture-check --no-pager -n 10
```

마지막 로그에서 `status=stopped`와 소비 건수를 확인한다. 실패 종료와 정상 종료 모두 로그를 남긴다. `--collect`로 종료된 unit은 정리되므로 이후 `systemctl status`에 보이지 않을 수 있으며 결과는 journal에서 확인한다. 이 임시 서비스는 부팅 자동 시작·자동 재시작을 설정하지 않는다. USB 분리 시 `failed`로 종료되는지도 별도 확인한다.

## 6. Capture 큐와 기존 Detector 연결 확인

아래 개발 도구는 한 번 읽기를 마친 PCAP의 Deauth를 실제 `PacketCapture` 큐에서 꺼내 기존 오프라인 `detect()`에 전달한다. 전달되는 객체는 `src.contracts.NormalizedEvent`이며 JSON으로 변환하지 않는다. 출력 JSON은 결과 요약이다. 무선 인터페이스·송신·pyarrow 설치는 필요하지 않다.

```bash
.venv/bin/python -m tools.packet_capture_validator.check_detector
```

옵션을 생략하면 임시 익명 PCAP 7건을 생성하고 종료 시 삭제한다. 현재 저장된 튜닝 파라미터(`tools/detector_parameter_tuner/tuning-result/final-test.json`)를 사용한다. 기대 결과는 `status=completed`, `observed=7`, `detector_input_events=2`, `detection_results=1`, `WARNING=1`이다. 첫 결과의 evidence는 `raw_deauth_count=2`, `deduplicated_deauth_count=1`, `duplicate_retry_count=1`, `maximum_burst_count=1`이다. Deauth 원본과 재전송을 캡처가 보존하고 Detector가 중복을 제거했음을 확인한다. 선택된 파라미터가 바뀌면 상태 기대값도 재검토한다.

완료된 실제 파일은 다음처럼 지정한다. 실제 PCAP 경로로 바꾸며 root 소유 파일에만 필요한 권한으로 실행한다.

```bash
sudo .venv/bin/python -m tools.packet_capture_validator.check_detector \
  --read /tmp/wips-live.pcap --pcap-time-policy clamp
```

- Deauth 객체를 최대 100,000건, 첫·마지막 Deauth 사이 최대 3,600초까지 메모리에 모은 뒤 한 번 판정하는 개발용 제한을 둔다. 제한 초과나 캡처 실패 시 부분 입력의 판정 결과를 출력하지 않는다.
- 출력의 `states`는 BSSID별 Window 판정 건수다. 패킷 개수나 확정 공격 횟수가 아니다. Deauth가 없으면 입력·결과 개수는 0이고 첫 결과는 `null`이다. 실제 주소는 출력하지 않는다.
- `clamp`의 보정 건수·최대 보정량도 출력한다. 보정과 Deauth 전용 입력에 따른 시간 구간 차이를 고려한다.
- 이 도구는 입력 객체의 호환성을 검증한다. 기존 탐지 함수는 튜너 전용 `DetectionResult`를 반환하며, 파일 끝에서 남은 Window도 처리한다. 실시간 Worker, 공용 출력 모델, 공유 시계로 무통신 중 Window 완료, Event Handler의 공격 확정·알림 연결은 별도다.

연결 확인 도구의 자동 테스트:

```bash
.venv/bin/python -m unittest tools.packet_capture_validator.test_detector_bridge -v
```

## 검증 범위

- 자동: 필드 변환, 누락값, BSSID·프레임 필터, 같은 시각 FIFO, retry 보존, 세션 분리, 큐 포화, 유휴 종료, 캡처 실패와 권한 오류, 시계 역행, 모드·채널 오류, PCAP 왕복·크기 상한·덮어쓰기 방지, SIGINT·SIGTERM 종료
- Kali 수동: 실제 무선 수신, airodump-ng 병행 실행, Wireshark 비교, USB 분리, 장시간 메모리 상태, 터미널 종료 후 지속 실행

자동 테스트 성공과 실제 장비 검증 완료는 별도로 기록한다. 실제 테스트 결과를 공유할 때는 주소를 제외한 프로그램의 JSON 통계를 사용한다.

## 로컬 검증 결과

2026-09-30 macOS에서 Python 3.12.14, Scapy 2.7.0, Rich 14.3.4로 새 수집기 22개와 기존 모니터 8개, 총 **30개 테스트가 통과**했다. Deauth 전용 필터, 재전송 보존, CLI 큐 소비 건수와 PCAP 왕복, 시각 역전의 strict·clamp 정책과 원본 보존을 포함한다. 무선 인터페이스를 열거나 패킷을 송신하지 않았다. Linux 입력의 모드·채널 검사는 가짜 명령 출력으로 검증했다. 사용자가 Kali에서 Deauth 전용 수신과 기존 systemd 실행을 확인했다. 실제 PCAP의 시각 역전으로 재분석이 중단돼 clamp 옵션을 추가했으며, 해당 파일의 재분석 완료 여부는 Kali에서 추가 확인해야 한다.

2026-10-01 사용자가 Kali에서 같은 실제 PCAP의 `clamp` 재분석을 완료했다. Deauth 5,120건을 모두 전달·소비했고 2건을 보정했으며 최대 보정량은 약 0.422ms였다. 무선 구간의 전체 패킷 무손실이나 Detector 결과의 동일성을 보장하는 수치는 아니다.

같은 날 Mac에서 추가한 Detector 연결 테스트 4개가 통과했다. 합성 입력의 WARNING·재전송 제거, 별도 3건 burst의 ATTACK, 중간 실패·clamp, 빈 입력·상한 처리를 실제 오프라인 탐지 함수로 확인했다.

2026-10-01 인수인계 전 전체 34개(수집기 22, 연결 4, 기존 모니터 8)를 다시 실행해 통과했다. 사용자는 Kali에서 실제 PCAP 5,120개 공용 객체가 기존 Detector에 입력되고 205개 구간이 ATTACK으로 판정됨을 확인했다. 첫 구간의 score는 1.0, raw·deduplicated·burst는 각각 256이었다. 이는 해당 보정 PCAP의 오프라인 판정이며 실시간 Worker나 공격 확정·알림의 통합 검증은 아니다.

2026-10-01 추가 사용자 보고: 터미널 종료 후 백그라운드 수집 유지 확인 완료. Wireshark 필드 대조, USB 분리 시 오류 처리, 장시간 수집은 다음 주에 진행한다. Detector 담당자는 실시간 큐 소비·Window 판정을, UI·Event Handler 담당자는 결과·실패 기록과 알림을 맡는 구성을 기준으로 협의한다. Capture 담당자는 객체·큐·공용 시계·종료 처리 통합 검증에 참여한다. Bootstrap 조립 담당은 팀에서 정하고, 제품용 systemd의 부팅 시작·재시작·권한 설정도 다음 주 작업으로 둔다.
