# Packet Capture 인수인계 및 테스트 안내

팀원 배포용 · 2026-10-01 · 현재 로컬 작업본 기준

## 1. 목적과 전체 흐름

### 1) 이번 구현의 범위

Linux의 무선 패킷을 읽고, 선택한 관리 프레임을 공용 Python 객체로 변환하여 큐에 전달한다. `--frames deauth`를 선택하면 Deauthentication만 전달한다. 저장된 PCAP을 같은 정규화 코드로 다시 읽을 수 있다.

| 구분 | 현재 상태 |
|---|---|
| 실시간 수신·Deauth 필터·객체·큐 | 구현 및 Kali 수신 확인 |
| PCAP 저장·재분석 | 구현 및 실제 5,120건 왕복 확인 |
| 백그라운드 수집 | 임시 systemd 서비스 실행 확인 |
| 기존 Detector 연결 | 파일을 다 읽은 뒤 판정하는 오프라인 연결 확인 |
| 실시간 Detector·알림·부팅 자동 시작 | 후속 통합 작업 |

### 2) 실행 경로를 구분한다

```text
수집 확인: 무선/PCAP -> PacketCapture -> NormalizedEvent -> 큐 -> 건수 집계
탐지 확인: 완료된 PCAP -> 같은 객체·큐 -> 기존 detect() -> 구간별 판정
최종 목표: 실시간 수집 -> 실시간 Detector Worker -> Event Handler
```

### 3) 필요한 단계부터 따라간다

| 목적 | 읽을 절 | 완료 기준 |
|---|---|---|
| 구성·파일 역할 파악 | 2~3절 | 실행 코드와 검증 코드를 구분 |
| 처음 설치·복사 | 4~5절 | 도움말 표시, 34개 자동 테스트 통과 |
| 장비 없이 확인 | 6절 | 합성 Deauth 2건 전달 |
| 실제 수집·재분석 | 7~8절 | 저장 건수와 재분석 건수 일치 |
| 백그라운드 실행 | 9절 | 터미널 종료 후 실행 유지·정상 중지 |
| Detector 연결 확인 | 10절 | 공용 객체 입력과 판정 결과 확인 |
| 개발 인수인계 | 11~12절 | 객체 계약·옵션·담당 경계 확인 |
| 오류·완료 점검 | 13~14절 | 오류별 조치 및 남은 작업 확인 |
| 팀원 결과 보고 | 15절 | 실행 환경·입력·정책·결과를 함께 기록 |

명령은 각 단계의 성공을 확인한 뒤 다음 블록을 실행한다. 실행 예시는 Kali 터미널 기준이며, 문서와 함께 제공한 Markdown 원문에서 명령을 복사할 수 있다. 명령 끝의 `\` 뒤에는 공백을 붙이지 않는다.

<!-- page -->

## 2. 파일 배치와 배포 적합성 검토

### 1) 판단: 현재 배치는 적절하다

| 위치 | 현재 역할 | 판단 |
|---|---|---|
| `src/packet_capture/` | 수집·정규화·입출력·큐 관리 | 서비스 로직 위치에 적합 |
| `cmd/packet_capture.py` | 옵션 해석·수집기 실행·통계 소비 | 얇은 실행 진입점으로 적합 |
| `tools/packet_capture_validator/` | 합성 입력·자동 테스트·Detector 연결 확인 | 개발·검증 도구 위치에 적합 |
| `docs/` | 설계·환경 안내·본 인수인계 문서 | 문서 위치에 적합 |

이번에 추가한 코드에서 삭제해야 할 중복 파일은 확인하지 못했다. `make_fixture.py`는 공통 합성 입력을 제공하고, `test_capture.py`는 수집기 자체를, `test_detector_bridge.py`는 다른 팀 코드와의 연결을 검증하므로 함께 유지한다.

### 2) 팀원이 사용할 진입점은 두 개다

| 하고 싶은 일 | 사용할 진입점 |
|---|---|
| 수신·필터·PCAP 저장·재분석 확인 | `cmd/packet_capture.py` |
| 기존 Detector의 판정까지 확인 | `python -m tools.packet_capture_validator.check_detector` |

기존 `libs/wifi_monitor.py`는 Rich 표, RSSI, Reason code 등을 보는 별도 모니터다. 새 CLI는 JSON 통계를 출력하고 공용 객체 전달을 검증한다. 기존 파일은 회귀 테스트 대상이므로 삭제하지 않았으며, 이번 수집 경로의 실행 필수 파일은 아니다.

### 3) 의존 파일까지 함께 전달한다

| 목적 | 함께 있어야 하는 기존 파일 |
|---|---|
| 수집 실행 | `src/contracts/` 전체, Scapy |
| 오프라인 Detector 확인 | `tools/detector_parameter_tuner/models.py`, `detector/` 전체, `tuning-result/final-test.json` |
| 기존 모니터 테스트 포함 | `libs/wifi_monitor.py`, `tools/wifi_monitor_validator/`, Rich |

팀원은 준비된 전체 소스 사본을 받는 방식이 간단하다. CLI 파일 한 개만 전달하면 import가 실패한다. 루트 `requirements.txt`의 pyarrow는 AWID3 데이터 처리용이며 이 문서의 테스트에는 필요하지 않다.

### 4) 배포에서 제외할 항목

`.venv/`, `__pycache__/`, 실제 PCAP, AWID3 데이터, `.env`, `.DS_Store`, 로컬 파일 목록은 배포하지 않는다. 특히 `docs/local-file-inventory.md`는 로컬 전용이며 Git ignore에는 등록하지 않는다. 공유 폴더가 리포 전체를 노출하더라도 팀원 전달본에서는 제외해야 한다.

<!-- page -->

## 3. 새 파일 목록과 역할

### 1) 이번 작업에서 추가한 파일 전체

경로는 리포 루트 기준이다. 동일한 `README.md`도 위치별로 역할이 다르다. 아래 14개 중 로컬 목록 1개를 제외한 13개가 공유 가능한 코드·문서다.

| 새 파일 경로 | 하는 일 |
|---|---|
| `src/packet_capture/__init__.py` | 수집기·입력 소스·정규화 함수의 공개 import 제공 |
| `src/packet_capture/capture.py` | 프레임 필터, 공용 객체 생성, 세션·순서·큐·실패·통계 관리 |
| `src/packet_capture/sources.py` | Linux 입력, PCAP 읽기, strict/clamp 시각 정책, 제한된 PCAP 저장 |
| `src/packet_capture/README.md` | 개발자가 사용할 API와 처리·종료 규칙 |
| `cmd/packet_capture.py` | CLI 옵션을 해석하고 수집기와 테스트 소비자를 실행 |
| `tools/packet_capture_validator/make_fixture.py` | 무선 송신 없이 익명 합성 패킷 7개 생성 |
| `tools/packet_capture_validator/test_capture.py` | 수집·필터·큐·실패·PCAP·종료 자동 테스트 22개 |
| `tools/packet_capture_validator/check_detector.py` | 큐에서 꺼낸 공용 객체를 기존 오프라인 Detector에 입력 |
| `tools/packet_capture_validator/test_detector_bridge.py` | 실제 큐와 Detector를 함께 검증하는 테스트 4개 |
| `tools/packet_capture_validator/README.md` | 상세 개발 검증 절차와 검증 이력 |
| `docs/design/system_architecture/packet_capture/kali-vmware-runtime.md` | Mac·VMware·Kali 배치 환경과 운영 설계 근거 |
| `docs/packet-capture-handoff.md` | 본 안내의 수정 가능한 원문·명령 복사용 문서 |
| `docs/packet-capture-handoff.pdf` | 팀원에게 읽기용으로 전달하는 본 PDF |
| `docs/local-file-inventory.md` | 로컬 신규 파일 관리 목록. 배포·커밋·push 제외 |

### 2) 기존 파일에서 수정한 부분

`cmd/README.md`, `src/README.md`, `tools/README.md`, `docs/README.md`, 아키텍처 README와 `packet_capture.md`에는 새 구현·문서 안내를 반영했다. 기존 모니터 검증 README와 `test_monitor.py`는 실제 모니터 위치인 `libs/`를 참조하도록 수정했다.

`src/contracts/`, 상호작용 스키마, Detector 규칙·튜닝 결과는 기존 팀 공용 자산이다. 이번 캡처 작업에서 새로 만든 파일로 세지 않는다. 중복 문서의 역할은 본 문서=실행·인수인계, 수집기 README=API, 검증 README=개발 검증, 런타임 문서=환경·운영 설계로 구분한다.

<!-- page -->

## 4. 소스 전달과 Kali 작업 폴더

### 1) 실행 환경

| 항목 | 기준·확인된 환경 |
|---|---|
| 실행 OS | Linux. 실제 검증: Kali Rolling 2026.3, aarch64 |
| 커널·VM | 7.0.12+kali-arm64 / Fusion Professional 26H1 (25388279) |
| 개발 Mac | MacBook Air M3 |
| 무선 장치 | USB RTL8188FTV, 0bda:f179, rtl8xxxu, 2.4GHz |
| Python | 3.10 이상. 기존 PR의 3.9+보다 현재 코드 기준이 높음 |
| 라이브러리 | Scapy >=2.6,<3; 전체 테스트에 Rich >=13,<15 |

이 장치 정보는 검증 이력이다. 다른 팀원 장치도 monitor 모드와 해당 채널 수신을 별도로 확인해야 한다. VMware의 NAT 인터페이스만으로 802.11 무선 프레임을 수집하지 않는다. USB 무선 장치를 Kali에 연결한다.

### 2) 공유 폴더에서 실제 리포 경로 확인

`/mnt/hgfs`는 VMware Fusion에서 지정한 공유 폴더가 연결되었을 때 사용하는 Kali 측 기본 마운트 경로다. Mac에서 지정한 원본 폴더 경로와는 다르며, 환경에 따라 게스트 도구·추가 마운트 설정이 필요할 수 있다. 다른 가상머신을 사용한다면 아래 명령의 `/mnt/hgfs`를 해당 가상머신에서 실제로 연결된 공유 폴더 경로로 바꾼다.

```bash
find /mnt/hgfs -maxdepth 6 -type f \
  -path '*/cmd/packet_capture.py'
```

출력의 `/cmd/packet_capture.py`를 제외한 경로가 리포 루트다. 여러 개면 배포 담당자가 지정한 최신 사본을 선택한다. 출력이 없으면 공유 폴더 연결부터 확인한다. 예시 경로를 그대로 사용하지 않는다.

아래 블록 실행 후 프롬프트에 확인한 리포 루트 경로를 입력한다. 경로를 입력할 때 따옴표는 붙이지 않는다.

```bash
printf '공유 리포 루트 경로 입력: '
read -r shared_repo
ls "$shared_repo/cmd/packet_capture.py"
```

### 3) 새 Kali 로컬 사본 생성

필요 도구 설치는 5절을 참고한다. Mac 편집을 잠시 멈춘 뒤 아래를 실행한다. 오류가 있으면 다음 단계로 넘어가지 않는다.

```bash
run_dir=$(mktemp -d "$HOME/deauth-wips-test.XXXXXX")
rsync -rt \
  --exclude='.git/' --exclude='.venv/' --exclude='venv/' \
  --exclude='__pycache__/' --exclude='*.pyc' \
  --exclude='.env' --exclude='.DS_Store' --exclude='data/' \
  --exclude='*.pcap' --exclude='*.pcapng' --exclude='*.cap' \
  --exclude='docs/local-file-inventory.md' \
  "$shared_repo/" "$run_dir/"
cd "$run_dir"
pwd
```

`pwd` 경로를 기록한다. 새 터미널에서는 그 경로로 `cd`한다. Git 저장소를 새로 만들 필요는 없다. 받은 소스를 갱신할 때도 실행을 중지한 뒤 같은 복사 규칙을 사용하며, Kali의 `.venv`를 Mac 버전으로 덮어쓰지 않는다.

<!-- page -->

## 5. 설치·도움말·자동 테스트

### 1) Kali 도구 설치

공유 사본 복사 전에 필요한 도구가 없다면 먼저 실행한다.

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip rsync iw usbutils
python3 --version
```

### 2) 리포 루트에서 가상환경 생성

`pwd`로 현재 위치를 확인한다. 바로 아래에 `cmd/`, `src/`, `tools/`가 있어야 한다. 공유 폴더에서 가져온 Python 실행 파일을 사용하지 않는다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install 'scapy>=2.6,<3' 'rich>=13,<15'
```

### 3) 도움말로 옵션 확인

```bash
.venv/bin/python cmd/packet_capture.py --help
.venv/bin/python -m tools.packet_capture_validator.check_detector -h
```

`--help`와 `-h`는 Python argparse가 제공하는 도움말이다. 프로젝트가 등록한 옵션을 보여주고 종료한다. 수집은 시작하지 않는다. `--frames`에 `deauth`, `--pcap-time-policy`에 `clamp`가 보이는지 확인한다.

### 4) 전체 자동 테스트

```bash
.venv/bin/python -m unittest \
  tools.packet_capture_validator.test_capture \
  tools.packet_capture_validator.test_detector_bridge \
  tools.wifi_monitor_validator.test_monitor -v
```

| 테스트 묶음 | 개수 | 확인 범위 |
|---|---:|---|
| test_capture | 22 | 필터·공용 객체·순서·큐·실패·PCAP·종료 |
| test_detector_bridge | 4 | 공용 입력과 기존 Detector 연결 |
| 기존 test_monitor | 8 | 기존 Rich 모니터 파싱·저장 동작 |
| 합계 | 34 | 마지막에 `Ran 34 tests`, `OK` |

테스트 실패 시 다음 실수신 단계로 넘어가지 않는다. 이 테스트는 합성 패킷과 가짜 입력을 사용한다. 통과해도 실제 USB 장치의 수신이나 장시간 동작까지 확인된 것은 아니다.

<!-- page -->

## 6. 장비 없이 필터와 저장 확인

### 1) 합성 PCAP 생성

이 절의 명령은 같은 터미널·리포 루트에서 실행한다. `test_dir`는 방금 생성된 실제 경로를 기억하는 셸 변수다.

```bash
test_dir=$(mktemp -d /tmp/wips-fixture.XXXXXX)
.venv/bin/python -m tools.packet_capture_validator.make_fixture \
  "$test_dir/fixture.pcap"
```

합성 입력: Deauth 2개(재전송 1개 포함), Disassoc 1개, Beacon 2개, Data 1개, Control 1개. 무선으로 송신하지 않는다.

### 2) Deauth만 선택하고 저장

```bash
.venv/bin/python cmd/packet_capture.py \
  --read "$test_dir/fixture.pcap" \
  --frames deauth --write "$test_dir/deauth.pcap"
```

| 최종 출력 항목 | 기대값 |
|---|---:|
| status | completed |
| observed / ignored | 7 / 5 |
| emitted / consumed / deauth | 각각 2 |
| disassoc / beacon / queued | 각각 0 |

### 3) 저장 파일 다시 읽기

```bash
.venv/bin/python cmd/packet_capture.py \
  --read "$test_dir/deauth.pcap" --frames deauth
```

합격: `status=completed`, `observed=emitted=consumed=deauth=2`. 저장된 두 패킷 모두 재분석해야 한다. 재전송 제거는 Detector 역할이므로 캡처 단계에서 1개로 줄이지 않는다.

### 4) 필터 차이

| 프로젝트 옵션 | 원본 7개 전체 입력 기준 | 전달 개수 |
|---|---|---:|
| management (기본) | 모든 관리 프레임: Beacon 포함 | 5 |
| disconnect | Deauth와 Disassoc | 3 |
| deauth | type=0, subtype=12 | 2 |

`disconnect`는 표준 프레임 유형 이름이 아니라 프로젝트가 만든 묶음 필터다. `--bssid`를 추가하면 위 필터와 BSSID 조건을 모두 만족해야 한다. 합성 BSSID `02:00:00:00:00:01`로 management를 제한하면 4개다.

<!-- page -->

## 7. 실제 인터페이스·채널·Deauth 수신

### 1) USB와 인터페이스 확인

```bash
lsusb
iw dev
iw list
```

USB 무선 장치가 Kali에 보이고 `Supported interface modes`에 `monitor`가 있어야 한다. 현재 검증 환경의 인터페이스는 `mon0`였다. 다른 환경에서는 실제 무선 인터페이스 이름을 사용한다.

### 2) 본인 테스트 AP에 맞춰 설정

아래 세 블록을 하나씩 실행하고 실제 값을 입력한다. 인터페이스 이름 예: mon0. 채널 예: 6. BSSID는 SSID(네트워크 이름)가 아닌 AP의 MAC 주소다.

```bash
printf '무선 인터페이스 이름: '
read -r iface
```

```bash
printf '본인 AP의 채널 번호: '
read -r channel
```

```bash
printf '본인 AP의 BSSID: '
read -r bssid
```

캡처·채널 순회 프로그램을 중지한 상태에서 적용한다. 이미 monitor 모드여도 아래는 같은 설정을 다시 적용한다.

```bash
sudo ip link set "$iface" down
sudo iw dev "$iface" set type monitor
sudo ip link set "$iface" up
sudo iw dev "$iface" set channel "$channel"
iw dev "$iface" info
```

확인: `type monitor`, 입력한 채널. 이 설정은 무선카드의 수신 채널을 바꾸며 AP의 채널을 바꾸지 않는다. airodump-ng를 병행하면 별도 터미널에서도 같은 인터페이스·단일 채널로 실행한다. 기본 채널 순회는 사용하지 않는다.

### 3) 60초 수집 및 PCAP 저장

```bash
capture_dir=$(mktemp -d /tmp/wips-deauth.XXXXXX)
sudo .venv/bin/python cmd/packet_capture.py \
  --iface "$iface" --channel "$channel" --bssid "$bssid" \
  --frames deauth --duration 60 \
  --write "$capture_dir/deauth.pcap"
```

합격: 최종 `stopped`, `emitted=consumed=deauth`, `queued=disassoc=beacon=0`. 실제 Deauth가 관찰됐다면 deauth>0이어야 한다. 송신 재현은 본인 소유 장비의 격리망에서 대상·송신량을 제한하며 진행한다. 이 문서는 수신·검증 절차를 다룬다.

<!-- page -->

## 8. 실제 PCAP 재분석과 시각 역전

### 1) 같은 파일인지 먼저 확인

```bash
printf '%s\n' "$capture_dir"
ls -lh "$capture_dir/deauth.pcap"
```

새 터미널이라 변수가 없으면 실제 저장 경로를 찾아 `capture_dir`에 폴더 경로를 다시 지정한다. 예시 문자열을 복사하지 않는다. `/tmp` 파일은 재부팅 등으로 사라질 수 있으므로 보관할 파일은 Kali의 별도 로컬 폴더에 보존한다.

### 2) 기본 strict 정책으로 재분석

```bash
sudo .venv/bin/python cmd/packet_capture.py \
  --read "$capture_dir/deauth.pcap" --frames deauth
```

합격: `completed`, `observed=emitted=consumed=deauth`, 캡처 종료 시 저장한 Deauth 개수와 일치. 실시간의 `observed`는 필터 이전 전체 수신 건수이므로 이 수치와 비교하지 않는다.

### 3) 시각 역전 오류가 발생한 경우만 clamp 선택

```bash
sudo .venv/bin/python cmd/packet_capture.py \
  --read "$capture_dir/deauth.pcap" --frames deauth \
  --pcap-time-policy clamp
```

| 정책·출력 | 의미 |
|---|---|
| strict (기본) | 기록 시각이 이전보다 작으면 실패로 중단 |
| clamp | 객체 시각을 직전 값 이상으로 유지하며 계속 읽기 |
| timestamp_adjustments | 시각을 보정한 입력 패킷 수 |
| max_timestamp_adjustment_seconds | 최대 보정량, 초 단위 |

`clamp`는 프로젝트에서 추가한 재분석 정책이다. 패킷 순서와 원본 파일·패킷 시각은 보존한다. 원본 시각이 따라잡을 때까지 객체 시각이 같을 수 있어 burst와 시간 구간 판정에 영향을 준다. 보정 성공을 실시간 탐지 결과와의 동일성으로 해석하지 않는다.

### 4) 독립 확인과 중도 종료

a) Wireshark는 일반 사용자로 실행하고, 읽기 권한을 준 PCAP 사본을 연다. 표시 필터 `wlan.fc.type == 0 && wlan.fc.subtype == 12`로 프레임 종류, 주소, sequence·retry를 비교한다. 원본은 보존한다.

b) 별도 새 파일로 수집해 Ctrl+C로 종료한 뒤 같은 재분석 명령으로 읽는다. 기존 출력 파일은 덮어쓰지 않는다. `--max-pcap-mib` 기본 64MiB에 도달하면 실패 종료하며 그 전에 저장된 파일은 열 수 있어야 한다. 이 실제 장비 확인은 자동 테스트와 별도로 기록한다.

<!-- page -->

## 9. 백그라운드 수집 확인

### 1) 채널과 실행 변수를 확인한다

7절에서 입력한 `iface`, `channel`, `bssid`를 같은 터미널에서 사용한다. 새 터미널이면 리포 루트로 이동하고 세 값을 다시 입력한다.

```bash
pwd
printf 'iface=%s channel=%s bssid=%s\n' "$iface" "$channel" "$bssid"
iw dev "$iface" info
```

### 2) 임시 systemd 서비스 실행

동명 서비스가 실행 중이면 먼저 4)에서 중지한다. 아래에는 duration과 PCAP 저장 옵션이 없다. 명시적으로 중지할 때까지 수집하며, 디스크에는 패킷을 계속 쌓지 않는다.

```bash
run_dir="$PWD"
sudo systemd-run --unit=wips-capture-check --collect \
  --property=Type=exec \
  --property="WorkingDirectory=$run_dir" \
  --property=TimeoutStopSec=10s \
  "$run_dir/.venv/bin/python" "$run_dir/cmd/packet_capture.py" \
  --iface "$iface" --channel "$channel" \
  --bssid "$bssid" --frames deauth
```

### 3) 로그 확인 후 터미널을 닫아 본다

```bash
sudo journalctl -u wips-capture-check -f
```

로그 보기를 Ctrl+C로 끝내거나 터미널을 닫아도 서비스는 유지된다. 새 터미널에서 아래를 실행한다. 패킷이 없으면 건수는 그대로여도 로그는 계속 나와야 한다.

```bash
systemctl is-active wips-capture-check
sudo journalctl -u wips-capture-check --no-pager -n 5
```

### 4) 서비스 중지 및 결과 확인

```bash
sudo systemctl stop wips-capture-check
sudo journalctl -u wips-capture-check --no-pager -n 10
```

합격: 실행 중 `active`, 중지 후 마지막 통계 `stopped`, `queued=0`, `emitted=consumed`. `--collect` 때문에 종료 후 unit이 조회되지 않을 수 있으며 로그로 확인한다.

이 방식은 개발 검증용 root 임시 서비스다. 부팅 자동 실행·자동 재시작·제품용 사용자와 권한 설정은 포함하지 않는다. `--duration`을 길게 주는 것은 실행 시간을 늘리는 것이고, 백그라운드 실행 자체는 systemd가 담당한다.

<!-- page -->

## 10. 기존 Detector와 연결 테스트

### 1) 합성 입력으로 객체 전달 확인

```bash
.venv/bin/python -m tools.packet_capture_validator.check_detector
```

| 출력 | 기대값·해석 |
|---|---|
| status / mode | completed / offline_detector_check |
| observed / detector_input_events | 7 / 2 |
| event_class | src.contracts.normalized_event.NormalizedEvent |
| detection_results / WARNING | 1 / 1 |
| raw_deauth_count / deduplicated_deauth_count | 2 / 1 |
| duplicate_retry_count / maximum_burst_count | 1 / 1 |

Capture가 원본·재전송 2건을 보존해 큐로 넘기고, Detector가 재전송을 제거해 1건으로 판정한 결과다. 현재 튜닝값에서 점수 1/3은 WARNING이다. ATTACK이 나오지 않아도 실패가 아니다.

### 2) 완료된 실제 PCAP 입력

```bash
sudo .venv/bin/python -m tools.packet_capture_validator.check_detector \
  --read "$capture_dir/deauth.pcap" --pcap-time-policy clamp
```

기본 정책은 strict이며 위 예시는 시각 역전이 확인된 파일용이다. `states`는 BSSID별 시간 구간 판정 건수다. 패킷 개수·독립된 공격 횟수가 아니다. `first_result`의 근거는 첫 구간에만 해당한다. 실제 파일은 내용에 따라 결과가 달라진다.

### 3) 확인된 실험 결과

| 입력 | 확인 결과 |
|---|---|
| 익명 합성 입력 | 공용 객체 2개, WARNING 1건, 재전송 중복 1개 제거 |
| 사용자 실제 PCAP | 공용 객체 5,120개, 판정 205건 모두 ATTACK |
| 실제 PCAP 첫 판정 | score=1.0, raw=deduplicated=burst=256, retry 중복=0 |
| 실제 PCAP 시각 보정 | 2건, 최대 약 0.422ms |

이 수치는 사용자가 수행한 테스트 파일의 결과이며 다른 환경의 합격 개수로 고정하지 않는다. 정확도·오탐률 또는 무선 수신 무손실을 입증하지 않는다.

### 4) 도구의 제한과 의존성

파라미터는 기존 `tuning-result/final-test.json`에서 읽는다. 현재 값은 Window 0.5초, stride 0.25초, count 3, gap 0.1초, warning 0.3, attack 0.6, candidate count 1이다. 최대 100,000개 객체·첫/마지막 Deauth 간 3,600초까지 메모리에 모은 뒤 판정한다. 중간 수집 실패나 상한 초과 시 부분 결과를 성공으로 출력하지 않는다.

반환값은 튜닝용 DetectionResult다. 실시간 공용 출력 모델과는 별도이며, EOF에서 마지막 구간을 처리하는 방식도 실시간 Worker와 다르다. 이 테스트는 입력 호환성을 확인한다.

<!-- page -->

## 11. Detector 팀에 넘길 데이터 계약

### 1) 근거와 전달 방식

상호작용 문서: `docs/design/system_architecture/packet_capture/interaction-schema.json`. 필드 정의: 같은 아키텍처 디렉터리의 `schemas/normalized-event.schema.json`. 구현: `src/contracts/normalized_event.py`.

같은 프로세스의 제한된 메모리 큐에 변경 불가능한 Python 객체를 전달한다. JSON 직렬화는 없다. 화면의 JSON은 테스트 통계다.

| 필드 | 자료형 | Capture가 채우는 내용 |
|---|---|---|
| source_id | str | 캡처 세션별 새 식별자 |
| source_record_id | str | 세션의 관찰 순번. 필터 제외로 번호가 건너뛸 수 있음 |
| event_time | float | 실시간은 주입한 공용 단조 시계의 초 단위 값 |
| frame_type | int 또는 None | 관리 프레임 0 |
| frame_subtype | int 또는 None | Deauth 12, Disassoc 10, Beacon 8 등 |
| sa | str 또는 None | 관리 프레임의 addr2, 출발지 |
| da | str 또는 None | 관리 프레임의 addr1, 목적지 |
| bssid | str 또는 None | 관리 프레임의 addr3 |
| sequence_number | int 또는 None | Sequence Control 상위 12비트, 0~4095 |
| retry | bool 또는 None | Retry 플래그 |

10개 필드는 모두 존재한다. 스키마가 허용하는 누락값은 None이다. RSSI와 Reason code는 현재 공용 입력 계약에 없다. 관리 프레임만 처리하므로 Data 프레임의 다른 주소 배치를 그대로 적용하지 않는다.

### 2) Capture 공개 API 사용 예

아래는 통합 담당자용 조립 예다. 실제 서비스에서는 소비 Worker를 함께 구성하고 같은 clock을 전달해야 한다.

```python
import time
from queue import Queue, SimpleQueue
from src.packet_capture import PacketCapture, LinuxMonitorSource

events = Queue(maxsize=1024)
failures = SimpleQueue()
origin = time.monotonic()
clock = lambda: time.monotonic() - origin
capture = PacketCapture(
    LinuxMonitorSource("mon0", channel=6),
    events, failures, clock, frame_scope="deauth",
)
# Detector는 events에서, Event Handler는 failures에서 소비한다.
# 소비자를 준비한 뒤 capture.start()로 시작한다.
# 종료 시 capture.stop(); capture.join()을 호출한다.
```

같은 시각의 객체도 FIFO로 보존한다. retry 제거와 공격 판정은 Detector 책임이다. 큐가 지정 시간 내 비워지지 않으면 Capture는 별도 실패 큐에 ComponentFailure를 전달하고 중단한다. 별도 Python 프로세스끼리는 이 메모리 큐가 공유되지 않는다.

<!-- page -->

## 12. 프로젝트 옵션·기본값·출력 의미

### 1) Packet Capture CLI 옵션

다음 선택값과 기본값은 프로젝트 구현에서 정한 것이다. IEEE 802.11 표준은 프레임 type·subtype과 헤더 필드를 정의한다.

| 옵션 | 기본값·조건 | 동작 |
|---|---|---|
| --iface / --read | 둘 중 하나 필수 | Linux 입력 / 완료된 파일 입력 |
| --channel | 실시간 필수 | 현재 채널 확인만 수행. 채널을 설정하지 않음 |
| --bssid | 생략 시 모든 BSSID | 관리 프레임 addr3와 비교 |
| --frames | management | management / disconnect / deauth 필터 |
| --duration | 생략 시 계속 실행 | 실시간 실행 시간(초). 백그라운드 전환 옵션 아님 |
| --summary-interval | 2초 | 누적 통계 출력 주기. 객체 생성 주기와 무관 |
| --queue-size | 1024 | 객체 큐 최대 길이 |
| --put-timeout | 0.25초 | 큐에 넣기 대기 한도. 초과하면 실패 |
| --write | 생략 시 저장 안 함 | 선택된 원본 패킷을 새 PCAP에 저장 |
| --max-pcap-mib | 64MiB | 파일 상한. 순환 저장·자동 파일 분할 아님 |
| --pcap-time-policy | strict, --read 전용 | strict 실패 / clamp 객체 시각 보정 |
| --help / -h | 도움말 후 종료 | argparse의 도움말 기능 |

객체는 일치하는 패킷을 처리할 때마다 생성한다. 소켓은 수집 중 유지하며 입력 대기는 0.2초 단위다. 모드·채널은 시작 시와 약 1초마다 검사하고, iw 명령의 대기 한도는 2초다. 이 값들도 현재 구현의 운영 선택이다.

### 2) 통계와 종료 상태

| 출력 | 의미 |
|---|---|
| observed | 입력 소스에서 정상적으로 읽은 패킷 수. 필터 이전 |
| ignored | 프레임·BSSID 조건으로 제외한 수 |
| emitted / consumed / queued | 큐에 넣은 수 / 테스트 소비자가 꺼낸 수 / 남은 수 |
| deauth / disassoc / beacon | 전달된 해당 subtype의 누적 개수 |
| last_event_time | 마지막으로 전달한 객체의 시간 |
| elapsed_seconds | 이번 프로그램 실행 경과 시간. PCAP의 시간 길이와 다름 |
| starting / running | 입력 준비 중 / 수집 실행 중 |
| stopped / completed | duration·종료 요청 처리 / 파일 끝까지 처리 |
| failed + diagnostic | 실행을 지속할 수 없는 오류와 원인 |

실행 중 수치는 스레드가 갱신하므로 순간적으로 차이가 날 수 있다. 성공적으로 종료한 마지막 통계에서 건수와 빈 큐를 확인한다. `queued=0`만으로 무선 구간이나 커널 버퍼의 패킷 손실이 없었다고 판단하지 않는다.

<!-- page -->

## 13. 자주 발생한 오류와 조치

### 1) 실행 경로·파일 오류

| 증상 | 원인·먼저 할 일 |
|---|---|
| .venv/bin/python: 명령이 없습니다 | 리포 루트인지 확인. 홈이나 cmd/ 안에서 실행하지 않는다. Kali venv가 있는지 확인 |
| No module named src 또는 tools | 리포 루트에서 실행하고 전체 소스가 복사됐는지 확인 |
| deauth / clamp 옵션을 인식하지 못함 | 이전 코드 사본. 공유 폴더와 Kali의 관련 파일을 갱신 |
| input PCAP does not exist | capture_dir 변수·실제 경로 확인. ABC123 등 예시 문자열 사용 금지 |
| output already exists | 기존 파일 보호 동작. 새 디렉터리나 파일명을 사용 |
| PCAP 읽기 PermissionError | root로 저장된 0600 파일. CLI 재분석은 sudo 사용 |

```bash
pwd
ls .venv/bin/python cmd/packet_capture.py
printf '%s\n' "$capture_dir"
find /tmp -maxdepth 2 -type f -name 'deauth.pcap' -print
```

찾기 중 다른 systemd 폴더의 권한 거부는 찾은 PCAP의 존재 여부와 별개다. 실제 저장 폴더를 확인한 뒤 해당 경로만 사용한다.

### 2) 수집·재분석 오류

| 증상 | 조치 |
|---|---|
| Interface must already be in monitor mode | iw dev로 모드 확인 후 7절 설정 |
| Channel mismatch | AP·인터페이스·airodump 채널을 같은 값으로 고정 |
| Cannot query / No such device | USB가 Kali에 연결됐는지, 인터페이스 이름이 바뀌었는지 확인 |
| PCAP timestamps must be nondecreasing | 원본 보존. 8절의 clamp로 재분석하고 보정량 확인 |
| Detector input queue is full | 소비자 정지·처리 지연 확인. 큐 크기만 늘려 숨기지 않는다 |
| PCAP size limit reached | 상한까지 저장 후 중단. 새 파일로 재시작하거나 상한 재설정 |
| deauth=0 | 해당 프레임 부재 또는 채널·BSSID·수신 문제. management로 수신 여부부터 점검 |

### 3) 서비스·탐지 결과 해석

| 증상 | 조치·해석 |
|---|---|
| wips-capture-check가 이미 존재 | 실행 중인지 확인 후 중지하고 재실행 |
| 종료된 unit을 조회할 수 없음 | --collect로 정리될 수 있음. journal 로그 확인 |
| Detector의 WARNING 1건 | 기본 합성 입력에서는 정상 기대 결과 |
| Detector의 ATTACK 205건 | 해당 파일의 205개 시간 구간 판정. 독립 공격 205회가 아님 |
| 같은 PCAP인데 시간 결과가 다름 | 필터·파라미터·clamp·입력 시작점과 EOF 처리 차이 확인 |

<!-- page -->

## 14. 완료 기록과 다음 인수인계

### 1) 확인된 결과와 남은 확인을 구분한다

| 항목 | 현재 근거 | 팀원 완료 기록 |
|---|---|---|
| 자동 테스트 34개 | 2026-10-01 Mac에서 전체 실행 통과 | 환경·날짜·결과 기록 |
| Kali 수집 테스트 22개 | 사용자 실행 OK | 같은 명령으로 재현 |
| 실제 Deauth 수집·저장 | 사용자 5,120건, stopped, 큐 0 | 본인 환경의 최종 통계 기록 |
| 실제 PCAP 재분석 | completed, 5,120건, 보정 2건 | 입력 파일·건수·보정량 기록 |
| 오프라인 Detector 연결 | 합성 WARNING 1건, 실제 ATTACK 205구간 | 입력 건수·판정·정책 기록 |
| 임시 백그라운드 서비스 | 60초 정상 종료 및 터미널 종료 후 실행 유지 확인(사용자 보고) | 실행 옵션·관찰 시간을 후속 기록 |
| Wireshark 대조·USB 분리·장시간 수집 | 미실시, 다음 주 예정 | 항목별 시험 후 결과 기록 |

### 2) 다음 주 작업과 담당 경계

| 담당 | 해야 할 일 | 완료 기준 |
|---|---|---|
| Capture + Detector | 입력 범위·큐·공용 시계 연결 검증 | 첫 이벤트 기준과 무통신 중 Window 완료 동작 합의 |
| Detector | 실시간 큐 소비 Worker 구현 | 다음 패킷이 없어도 공유 시계로 완료 구간 판정 |
| Detector | 공용 DetectionResult 사용 | 튜닝용 모델과 제품 공용 모델의 차이 정리 |
| UI·Event Handler | 결과·실패 수신과 기록·알림 구현 | DetectionResult·ComponentFailure 계약에 맞게 연결 |
| 통합 담당(팀 합의) | Bootstrap에서 큐·시계·수명주기 조립 | Capture·Detector 담당과 시작·실패·종료 통합 검증 |
| Capture + 배치 담당 | 제품용 systemd 설정 다듬기 | 부팅 시작·재시작 정책·사용자·권한·종료 절차 검증 |

현재 오프라인 detect()는 입력을 모두 모으고 EOF에서 남은 구간도 판정한다. 실시간 무한 입력을 그대로 넘기거나 매 패킷마다 함수를 새로 호출하는 방식은 최종 Worker를 대신하지 못한다. 원본 재전송은 Capture가 보존하고 Detector가 판단한다.

### 3) 배포 담당자 체크리스트

a) 미커밋·미추적 파일이 있으므로 원격 main 대신 이번에 검증한 로컬 사본 또는 이후 검증한 커밋을 배포 대상으로 지정한다.

b) PDF·원문·실행 의존 파일·검증 도구를 함께 제공한다. 실제 PCAP·비공개 데이터·로컬 파일 목록은 제외한다. 네트워크 식별자는 익명화하고, commit·push 직전 로컬 목록 제외 여부를 확인한다.

c) 새 팀원은 4~6절, 장비가 준비되면 7~10절을 수행한다. 실패 시 주소를 제외한 최종 통계와 오류를 공유한다.

<!-- page -->

## 15. 참조 문서와 팀원 결과 기록

### 1) 코드·설계 근거

- 객체·상호작용: `docs/design/system_architecture/summary.md`, `packet_capture/interaction-schema.json`, `schemas/normalized-event.schema.json`, `detector/detector.md`.
- 세부 검증: `tools/packet_capture_validator/README.md`. 튜닝 근거: `docs/report/week-04.md`.
- 무선 설정: https://wireless.docs.kernel.org/en/latest/en/users/documentation/iw.html
- airodump 옵션: https://www.aircrack-ng.org/doku.php?id=airodump-ng
- systemd 임시 서비스: https://www.freedesktop.org/software/systemd/man/latest/systemd-run.html
- VMware 공유 폴더 연결: https://www.kali.org/docs/virtualization/install-vmware-guest-tools/

### 2) 결과를 공유할 때 포함할 항목

아래 표를 기준으로 실행 환경과 결과를 함께 전달한다. PCAP 전체나 실제 MAC 주소·SSID를 기본 첨부하지 않는다. 특정 실패를 재현하기 위해 필요하면 공유 범위를 먼저 정한다.

| 항목 | 기록할 내용 |
|---|---|
| 코드 버전 | 받은 사본 날짜 또는 검증한 커밋 |
| 실행 환경 | Kali·커널·CPU 아키텍처·Python·Scapy 버전 |
| 무선 입력 | 장치 모델·드라이버·인터페이스 모드·채널 |
| 자동 테스트 | 수행한 묶음과 통과 개수, 실패 시 오류 |
| 실시간 수집 | duration, frames, BSSID 제한 사용 여부, 최종 통계 |
| PCAP 재분석 | strict/clamp, 처리 건수, 보정 건수·최대 보정량 |
| Detector 연결 | 입력 객체 수, 구간별 NORMAL/WARNING/ATTACK 개수 |
| 백그라운드 실행 | 터미널 종료 후 active 여부, 중지 후 마지막 상태 |
| 미수행 항목 | Wireshark 대조·USB 분리·장시간 테스트 등 |

### 3) 다음 사람이 확인할 핵심

a) 명령이 실행됐다는 사실과 합격 기준 충족을 구분한다. `completed`여도 입력이 0건이면 실제 Deauth 수신 검증으로 세지 않는다.

b) `ATTACK` 개수만 공유하지 않는다. 어떤 파일·필터·시간 정책·파라미터로 만들어진 구간 판정인지 함께 기록한다.

c) Capture의 출력 객체는 공용 계약을 사용한다. 실제 제품의 실시간 Detector Worker와 Event Handler 연결 완료 여부는 이 오프라인 테스트 결과와 별도로 관리한다.
