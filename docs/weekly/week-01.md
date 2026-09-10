# 1주차 - Deauthentication 프레임 분석과 WIDS 프로젝트 초안

## 1주차 목표

이번 주에는 IEEE 802.11 deauthentication 프레임의 역할과 구조를 이해하고, 보호되지 않은 관리 프레임에서 발생하는 위조 및 서비스 거부 취약점을 정리한다. 이를 바탕으로 Linux 환경에서 동작하는 deauthentication 공격 탐지 시스템의 목적, 운영 위치와 계층형 탐지 구조를 설계한다.

- deauthentication 프레임의 역할과 연결 절차 정리
- 프레임 헤더와 reason code 등 탐지에 필요한 필드 분석
- 관리 프레임 위조가 가능한 이유와 PMF의 보호 범위 정리
- Linux 기반 WIDS 구현안 작성
- 규칙 기반 패턴 분석과 선택적 ML 분석의 계층 구조 설계

공격 프레임 생성, 무선 프레임 송신 및 공격 재현은 이번 주 범위에 포함하지 않는다.

## Deauthentication이란?

IEEE 802.11 무선 LAN의 프레임은 크게 관리(Management), 제어(Control), 데이터(Data) 프레임으로 나뉜다. 관리 프레임은 AP와 클라이언트(STA)가 네트워크를 찾고, 인증하고, 결합 상태를 유지하거나 해제하는 데 사용된다. Deauthentication은 관리 프레임의 한 subtype이며, AP 또는 STA가 상대에게 현재의 802.11 인증 관계를 종료한다고 알릴 때 사용한다.

인프라스트럭처 모드에서 연결은 개념적으로 다음 순서로 형성된다.

```text
STA -> Authentication -> AP
STA -> Association Request -> AP
STA <- Association Response <- AP
        [보안 네트워크의 키 교환과 상위 계층 연결]
```

여기서 802.11 Authentication은 AP와 STA 사이의 MAC 계층 절차를 의미하며, WPA/WPA2/WPA3에서 사용자를 검증하거나 세션 키를 만드는 전체 보안 절차와 동일한 개념은 아니다. 보안 네트워크에서는 association 이후 별도의 키 교환 등이 이어진다.

연결 종료에 사용되는 두 관리 프레임은 서로 범위가 다르다.

| 프레임 | 의미 | 수신 후 상태 |
|---|---|---|
| Disassociation | 현재 association 관계를 종료한다. | 인증 관계는 남을 수 있으므로 다시 association할 수 있다. |
| Deauthentication | 인증 관계를 종료한다. | association도 유지될 수 없으며, 다시 연결하려면 인증 단계부터 진행해야 한다. |

Deauthentication은 AP와 STA 어느 쪽에서도 보낼 수 있다. AP 종료, 정책에 따른 접속 해제, 로밍 및 클라이언트 종료와 같은 정상 상황에서도 관찰될 수 있으므로 프레임의 존재만으로 공격이라고 판단할 수 없다.

## Deauthentication 프레임 구조

일반적인 deauthentication MPDU는 24바이트 관리 프레임 MAC 헤더와 2바이트 reason code로 구성된다. 캡처 환경에 따라 앞에는 Radiotap 같은 메타데이터 헤더가 붙을 수 있고, 뒤의 4바이트 FCS는 무선 장치나 드라이버가 제거해 캡처 파일에 나타나지 않을 수 있다.

```text
+--------------------------+
| Frame Control (2 bytes)  |
+--------------------------+
| Duration/ID (2 bytes)    |
+--------------------------+
| Destination / Addr 1 (6) |
+--------------------------+
| Source / Addr 2 (6)      |
+--------------------------+
| BSSID / Addr 3 (6)       |
+--------------------------+
| Sequence Control (2)     |
+--------------------------+
| Reason Code (2)          |
+--------------------------+
| FCS (4, optional capture)|
+--------------------------+
```

### Frame Control

Frame Control은 2바이트 비트 필드이며 프레임의 종류와 처리 상태를 나타낸다.

| 필드 | 크기 | 탐지 관점의 의미 |
|---|---:|---|
| Protocol Version | 2 bits | 사용 중인 802.11 MAC 프로토콜 버전 |
| Type | 2 bits | `00`이면 Management 프레임 |
| Subtype | 4 bits | `1100`이면 Deauthentication |
| To DS / From DS | 각 1 bit | 관리 프레임에서는 일반적으로 둘 다 0 |
| More Fragments | 1 bit | 추가 fragment 존재 여부 |
| Retry | 1 bit | 재전송 여부. 중복 집계 방지에 활용 가능 |
| Power Management | 1 bit | 송신 STA의 전원 관리 상태 |
| More Data | 1 bit | 추가 데이터가 버퍼에 있는지 표시 |
| Protected Frame | 1 bit | 프레임 본문의 보호 여부 표시 |
| Order/+HTC | 1 bit | 순서 또는 HT Control 관련 표시 |

Wireshark에서는 다음 display filter로 deauthentication 프레임을 확인할 수 있다.

```text
wlan.fc.type_subtype == 0x000c
```

`wlan.fc.type == 0 && wlan.fc.subtype == 12`처럼 type과 subtype을 따로 비교할 수도 있다. 이는 이미 수집된 패킷에 적용하는 display filter이다. 무선 인터페이스가 실제로 수집할 패킷을 결정하는 capture filter는 별개의 개념이다.

### 주소 필드

일반적인 인프라스트럭처 BSS에서는 다음 세 주소를 중점적으로 본다.

- Destination Address(DA): 프레임을 받는 AP 또는 STA이다. 특정 주소 또는 브로드캐스트 주소일 수 있다.
- Source Address(SA): 프레임을 보냈다고 주장하는 AP 또는 STA이다.
- BSSID: 프레임이 속한 BSS를 식별한다.

SA는 무선으로 전달된 값이며, PMF가 적용되지 않은 환경에서는 공격자가 AP 또는 STA의 주소를 흉내 낼 수 있다. `DA + SA + BSSID` 조합은 프레임의 송신·수신 관계와 소속 BSS를 나타낸다.

브로드캐스트 DA는 여러 STA를 수신 대상으로 지정한다. 이러한 프레임은 정상적인 AP 종료나 관리 동작에서도 나타날 수 있다.

### Sequence Control과 Retry

Sequence Control은 sequence number와 fragment number를 포함한다. 동일한 송신 주소에서 sequence number가 반복되거나 기존 흐름과 불연속적인 값이 나타날 수 있다. 패킷 손실, 캡처 위치와 장치별 구현 차이도 sequence 흐름에 영향을 준다.

Retry bit가 설정된 프레임은 이미 전송한 프레임의 재전송일 수 있다. 동일한 sequence number와 fragment number를 가진 재전송 프레임은 단순 개수 집계에서 별개의 프레임으로 계산될 수 있다.

### Reason Code

Reason Code는 2바이트 필드로, 송신자가 인증 관계를 종료한 이유를 나타낸다. 자주 확인할 수 있는 예시는 다음과 같다.

| 값 | 의미 |
|---:|---|
| 1 | 구체적인 이유가 명시되지 않음 |
| 2 | 이전 인증이 더 이상 유효하지 않음 |
| 3 | 송신 STA가 BSS를 떠남 또는 이미 떠남 |
| 6 | 인증되지 않은 STA가 보낸 Class 2 프레임 |
| 7 | 결합되지 않은 STA가 보낸 Class 3 프레임 |

Reason code는 송신자가 작성하는 값이다. PMF가 없는 환경에서는 위조 프레임에도 정상 프레임과 같은 reason code가 들어갈 수 있다.

## 취약점

### 보호되지 않은 관리 프레임의 위조

초기 IEEE 802.11 보안 체계는 데이터 프레임 보호에 집중했으며, deauthentication과 disassociation 같은 관리 프레임에는 송신자 인증과 무결성 보호가 적용되지 않았다. 이 환경에서는 공격자가 정상 AP 또는 STA의 MAC 주소를 스푸핑한 프레임을 만들 수 있고, 수신자는 주소 필드만으로 실제 송신자를 검증하기 어렵다.

Deauthentication은 상대의 응답이나 합의가 완료되어야 효력이 발생하는 절차가 아니라, 유효한 종료 통보를 수신한 장치가 상태를 변경하는 구조이다. 위조 프레임이 수락되면 클라이언트는 연결을 잃고 다시 인증·결합해야 한다. 이를 반복하면 재접속을 방해하는 서비스 거부(DoS)로 이어질 수 있다.

### 탐지가 어려운 이유

정상 프레임과 위조 프레임의 기본 형태는 유사하다. 공격자는 정상 AP의 SA와 BSSID를 복제하고 흔한 reason code를 선택할 수 있으므로 다음과 같은 단일 조건만으로는 공격을 확정하기 어렵다.

- SA가 보호 대상 AP와 같다는 사실
- reason code가 특정 값이라는 사실
- DA가 브로드캐스트라는 사실
- 짧은 시간에 deauthentication 프레임이 한 번 관찰됐다는 사실

따라서 개별 패킷의 모양보다 시간에 따른 흐름과 맥락을 분석해야 한다. 평상시 기준선과 비교한 급증, 여러 STA로의 확산, 반복 주기, sequence 이상, PMF 정책과 protected bit의 불일치 등을 종합하는 방식이 필요하다.

탐지 과정에서는 다음과 같은 오탐·중복 요인을 함께 고려해야 한다.

- SA와 BSSID는 흐름을 묶는 식별자로 활용하되 인증된 송신자 신원으로 간주하지 않는다.
- 브로드캐스트 DA는 중요한 위험 신호로 보되 단독 공격 판정 조건으로 사용하지 않는다.
- Reason code는 발생 빈도, 주소 관계, PMF 상태와 주변 관리 프레임을 함께 확인한다.
- Sequence number의 불연속은 패킷 손실과 장치별 구현 차이도 발생 원인이 될 수 있으므로 보조 신호로 사용한다.
- Retry bit, sequence number와 fragment number를 함께 비교해 재전송 프레임의 중복 집계를 줄인다.

### PMF의 역할과 한계

PMF(Protected Management Frames, IEEE 802.11w 기반)는 결합 이후의 deauthentication, disassociation 및 일부 action 관리 프레임에 무결성 보호와 재전송 방지 기능을 제공한다. 일대일 robust management frame은 기존 세션 키로 보호하고 그룹 주소 프레임은 별도의 무결성 키를 사용한다. 수신자는 보호가 필요한 상황에서 검증되지 않은 위조 프레임을 거부할 수 있다.

PMF는 WPA2 환경에서 선택적으로 사용될 수 있고 WPA3에서는 필수이다. 그러나 결합 이전 프레임, PMF를 지원하지 않거나 선택 모드로 동작하는 장치, 무선 주파수 재밍까지 모두 해결하지는 않는다. 탐지 시스템도 `Protected Frame` bit 하나만 보지 말고 AP가 광고한 PMF capability/requirement와 실제 프레임 상태를 함께 확인해야 한다.

## 프로젝트 초안

### 프로젝트 목표

이 프로젝트의 8주 결과물은 Linux 환경에서 deauthentication 프레임을 수동적으로 감시하고 비정상 패턴을 탐지하는 경량 WIDS로 한정한다. 탐지 시 사용자에게 위험도와 근거를 즉시 알리고 조사에 필요한 최소 증거를 보존한다. 공격 프레임 송신, 자동 차단과 같은 능동 대응 기능은 구현 범위에 포함하지 않는다.

> 정상적인 연결 종료와 deauthentication 공격을 설명 가능한 기준으로 구분할 수 있는가?

### 동작 환경과 배치 위치

센서는 Linux 장비에서 동작하며 모니터 모드를 지원하는 무선 인터페이스를 사용한다. 보호 대상 AP의 전파를 관찰할 수 있는 위치에 센서를 두고, 대상 BSSID와 채널을 설정 파일에 등록한다.

하나의 무선 인터페이스가 여러 채널을 순회하면 다른 채널을 보는 동안 관찰 공백이 발생한다. 초기 버전은 정확한 시간 기반 분석을 위해 하나의 보호 대상 채널에 고정한다. 여러 채널을 동시에 감시해야 한다면 채널별 인터페이스 또는 센서를 추가하는 방식으로 확장한다.

```text
[AP / STA가 사용하는 무선 채널]
               |
               | 수동 패킷 관찰
               v
[Linux 센서: monitor mode]
               |
               v
[수집 -> 정규화 -> 패턴 분석 -> 선택적 ML 분석 -> 알림/기록]
```

센서는 트래픽을 차단하는 네트워크 경로에 인라인으로 배치되지 않는다. 센서가 중단되어도 기존 Wi-Fi 통신을 직접 끊지는 않지만 중단 시간 동안 탐지 공백이 발생한다. 프로세스 상태와 마지막 패킷 수집 시각을 별도로 감시해 센서 장애를 공격 부재로 오해하지 않도록 한다.

### 전체 처리 구조

```text
무선 인터페이스
    |
    v
1. Capture
   관리 프레임과 무선 메타데이터 수집
    |
    v
2. Normalize
   시각, 채널, RSSI, DA, SA, BSSID, sequence/retry,
   protected bit, reason code를 공통 이벤트로 변환
    |
    v
3. Pattern Analysis
   짧은 시간 창에서 규칙별 위험 점수 계산
    |
    +-- 낮은 위험 ----> 요약 지표만 기록
    |
    +-- 높은 위험 ----> 즉시 경고 + 증거 보존
    |
    +-- 판단 보류 ----> 4. Optional ML Layer
                         더 넓은 시간 Window를 추가 분석
                              |
                              +-- 정상 가능성 높음 -> 기록
                              +-- 공격 가능성 높음 -> 경고
                              +-- ML 미사용/실패 -> 규칙 판정 유지
```

| 구성 요소 | 책임 |
|---|---|
| Capture | Linux 무선 인터페이스에서 패킷을 읽고 수집 시각과 채널 정보를 전달한다. |
| Parser/Normalizer | deauthentication 프레임을 식별하고 필요한 필드를 공통 이벤트로 변환한다. |
| Window Aggregator | BSSID, SA, DA 단위로 짧은 시간 창의 빈도와 분포를 계산한다. |
| Rule Engine | 명시적인 규칙과 가중치로 위험 점수 및 판정 근거를 만든다. |
| Optional ML Analyzer | 규칙만으로 애매한 흐름을 더 넓은 시간 Window에서 추가 분석한다. |
| Alert Manager | 중복 경고를 억제하고 사용자에게 위험도와 근거를 전달한다. |
| Evidence Store | 익명화된 이벤트와 필요한 범위의 패킷 증거를 제한적으로 보관한다. |

### 필수 계층: 규칙 기반 패턴 분석

프로젝트의 핵심 탐지기는 결과를 설명하고 조정하기 쉬운 규칙 기반 패턴 분석으로 구현한다. 이 계층은 ML 사용 여부와 관계없이 항상 동작하며, 그 자체로 최종 WIDS를 구성할 수 있어야 한다. 개별 규칙은 공격 확정 조건이 아니라 위험 점수에 기여하는 신호로 취급한다.

- 단위 시간당 deauthentication 프레임 수가 설정 임계치를 넘는가
- 평상시 기준선과 비교해 발생량이 갑자기 증가했는가
- 동일 BSSID가 짧은 시간에 여러 STA로 프레임을 보내는가
- 동일 STA에 동일·유사한 프레임이 반복되는가
- 브로드캐스트 DA가 반복되는가
- sequence number와 retry 조합에 비정상적인 반복이나 불연속이 있는가
- 등록되지 않은 BSSID가 보호 대상 AP의 SA를 사용하는가
- AP의 PMF 정책과 protected bit가 모순되는가
- 특정 reason code가 평소 분포와 다르게 급증하는가

판정 결과는 `NORMAL`, `WARNING`, `ATTACK`으로 구분하고 최종 점수와 함께 발동한 규칙 목록을 기록한다. 임계치는 코드에 고정하지 않고 환경별 설정으로 관리한다.

규칙과 임계값은 처음부터 고정된 정답으로 가정하지 않는다. AWID3의 학습용 구간에서 반복 패턴을 관찰해 후보 규칙을 구현하고, 검증용 구간의 정밀도(Precision), 재현율(Recall), F1-score, 오탐률과 미탐률을 확인하며 반복적으로 조정한다. 특정 데이터 구간에만 맞춘 규칙이 되지 않도록 임계값을 결정한 데이터와 성능을 보고할 데이터를 분리한다.

### 선택 계층: 넓은 시간 Window의 ML 분석

ML은 규칙 기반 탐지가 실패했을 때 이를 대신하는 대체 계층이 아니라, 규칙 기반 패턴 분석 위에 선택적으로 쌓는 상위 분석 계층이다. 짧은 Window에서는 명확한 급증을 규칙으로 빠르게 판단하고, `WARNING`처럼 애매한 흐름은 더 넓은 Window로 집계한 feature를 ML이 추가 분석한다.

넓은 Window의 후보 feature는 다음과 같다.

- Window별 deauthentication 프레임 수와 증가율
- 프레임 사이의 평균·중앙 시간 간격
- 고유 대상 STA 수와 브로드캐스트 비율
- reason code별 비율
- 동일 Source/BSSID 반복 비율
- RSSI의 평균과 표준편차
- 재전송 및 중복 프레임 비율

ML 적용 여부는 규칙 기반 탐지의 평가 결과와 남은 오탐·미탐 패턴을 근거로 결정한다. 적용한다면 Logistic Regression과 Random Forest 같은 비교적 설명 가능한 모델부터 비교한다. ML이 비활성화되거나 모델 로딩·추론에 실패해도 규칙 기반 판정과 알림은 그대로 유지되어야 한다.

### 학습·검증 데이터: AWID3

공격 프레임을 직접 생성하거나 공격을 재현하지 않고, University of the Aegean Info-Sec-Lab이 공개한 [AWID3 데이터셋](https://icsdweb.aegean.gr/awid/awid3)을 학습과 검증에 사용한다. AWID3는 IEEE 802.1X EAP 환경의 정상·공격 트래픽을 포함하며, PMF가 동작하는 환경에서 수행한 802.11 계층 공격도 다룬다. 원시 PCAP과 253개 일반 feature 및 1개 label로 구성된 254열 CSV가 제공되므로 다음과 같이 사용한다.

- PCAP: 프레임 파서, 필드 정규화와 규칙 기반 패턴 분석 검증
- CSV: feature 의미 확인, 탐색적 분석과 선택적 ML 학습·비교
- Deauth 관련 구간과 label: 정상·공격 패턴 비교 및 성능 평가

AWID3에는 Deauth 외에도 Evil Twin, KRACK, Kr00k와 상위 계층 공격 등이 포함된다. 본 프로젝트는 deauthentication 탐지에 필요한 부분집합과 MAC/Radio 계층 feature만 선별해 사용하고, 다른 공격을 Deauth label에 섞지 않는다. 공식 페이지가 제시한 Deauth용 Wireshark filter는 subtype 10(Disassociation)과 12(Deauthentication)를 함께 포함하므로, 본 프로젝트의 입력을 만들 때는 subtype 12를 별도로 추출하고 필요하다면 subtype 10을 비교군으로 보존한다. 공식 filter가 공격 프레임의 대부분을 찾기 위한 보조 조건이라는 점도 고려해, 이를 그대로 정답 label로 간주하지 않는다.

학습과 검증은 패킷을 무작위로 섞는 방식이 아니라 캡처 세션 또는 연속된 시간 구간 단위로 분리한다. 인접 패킷이 양쪽 데이터에 동시에 포함되어 성능이 부풀려지는 누수를 방지하기 위해서다. AWID3에서 정한 label은 보존하고, MAC 주소와 IP 주소 같은 식별자는 로그와 문서에서 익명화한다.

데이터셋은 공개 제공되지만 다운로드에는 대학·기관 이메일, 소속과 사용 목적을 제출하고 승인을 받는 절차가 필요하다. 따라서 데이터 이용 승인을 개발 일정의 선행 조건으로 관리하며, 승인 전에는 공식 설명과 데이터 스키마를 바탕으로 파서 인터페이스를 준비한다.

### 알림과 증거 보존

경고에는 탐지 시각과 채널, 익명화된 BSSID·SA·DA, 시간 창의 프레임 수와 대상 수, 주요 reason code와 PMF 상태, 위험 등급과 발동 규칙, ML 추가 분석 여부와 결과를 포함한다. 동일한 흐름의 반복 경고는 일정 시간 묶어서 갱신해 알림 폭주를 막는다.

일반 로그와 문서에는 MAC 주소를 익명화한다. 조사에 원본 식별자가 꼭 필요한 경우에만 접근 제한과 짧은 보존 기간을 적용한 로컬 저장소에 둔다.

### 초기 구현 범위

포함 범위:

- Linux 모니터 모드 기반 실시간 프레임 수집
- deauthentication 프레임 파싱과 필드 정규화
- AWID3 PCAP 오프라인 분석과 AWID3 CSV 로딩
- 보호 대상 BSSID 및 채널 설정
- 시간 창 집계와 규칙 기반 위험 점수 계산
- 학습·검증 구간 분리와 규칙 성능 평가
- 넓은 시간 Window 기반 ML 추가 분석(선택)
- 콘솔·파일 기반 경고와 중복 경고 억제
- 익명화된 이벤트 기록과 센서 상태 확인

제외 범위:

- 공격 프레임 생성 또는 송신
- 모든 채널을 하나의 인터페이스로 동시에 감시하는 기능
- 공격자 위치 추정
- 실시간 ML 학습과 ML 단독 판정
- 검증되지 않은 자동 차단 또는 counter-deauthentication
- 일반적인 RF 재밍을 포함한 모든 무선 DoS 탐지

### 성공 기준

- deauthentication 프레임을 안정적으로 식별하고 필요한 필드를 추출한다.
- 단일 패킷이 아닌 시간 창과 복수 신호로 위험도를 계산한다.
- 모든 경고에 사람이 확인할 수 있는 판정 근거가 포함된다.
- AWID3의 학습 구간과 검증 구간을 분리하고 데이터 누수를 방지한다.
- ML 계층을 사용하지 않거나 분석이 실패해도 규칙 기반 탐지와 알림이 계속 동작한다.
- 정상 트래픽의 오탐률과 공격 데이터의 재현율을 측정할 수 있다.
- 공격 시작 추정 시각부터 경고까지의 탐지 지연을 측정할 수 있다.
- PMF 사용 여부와 센서 장애 상태를 판정 결과에 반영한다.

## 참고 자료

- NIST SP 800-97, [Establishing Wireless Robust Security Networks: A Guide to IEEE 802.11i](https://csrc.nist.gov/pubs/sp/800/97/final)
- NIST SP 800-48 Rev. 1, [Guide to Securing Legacy IEEE 802.11 Wireless Networks](https://csrc.nist.gov/pubs/sp/800/48/r1/final)
- NIST IR 8235, [Security Guidance for First Responder Mobile and Wearable Devices](https://csrc.nist.gov/pubs/ir/8235/final)
- Wireshark, [IEEE 802.11 display filter reference](https://www.wireshark.org/docs/dfref/w/wlan.html)
- University of the Aegean Info-Sec-Lab, [AWID3 Dataset](https://icsdweb.aegean.gr/awid/awid3)
- University of the Aegean Info-Sec-Lab, [AWID dataset download request](https://icsdweb.aegean.gr/awid/download)
