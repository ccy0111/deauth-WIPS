# Packet Capture 테스트

서비스용 수집기의 정규화·큐 전달·실패·종료와 PCAP 왕복 처리를 검증한다. 자동 테스트는 합성 패킷과 가짜 입력을 사용하며 무선 패킷을 송신하지 않는다.

처음 사용하는 팀원은 [인수인계 PDF](../../docs/packet-capture-handoff.pdf)와 [명령 복사용 원문](../../docs/packet-capture-handoff.md)을 먼저 따른다. 인수인계 문서는 기능·공개 인터페이스·검증 결과만 요약하며, 이 README는 상세 실행 절차와 개발 이력을 다룬다.

독립 실행기는 `cmd/`에서 이 디렉터리의 `validate.py`로 이동했다. 저장소 루트에서 `python -m tools.packet_capture_validator.validate`로 실행한다.

`__init__.py`가 저장소의 `src/`를 import 경로에 추가한다. 따라서 Capture와 기존 Event Handler가 같은 `contracts` 클래스를 사용하며, 검증 명령에는 별도 PYTHONPATH 설정이 필요하지 않다.

## 1. 처음부터 준비하기

**대상 브랜치의 저장소를 Kali VM에 클론한 상태**에서 시작한다. 이미 전체 소스를 옮겨둔 경우도 같다. 폴더 이름과 위치는 자유이며, 아래 명령은 리포 루트에서 실행한다. 공유 폴더 연결이나 코드 복사는 이 절차에 포함하지 않는다.

| 단계 | 하는 일 | 확인 기준 |
|---|---|---|
| 1) | 리포 폴더에서 터미널 열기 | src·tools·docs·README.md가 보임 |
| 2) | 기본 도구 확인·설치 | Python 3.10 이상, venv 사용 가능 |
| 3)~4) | 가상환경 설치·도움말 확인 | --help 출력 |
| 5) | 자동 테스트 | 수집기 24개, 전체 선택 시 36개 통과 |
| 2절 | 합성 PCAP 저장·재분석 | Deauth 2건 전달·저장·재분석 |

### 1) 리포 폴더에서 터미널 열기

Kali 파일 관리자에서 옮겨둔 리포 폴더를 열고 **여기서 터미널 열기**를 선택한다. `src`나 `tools` 안이 아니라 두 폴더가 함께 보이는 최상위 폴더에서 시작한다.

```bash
pwd
ls README.md src tools docs
ls tools/packet_capture_validator/validate.py
```

파일이 없다고 나오면 현재 위치와 받은 소스 버전을 확인한다. 이후 명령은 같은 터미널에서 이어서 실행한다.

### 2) 기본 도구 확인·설치

Kali에서 실행한다. macOS에서는 Python 3.10 이상을 준비한 뒤 3)으로 진행한다.

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip
python3 --version
```

### 3) 가상환경 생성

```bash
python3 -m venv .venv
.venv/bin/python -m pip install 'scapy>=2.6,<3' 'rich>=13,<15'
```

클론은 소스만 가져오므로 가상환경 생성과 패키지 설치는 별도로 필요하다. Scapy는 수집기에, Rich는 기존 모니터의 회귀 테스트에 사용한다. 가상환경은 각 실행 환경에서 새로 만든다. requirements 파일과 가상환경은 각자 로컬에서 관리한다. 이 합성 검증에는 AWID3 데이터나 pyarrow가 필요하지 않다.

### 4) 실행기의 도움말 확인

```bash
.venv/bin/python -m tools.packet_capture_validator.validate --help
```

`--help` 또는 `-h`는 옵션을 보여주고 종료한다. 실제 수집은 시작하지 않는다.

### 5) 자동 테스트

수집기만 검증하려면 다음 명령을 실행한다. 마지막에 `Ran 24 tests`, `OK`가 표시되어야 한다.

```bash
.venv/bin/python -m unittest tools.packet_capture_validator.test_capture -v
```

오프라인 Detector 연결과 기존 모니터까지 확인하려면 아래 명령을 대신 실행한다.

```bash
.venv/bin/python -m unittest \
  tools.packet_capture_validator.test_capture \
  tools.packet_capture_validator.test_detector_bridge \
  tools.wifi_monitor_validator.test_monitor -v
```

| 테스트 묶음 | 개수 | 범위 |
|---|---|---|
| test_capture | 24 | Capture·공용 객체·큐·실패 전달·저장·종료·실행기 |
| test_detector_bridge | 4 | 기존 오프라인 Detector 연결 |
| test_monitor | 8 | 기존 Rich 모니터 회귀 검증 |
| 전체 | 36 | 마지막에 Ran 36 tests, OK |

실패하면 오류부터 확인한다. 자동 테스트는 무선 장비 없이 수행하며 실장비 수신 성공을 대신하지 않는다.

## 2. 합성 PCAP으로 저장·재분석 확인

같은 터미널·리포 루트에서 실행한다. 매번 새 임시 폴더를 만들므로 기존 캡처를 덮어쓰지 않는다.

```bash
test_dir=$(mktemp -d /tmp/wips-check.XXXXXX)

.venv/bin/python -m tools.packet_capture_validator.make_fixture \
  "$test_dir/fixture.pcap"

.venv/bin/python -m tools.packet_capture_validator.validate \
  --read "$test_dir/fixture.pcap" \
  --frames deauth \
  --write "$test_dir/deauth.pcap"

.venv/bin/python -m tools.packet_capture_validator.validate \
  --read "$test_dir/deauth.pcap" \
  --frames deauth
```

| 실행 | 기대 결과 |
|---|---|
| 합성 패킷 생성 | 총 7개: Deauth 2, Disassoc 1, Beacon 2, Data 1, Control 1 |
| Deauth 선택·저장 | completed, observed=7, ignored=5, emitted=consumed=deauth=2, queued=0 |
| 저장 파일 재분석 | completed, observed=emitted=consumed=deauth=2, ignored=queued=0 |

필터를 비교하려면 첫 합성 파일을 다른 옵션으로 읽는다. `management`는 5건, `disconnect`는 3건, `deauth`는 2건을 전달한다. `--bssid 02:00:00:00:00:01`로 management를 제한하면 4건이다. 재전송도 별도 객체로 전달한다.

`disconnect`는 프로젝트가 정의한 Deauth·Disassoc 묶음 필터이며 IEEE 802.11의 별도 프레임 유형이 아니다. 필터는 공용 객체와 선택적 PCAP 저장 범위를 결정한다. JSON 출력은 기본 약 2초마다 출력되는 누적 통계이며 패킷별 객체의 직렬화가 아니다. 실제 Detector 연결 검증은 6절에서 별도로 수행한다.

## 3. Kali에서 airodump-ng와 수신 확인

실수신에는 시스템 도구도 필요하다. 다음은 Kali용 설치 명령이며 pip 의존성 파일과 구분한다. 저장소를 직접 클론하면 공유 폴더 복사용 `rsync`는 필요 없다.

```bash
sudo apt install -y iw iproute2 usbutils aircrack-ng
```

확인된 환경은 RTL8188FTV / `rtl8xxxu` / `mon0` / monitor mode / 채널 1이다. **실제 대상 AP의 채널을 먼저 확인한다.**

`airodump-ng`는 기본적으로 채널을 순회한다. 병행 테스트에서는 `--channel`에 단일 채널을 지정한다. 프로그램 수집기는 모드·채널을 바꾸지 않으며, 요청한 채널과 다르면 실패로 종료한다. [airodump-ng 공식 사용법](https://www.aircrack-ng.org/doku.php?id=airodump-ng)

터미널 A에서 대상 AP가 1번 채널인 경우:

```bash
sudo airodump-ng --channel 1 mon0
```

특정 AP만 보려면 `--bssid`에 본인 소유 AP의 실제 주소를 지정한다. 터미널 B에서 저장소 루트로 이동한 뒤:

```bash
iw dev mon0 info
sudo .venv/bin/python -m tools.packet_capture_validator.validate \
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
sudo .venv/bin/python -m tools.packet_capture_validator.validate \
  --iface mon0 --channel 1 --duration 30 --write /tmp/wips-live.pcap
sudo .venv/bin/python -m tools.packet_capture_validator.validate --read /tmp/wips-live.pcap
```

원본 PCAP에는 실제 네트워크 식별자가 포함되며 소유자만 읽고 쓸 수 있다. root로 캡처한 파일을 재읽을 때도 접근 권한이 필요하다. Wireshark로 열어 프레임 종류·주소·시퀀스를 비교할 때는 캡처 파일의 읽기 권한을 가진 일반 사용자로 실행한다.

### PCAP timestamps must be nondecreasing 오류

기본 정책 `strict`는 파일 순서에서 기록 시각이 뒤로 가면 중단한다. 사용자의 실제 Deauth PCAP 재분석에서도 이 검사가 발생했다. 로그만으로 시각 역전의 원인이나 크기는 확인할 수 없다. 원본 파일을 보존하면서 끝까지 읽으려면 다음과 같이 명시적으로 `clamp`를 선택한다.

```bash
sudo .venv/bin/python -m tools.packet_capture_validator.validate \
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
  "$run_dir/.venv/bin/python" -m tools.packet_capture_validator.validate \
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

아래 개발 도구는 한 번 읽기를 마친 PCAP의 Deauth를 실제 `PacketCapture` 큐에서 꺼내 기존 오프라인 `detect()`에 전달한다. 전달되는 객체는 `contracts.NormalizedEvent`이며 JSON으로 변환하지 않는다. 출력 JSON은 결과 요약이다. 무선 인터페이스·송신·pyarrow 설치는 필요하지 않다.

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

2026-10-03 통합 브랜치 피드백 반영: 실행기를 `validate.py` 모듈로 이동하고 Capture·검증기의 import를 기존 Event Handler와 같은 `contracts`·`packet_capture`로 통일했다. Event Handler와 공용 계약 파일은 수정하지 않았다. 수집기 24개, 오프라인 연결 4개, 기존 모니터 8개를 별도 범위로 검증한다. 추가 검증은 새 모듈의 도움말 실행과 실제 Capture 실패 객체를 기존 Event Handler에 전달하는 경계 검사다. 후자는 기록·알림 클라이언트를 대체하므로 실제 알림 전송 검증은 아니다.
