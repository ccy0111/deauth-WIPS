# Packet Capture 개발 환경과 백그라운드 실행

## 1. 목표와 현재 상태

macOS에서 코드를 작성하고 VMware 공유 폴더로 Kali Linux에 전달한다. Kali에서는 터미널을 닫아도 패킷 수집이 계속되도록 systemd가 `wipsd.service`를 관리한다.

현재 [공용 데이터 모델](../../../../src/contracts/README.md), [기존 패킷 모니터](../../../../libs/wifi_monitor.py), [서비스용 Packet Capture](../../../../src/packet_capture/README.md)와 테스트 소비자가 있는 실행 진입점 `tools/packet_capture_validator/validate.py`를 구현했다. [테스트 안내](../../../../tools/packet_capture_validator/README.md)를 따라 합성 PCAP부터 Kali 수신·백그라운드 실행까지 확인할 수 있다.

전체 계층을 연결하는 Bootstrap과 `cmd/wipsd` 진입점은 구현되어 있다. 제품용 `wipsd.service` 설치 구성과 아래 운영 정책은 실제 Kali 장비에서 별도로 검증해야 한다. Notification Bridge는 `wipsd`와 독립된 사용자 세션 프로그램이며 [별도 기능 명세](../notification_bridge/notification_bridge.md)를 따른다.

기능과 데이터 전달 계약은 [Packet Capture 명세](packet_capture.md), [상호작용 스키마](interaction-schema.json), [전체 아키텍처](../summary.md)를 따른다.

## 2. 개발과 실행 구조

```text
macOS 저장소 편집
    │ VMware 공유 폴더
    ▼
Kali 내부 디스크에 코드 복사 + Kali용 Python 가상환경 생성
    │
    ▼
systemd → wipsd.service → wipsd 프로세스
                          ├─ Packet Capture → 큐 → Detector → Event Handler
                          └─ Bootstrap: 공용 시계, 큐, 시작·종료 관리
                                  ▲
                                  │ 패킷 수집
                          USB 무선 랜카드
                          (Kali VM에 연결, monitor mode)
```

- macOS 저장소를 개발 원본으로 사용한다.
- 공유 폴더는 코드 전달에 사용한다. 실행 파일과 가상환경은 Kali 내부에 두어 공유 폴더 마운트와 호스트의 편집이 실행 중인 서비스에 영향을 주지 않게 한다.
- 갱신할 코드는 새 실행 디렉터리에 복사하고 검증한 뒤 서비스를 정지·교체·시작한다. 이때 생기는 수집 공백을 기록한다.
- Packet Capture는 `wipsd` 안의 전용 스레드로 실행한다. 같은 프로세스의 Detector에 메모리 큐로 이벤트를 전달한다.
- 개발 중에는 테스트 소비자가 큐를 읽어 Packet Capture만 검증할 수 있다. 실제 계층 연결은 Bootstrap이 담당한다.

## 3. Kali와 무선 장비 준비

### 확인된 개발 환경

사용자가 제공한 장비 정보와 Kali 명령 출력 기준이다. 초기 장비 조회 결과를 아래에 남긴다. 이후 실제 Deauth 5,120건의 수집·재분석과 터미널 종료 후 백그라운드 실행 유지를 사용자가 확인했다.

| 항목 | 확인된 값 |
|---|---|
| 개발 장비 | MacBook Air M3 (Apple Silicon) |
| 가상화 프로그램 | VMware Fusion Professional 26H1, 빌드 `25388279` |
| 게스트 OS | Kali GNU/Linux Rolling `2026.3` |
| Kali 커널 | `7.0.12+kali-arm64` |
| 게스트 아키텍처 | `aarch64` |
| USB 무선 장치 | Realtek RTL8188FTV, 802.11b/g/n 1T1R, 2.4 GHz (장치 설명 기준) |
| USB 장치 ID | `0bda:f179` |
| 연결된 드라이버 | `rtl8xxxu` (`lsusb -t` 출력) |
| 무선 인터페이스 | `mon0`, PHY `phy#0` (`iw dev` 출력) |
| 현재 인터페이스 모드 | `monitor` |
| 현재 채널 | 1번, 2412 MHz, 대역폭 20 MHz (no HT) |
| 드라이버의 지원 모드 목록 | `managed`, `AP`, `AP/VLAN`, `monitor` |

`lsusb`의 Bus·Device 번호는 재연결 시 바뀔 수 있으므로 고정 설정값으로 사용하지 않는다. USB ID와 실제 무선 인터페이스·드라이버를 함께 확인한다.

### 실행 전제 조건

| 확인 항목 | 기준 |
|---|---|
| 공유 폴더 | 저장소를 공유하고 Kali에서 해당 경로가 보이는지 확인 |
| Python | 공용 모델의 `slots=True` 등을 지원하는 Python 3.10 이상. 설치 버전 확인 필요 |
| 무선 장치 | 실제 수신 확인 완료. 재실행 시 대상 채널·모드·장치 상태 재확인 |
| 지속 실행 | Mac과 Kali VM이 실행 중이며 절전·일시정지되지 않은 상태 |

M3에서 사용하는 Arm 게스트 구성은 `uname -m`의 `aarch64` 출력으로 확인했다. 공유 폴더는 아래 절차로 현재 Fusion·Kali 조합에서 실제 마운트되는지 확인한다. 플랫폼 관련 참고 자료는 [Arm 호환성](https://knowledge.broadcom.com/external/article/315602/compatibility-considerations-for-arm-gue.html)과 [Fusion 기능표](https://knowledge.broadcom.com/external/article/315609)다.

### USB 무선 랜카드

VMware의 NAT·브리지 가상 NIC는 인터넷 연결에 사용하고, 무선 프레임 수집에는 별도의 USB 무선 랜카드를 Kali에 직접 연결한다. Kali도 VM에서 무선 장치에 접근할 때 외장 USB 장치 사용을 안내한다. [Kali FAQ](https://www.kali.org/faq/)

1. VMware의 USB 장치 설정에서 무선 랜카드를 Kali VM에 연결한다.
2. Kali에서 `lsusb`, `iw dev`, `iw list`로 장치 인식, 인터페이스 이름, monitor mode 지원을 확인한다.
3. 해당 칩셋의 드라이버가 Kali의 커널과 CPU 아키텍처에서 동작하는지 확인한다.
4. 캡처 전용 인터페이스를 monitor mode로 준비하고 대상 AP의 채널에 고정한다. NetworkManager 등이 이 인터페이스의 모드와 채널을 바꾸지 않도록 설정한다.

제공된 `lsusb -t`에서 무선 USB 장치의 `Driver=rtl8xxxu`를 확인했다. `iw dev`에는 `phy#0`의 `mon0`가 `type monitor`로 표시되고, 지원 모드 목록에도 `monitor`가 포함되어 있다. 다음 명령으로 이 상태를 다시 조회할 수 있다.

```bash
lsusb -t
iw dev
iw list
```

`lsusb -t`에서는 해당 USB 장치의 `Driver=`를, `iw dev`에서는 인터페이스와 연결된 PHY를 확인한다. `iw list`에서는 그 PHY의 `Supported interface modes`에 `monitor`가 있는지 확인한다. 지원 목록에 표시되더라도 실제 수집 검증은 별도로 진행한다.

현재 1번 채널은 조회 시점의 설정이다. 보호 대상 AP도 같은 채널을 사용하는지 확인한 뒤 캡처 설정으로 채택한다. 재부팅이나 USB 재연결 후에도 `mon0`와 같은 모드·채널이 유지되는지는 아직 확인하지 않았다. 원본 출력의 MAC 주소는 문서에 기록하지 않는다.

초기 버전은 한 채널을 계속 관찰한다. 채널을 순회하면 다른 채널을 보는 동안 관찰 공백이 생긴다. 모드와 채널 준비는 캡처 시작 전에 끝내고 Packet Capture는 시작 시 상태를 확인한다. 부팅 자동 시작을 적용하려면 이 준비도 매 부팅마다 자동으로 수행되어야 한다. 구체적인 설정 명령은 실제 장비 확인 후 확정한다. [iw 공식 문서](https://wireless.docs.kernel.org/en/latest/en/users/documentation/iw.html)

터미널이나 Desktop App을 닫아도 서비스는 유지된다. Mac 절전, VM 종료·일시정지, USB 연결 해제 중에는 수집할 수 없다. VM 재개 후에는 장치 상태를 확인하고 서비스를 새 캡처 세션으로 다시 시작한다.

## 4. 공유 폴더에서 Kali로 코드 전달

### 공유 폴더 확인

VMware에서 macOS 저장소를 `deauth-WIPS`라는 이름으로 공유한 예시다. 실제 공유 이름과 마운트 위치가 다르면 경로를 바꾼다.

Kali의 `open-vm-tools` 설치 상태를 확인한다. 공유 폴더가 보이지 않으면 Kali 공식 절차에 따라 `kali-tweaks`의 **Virtualization → Install additional packages and scripts for VMware**를 적용한 뒤 마운트한다. [Kali VMware Guest Tools 안내](https://www.kali.org/docs/virtualization/install-vmware-guest-tools/)

```bash
# Kali 터미널에서 실행. mount-shared-folders는 위 도구 설치 후 제공된다.
sudo mount-shared-folders
ls /mnt/hgfs
test -f /mnt/hgfs/deauth-WIPS/README.md
```

마지막 확인이 성공하고 저장소 내용이 보이면 복사를 진행한다.

### 실행 사본과 가상환경 생성

아래는 Kali에서 실행할 준비 명령이다. 복사하는 동안 macOS에서 편집을 잠시 멈춘다. 새 디렉터리를 사용하므로 이전 버전에서 삭제된 파일이 남지 않는다. 각 단계가 성공한 뒤 다음 단계로 진행한다.

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip rsync iw usbutils
python3 --version

run_dir="$HOME/deauth-wips-runs/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$run_dir"
rsync -rt \
  --exclude='.git/' --exclude='.venv/' --exclude='venv/' \
  --exclude='__pycache__/' --exclude='*.pyc' --exclude='.DS_Store' \
  --exclude='.env' --exclude='data/raw/' --exclude='data/processed/' \
  --exclude='docs/local-file-inventory.md' \
  --exclude='*.pcap' --exclude='*.pcapng' --exclude='*.cap' \
  /mnt/hgfs/deauth-WIPS/ "$run_dir/"
cd "$run_dir"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
PYTHONPATH=src .venv/bin/python -c 'from contracts import NormalizedEvent; print("contracts import OK")'
```

macOS 가상환경과 바이너리를 복사해 재사용하지 않고 Kali에서 의존성을 설치한다. 위 복사에서는 데이터셋과 PCAP을 제외하며, 오프라인 검증용 합성 PCAP은 별도로 준비한다.

서비스 구현 후에는 검증된 코드와 Kali용 가상환경을 서비스용 로컬 경로에 배치한다. 실행 사용자에게 읽기·실행 권한을 주고 `ExecStart`에 해당 Python의 절대 경로를 지정한다. 가상환경은 절대 경로를 포함하므로 배치 경로가 바뀌면 그 위치에서 다시 생성한다.

## 5. Packet Capture의 입출력과 설정

### Detector로 전달할 데이터

형식과 제약은 [NormalizedEvent](../../../../src/contracts/normalized_event.py)를 따른다.

| 필드 | 생성 방법 |
|---|---|
| `source_id` | 캡처를 시작하거나 재시작할 때 새로운 세션 ID 생성 |
| `source_record_id` | 세션 안에서 고유한 순번을 문자열로 부여. 전달 순서는 FIFO 유지 |
| `event_time` | Bootstrap의 공용 함수로 캡처 시작 이후 경과 시간을 측정 |
| `frame_type`, `frame_subtype` | 802.11 헤더에서 추출 |
| `sa`, `da`, `bssid` | 프레임 종류에 맞게 주소 추출. 알 수 없는 값은 `None` |
| `sequence_number` | Sequence Control에서 0~4095의 시퀀스 번호 추출 |
| `retry` | Retry 플래그. 알 수 없으면 `None` |

`contracts.NormalizedEvent` 객체를 생성해 크기가 제한된 큐에 넣는다. 이 구간은 직렬화 없이 파이썬 객체를 전달한다. 기존 모니터의 `Frame.timestamp`는 패킷 시각이므로 그대로 `event_time`에 사용하지 않고 공용 단조 시계로 대체한다.

### 캡처 설정

| 항목 | 설계 방향 |
|---|---|
| 인터페이스 | Kali가 인식한 캡처 전용 인터페이스 지정 |
| 채널 | 대상 AP에 맞춘 고정 채널. 시작 전에 준비 |
| 대상 BSSID | 필터 사용 여부와 대상을 설정으로 지정 |
| 대상 프레임 | Detector 담당과 합의해 확정. Deauth만 남기면 정상 Window와 평가 조건도 달라지므로 기존 모니터 필터를 그대로 채택하지 않음 |
| 큐 용량·넣기 대기 시간 | 단독 테스트 기본값 1024건·0.25초. `--queue-size`, `--put-timeout`으로 조정하고 실제 부하에서 검증 |

현재 단독 테스트에서는 `--iface`, `--channel`, `--bssid`, `--frames` 등의 CLI 옵션으로 지정한다. `--channel`은 현재 채널을 검증하며 채널을 변경하지 않는다. 제품용 `wipsd`는 `/etc/deauth-wips/wipsd.toml`에서 인터페이스, 채널과 단일 알림 대상 사용자 UID를 읽는다. Window 크기와 공격 임계값은 Detector·Event Handler가 관리한다.

### 지속 실행과 종료

- 패킷이 없는 동안에도 대기한다. 무통신만으로 실패를 판단하지 않는다.
- 현재 구현은 Scapy 수신 소켓에서 한 건씩 읽어 처리하므로 전체 패킷을 메모리에 쌓지 않는다. 선택적 PCAP 저장은 기본 64 MiB 상한에 도달하면 실패로 종료한다.
- 큐 넣기는 유한 시간만 기다린다. 만료 시 별도 실패 큐로 `ComponentFailure`를 보내고 수집을 중단한다. 실제 Event Handler·Bootstrap이 이를 받아 처리하도록 연결해야 한다.
- USB 연결 해제, 캡처 스레드 중단, 복구할 수 없는 소켓 오류를 실패로 전달한다. 권한 부족이나 잘못된 설정은 시작 실패로 명확히 드러낸다.
- `SIGTERM` 종료 요청을 받으면 새 수집을 멈추고 자원을 해제한 뒤 스레드를 종료한다. 정상 종료를 장애로 기록하지 않는다.
- 데몬 재시작 시 새로운 세션 ID와 시간 기준을 사용한다. 이전 큐와 미완료 Window를 다음 세션으로 넘기지 않는다.
- 수신 수·정규화 수·제외 수·마지막 수신 시각·큐 사용량을 집계한다. 로그에는 실제 네트워크 식별자를 남기지 않는다.

## 6. systemd 백그라운드 실행

제품용 [`wipsd.service`](../../../../config/wipsd.service) 템플릿은 다음 정책으로 `cmd/wipsd`를 실행한다. 패키지는 이 파일을 `/usr/lib/systemd/system/wipsd.service`에 설치한다.

| 항목 | 정책 |
|---|---|
| 서비스 이름 | 공용 상수와 같은 `wipsd.service` |
| 실행 형태 | `Type=exec`. systemd가 전면에서 실행되는 하나의 프로세스를 관리 |
| 시작 준비 | USB 인식, monitor mode, 고정 채널과 캡처 권한을 확인 |
| 실패 종료 | Event Handler의 실패 처리 후 0이 아닌 코드로 종료. `Restart=on-failure`로 재시도 |
| 재시도 제한 | `RestartSec=5s`, `StartLimitIntervalSec=60s`, `StartLimitBurst=3`. 한도 도달 후 원인을 해결하고 수동 재개 |
| 정상 종료 | 종료 코드 0. `systemctl stop`으로 정지한 경우에도 자동 재시작하지 않음 |
| 로그 | 표준 출력·오류는 journal로 전달. 공격·실패 JSON은 기존 Event Handler 명세대로 기록 |
| 실행 권한 | 최초 릴리스는 root UID로 실행하되 capability bounding set과 ambient capability를 raw capture용 `CAP_NET_RAW`와 사용자 Bridge socket 접근용 `CAP_DAC_OVERRIDE`로 제한. 인터페이스 모드와 채널 변경은 서비스 밖의 시작 준비 단계에서 수행 |
| 자동 시작 | 수동 실행을 검증한 뒤 장치 준비 절차와 함께 Kali 부팅 시 활성화 |

종료와 재시작은 [systemd.service 공식 명세](https://github.com/systemd/systemd/blob/main/man/systemd.service.xml), 시작 횟수 제한은 [systemd.unit 공식 명세](https://github.com/systemd/systemd/blob/main/man/systemd.unit.xml)를 따른다. 종료 대기 시간도 유한하게 설정하고 스레드가 그 안에 종료되는지 검증한다.

**다음 명령은 패키지가 unit과 프로그램 본체를 설치하고 `/etc/deauth-wips/wipsd.toml`을 실제 장치에 맞게 설정한 이후에 사용한다. 저장소의 템플릿 파일은 설치·활성화를 자동으로 수행하지 않는다.**

```bash
sudo systemctl daemon-reload
sudo systemctl start wipsd.service
systemctl status wipsd.service
sudo journalctl -u wipsd.service -f
```

정지는 `sudo systemctl stop wipsd.service`를 사용한다. 부팅 자동 시작 검증 단계에서는 `sudo systemctl enable wipsd.service`를 사용한다. Kali 서비스 활성화는 macOS에서 VM을 자동으로 켜는 것까지 포함하지 않는다.

### Notification Bridge 사용자 서비스

Notification Bridge는 `wipsd`와 별개의 `deauth-wips-notification-bridge.service` systemd user service로 로그인 세션에서 실행한다. Bridge는 실행 사용자의 UID와 session bus만 사용하며 UID를 인자로 받지 않는다. 설치 시 `/etc/deauth-wips/wipsd.toml`의 `notification.user_id`를 해당 사용자의 `id -u`와 일치시킨다.

Bridge는 `wipsd`를 시작·종료하거나 상태를 감시하지 않고, `wipsd`도 Bridge를 시작·종료하지 않는다. 사용자가 로그인하지 않았거나 Bridge·D-Bus가 사용할 수 없으면 Event Handler의 공격·실패 기록은 계속 유지되지만 해당 실시간 알림은 폐기되며 나중에 재생하지 않는다. Bridge의 진단은 user journal에서 확인한다.

```bash
systemctl --user daemon-reload
systemctl --user enable --now deauth-wips-notification-bridge.service
systemctl --user status deauth-wips-notification-bridge.service
journalctl --user -u deauth-wips-notification-bridge.service -f
```

Bridge unit의 설치 경로와 `ExecStart`는 [`config` 템플릿](../../../../config/deauth-wips-notification-bridge.service)을 따른다. socket 권한, timeout, 재시작과 종료 계약은 [Notification Bridge 기능 명세](../notification_bridge/notification_bridge.md)를 단일 원본으로 사용한다.

## 7. 구현 후 검증 기준

자동 검증 코드는 `tools/packet_capture_validator/test_capture.py`에 있다. 실수신·재분석·백그라운드 유지는 사용자 확인을 마쳤으며, Wireshark 대조·USB 분리·장시간 수집·전체 통합은 후속 검증 대상이다.

2026-09-30 macOS의 Python 3.12.14·Scapy 2.7.0 환경에서 Deauth 전용 필터와 PCAP 시각 역전 처리를 포함한 새 수집기 22개와 기존 모니터 8개, 총 30개 자동 테스트가 통과했다. 실행 명령과 범위는 [테스트 안내](../../../../tools/packet_capture_validator/README.md)에 기록한다.

| 환경 | 검증 내용과 기대 결과 |
|---|---|
| macOS·Kali, 합성 패킷 | 헤더·누락값·sequence·retry를 공용 모델로 정확하게 변환 |
| 가짜 시계·테스트 소비자 | 시간 기준, 같은 시각의 FIFO, 세션 재시작, 큐 포화 시 실패 전달 확인 |
| Kali 단독 수집 | USB·드라이버·monitor mode·고정 채널·캡처 권한 확인 |
| Kali 30분 연속 실행 | 터미널을 닫아도 동작. 무통신으로 종료되지 않고 패킷 보관 수와 큐 사용량이 제한을 지킴 |
| Kali 장애 처리 | USB 분리·캡처 스레드 중단을 알리고 실패 기록 후 종료. 재시도 한도에서 정지 |
| Kali 정상 종료 | 정지 요청 후 자원을 해제하고 프로세스·스레드가 남지 않음 |
| Kali 재부팅 | 활성화한 서비스가 모드·채널 준비 후 자동 시작. 장치가 없으면 시작 실패가 확인됨 |
| VM 재개 | 수집 공백을 기록하고 장치 확인 후 새 세션으로 재시작 |
| 전체 연결 | Detector와 같은 시계를 사용하고 Event Handler까지 결과가 순서대로 전달됨 |

기존 `tools/wifi_monitor_validator/test_monitor.py`의 참조를 실제 `libs/wifi_monitor.py`로 수정했다. 기존 모니터와 새 Packet Capture의 자동 테스트를 함께 실행할 수 있다.

검증에는 합성 패킷·PCAP과 본인 소유의 격리망을 사용한다. 문서 예시와 결과의 네트워크 식별자는 익명화한다.

## 8. 추가로 확인하거나 확정할 항목

- Kali의 Python 버전
- 재부팅·재연결 후 `rtl8xxxu`와 `mon0`의 모드·채널 준비 동작
- 공유 폴더의 실제 경로와 대상 AP의 채널
- 대상 프레임 범위, 큐 상한과 대기 시간
- `wipsd.service` 배치 경로·권한과 장치 준비 절차
- 설치한 `notification_user_id`와 Bridge user service 실행 UID의 일치 여부
