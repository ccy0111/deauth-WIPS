# 6주차 - `wipsd` 블랙박스 테스트용 패킷 입력 도구 구현 및 검증

## 1. 목표

`Packet Capture → Detector → Event Handler` 전체 파이프라인을 블랙박스로 검증하려면 실제 무선 공격을 송신하지 않으면서도 원하는 시각에 원하는 IEEE 802.11 프레임을 재현할 수 있어야 한다.

이번 주에는 `wipsd` 블랙박스 테스트의 원시 패킷 입력 경계에서 사용할 `TestPacketSource`를 구현하고, 실제 서비스의 `PacketCapture`에 연결해 다음 항목을 검증했다.

- 예약된 시각에 원시 관리 프레임을 순서대로 제공하는 기능
- 패킷이 없는 동안 정상적으로 대기하는 기능
- Deauthentication, Disassociation, Beacon 프레임 생성 기능
- sequence number와 retry bit 보존
- BSSID가 없는 Deauthentication 프레임 생성
- 캡처 장치 장애를 모사하는 제어된 입력 실패
- 입력 오류 검증과 자원 종료
- 기존 Packet Capture 및 Detector 연결 테스트와의 호환성

## 2. 테스트 경계

이번 도구는 `NormalizedEvent`나 `DetectionResult`를 직접 만들지 않는다. 익명화된 원시 Scapy 패킷만 제공하고, 이후 처리는 실제 서비스 코드를 그대로 통과한다.

```text
예약된 raw IEEE 802.11 프레임
              │
              ▼
       TestPacketSource
              │ PacketSource 공개 계약
              ▼
     실제 PacketCapture 구현
              │
              ▼
       NormalizedEvent 큐
```

따라서 Packet Capture의 프레임 필터, 주소 추출, 시각 부여, 순번 생성, 큐 전달과 실패 변환을 우회하지 않는다. 무선 인터페이스, raw socket과 송신 기능은 사용하지 않으며 모든 패킷은 메모리 안에서만 생성한다.

## 3. 구현 결과

구현은 `tools/test_packet_source/`에 배치했다.

| 파일 | 역할 |
|---|---|
| `source.py` | 예약 패킷, 유휴 대기와 제어된 실패를 제공하는 `TestPacketSource` |
| `frames.py` | 익명 주소를 사용하는 Deauthentication, Disassociation, Beacon 원시 프레임 생성 |
| `validate.py` | 실제 `PacketCapture` 경계를 통과하는 실행형 검증기 |
| `test_source.py` | 입력 도구와 Packet Capture 연결을 검증하는 자동 테스트 |
| `README.md` | 공개 API와 실행 방법 |

`ScheduledPacket(at, packet)`은 캡처 세션 시작 이후 `at`초에 제공할 원시 패킷을 표현한다. 패킷을 모두 제공한 뒤에도 `remain_open=True`이면 입력 장치가 살아 있는 것처럼 제한된 시간 동안 계속 대기한다. 이를 통해 정상 탐지 시나리오에서 `wipsd`가 스스로 종료되지 않고 `SIGTERM`까지 실행을 유지하는지 확인할 수 있다.

`failure_at`을 지정하면 해당 시각 이후의 읽기에서 오류를 발생시킨다. 실제 `PacketCapture`는 이 오류를 받아 MAC 주소를 익명화한 `ComponentFailure(source=packet_capture)`로 변환한다. 이는 블랙박스 명세의 `BB-F01` 입력으로 사용할 수 있다.

프레임 생성기는 프로젝트 문서와 로그에 실제 네트워크 식별자가 남지 않도록 locally administered 주소만 사용한다. `missing_bssid=True`를 사용하면 SA와 DA는 유지하고 BSSID 필드만 제거해 `BB-P06` 입력을 재현할 수 있다.

## 4. 자동 테스트

### 4.1 Test Packet Source 전용 테스트

다음 여섯 가지 테스트를 실행했고 모두 통과했다.

| 테스트 | 확인 내용 | 결과 |
|---|---|---|
| 예약 전달·유휴·종료 | 예정 시각 전에는 대기하고 시각 도달 후 순서대로 전달하며 종료 시 자원을 닫음 | 통과 |
| 유한 입력 종료 | `remain_open=False`에서 마지막 패킷 이후 입력 종료를 정확히 표현 | 통과 |
| 제어된 캡처 실패 | 예약된 오류가 실제 Packet Capture를 거쳐 실패 객체로 변환되고 MAC 주소가 제거됨 | 통과 |
| 실제 Deauth 필터 | Beacon과 Disassociation은 제외하고 Deauthentication만 정규화 | 통과 |
| BSSID 누락 | BSSID만 `None`으로 전달하면서 SA와 DA는 보존 | 통과 |
| 잘못된 입력 거부 | 역순 일정, 잘못된 일정 객체, 음수 시각과 비정상 시계를 명확히 거부 | 통과 |

실행 결과:

```text
Ran 6 tests in 0.041s
OK
```

### 4.2 기존 회귀 테스트

새 도구가 기존 Packet Capture와 Detector 연결 동작을 깨지 않았는지 확인하기 위해 다음 테스트를 함께 실행했다.

- `tools.packet_capture_validator.test_capture`
- `tools.packet_capture_validator.test_detector_bridge`

기존 회귀 테스트 28개가 모두 통과했다. Test Packet Source 테스트를 포함해 이번 변경과 관련된 자동 테스트는 총 34개가 모두 성공했다.

검증 범위에는 관리 프레임 정규화, Deauth 필터, retry 보존, 큐 포화, 캡처 실패, PCAP 왕복, 종료 신호, 시각 역행 처리와 Detector 연결이 포함된다.

## 5. 실행형 경계 검증 결과

검증기는 다음 네 개의 원시 프레임을 시각 순서대로 입력했다.

1. Beacon 1건
2. Disassociation 1건
3. Deauthentication 원본 1건
4. 같은 sequence number의 retry Deauthentication 1건

실제 `PacketCapture`를 제품 설정과 같은 `deauth` 필터로 실행한 결과는 다음과 같다.

| 항목 | 결과 |
|---|---:|
| 관찰한 원시 프레임 | 4 |
| 필터에서 제외한 프레임 | 2 |
| Detector 입력 큐로 전달한 Deauth | 2 |
| sequence number 보존 | 성공 |
| retry bit 보존 | 성공 |
| 입력 소스 종료 및 자원 정리 | 성공 |
| 발생한 `ComponentFailure` | 0 |

검증기의 모든 판정 항목이 `true`였으며 최종 상태는 다음과 같았다.

```json
{
  "status": "passed",
  "observed": 4,
  "ignored": 2,
  "emitted": 2,
  "deauth": 2
}
```

## 6. 실행 환경

저장소에 `.venv`가 없는 상태였으므로 현재 시스템의 Python 3.14.7과 Scapy 2.7.0.1로 실행했다. Scapy가 import 과정에서 Linux 인터페이스 목록을 조회하므로 샌드박스 밖에서 테스트를 실행했지만, 테스트 도구 자체는 무선 인터페이스를 열거나 패킷을 송신하지 않았다.

## 7. 결론

이번 구현과 검증은 매우 성공적이다. 단순히 가짜 객체를 Detector에 넣은 것이 아니라, 원시 IEEE 802.11 프레임을 실제 Packet Capture 경계에 제공해 필터링과 정규화 경로가 그대로 동작함을 확인했다. 새 테스트 6개와 기존 회귀 테스트 28개, 총 34개가 전부 통과했고 실행형 검증기도 모든 조건을 만족했다.

특히 정상 유휴 상태, retry 프레임, BSSID 누락, 캡처 장치 실패처럼 전체 파이프라인 테스트에 반드시 필요한 입력을 하나의 안전하고 결정적인 도구로 재현할 수 있게 되었다. 실제 Deauthentication 프레임을 공중으로 송신하지 않으므로 개발 장비나 주변 네트워크에 영향을 주지 않고 반복 테스트할 수 있다.

다만 이번 성공 범위는 **블랙박스 테스트 입력 도구와 Packet Capture 경계 검증**이다. [`pipeline-black-box-testing.md`](../design/system_architecture/bootstrap/pipeline-black-box-testing.md)의 `BB-P01`부터 `BB-S01`까지 전체 `wipsd` 시나리오를 아직 모두 실행한 것은 아니다.

다음 작업은 Bootstrap에 테스트용 외부 경계 주입 방법을 연결하고, 시나리오별 격리 기록 디렉터리와 Notification Bridge 테스트 수신기를 준비한 뒤 11개 블랙박스 시나리오 전체를 자동화하는 것이다.
