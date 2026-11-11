# 📡 Deauth WIDS

## 🔎 프로젝트 소개

Deauth WIDS는 Wi-Fi 연결을 강제로 끊는 **Deauthentication 공격**을 탐지하는 프로젝트입니다.

무선 네트워크에서 오가는 연결 해제 신호를 관찰하고, 짧은 시간에 같은 신호가 반복되는 등 공격으로 의심되는 패턴을 발견하면 사용자에게 알립니다.

공개 무선 네트워크 데이터셋인 AWID3를 활용해 탐지 규칙을 개발하고 검증하며, 최종적으로 Linux 환경에서 동작하는 WIDS(Wireless Intrusion Detection System)를 구현합니다.

## 🛠️ 기술 스택

#### ✔️ Core & Back-End

<img src="https://img.shields.io/badge/python-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">


#### ✔️ Front-End

사용자용 Desktop App은 Python 표준 GUI인 Tkinter로 구현합니다.

## 📦 설치

릴리스의 `.deb`를 Kali Linux에서 설치한 뒤 monitor-mode interface와 채널을 설정합니다.

```bash
sudo apt install ./deauth-wips_0.1.2_all.deb
sudo deauth-wips-configure --interface wlan0mon --channel 6
```

설정 후 앱 메뉴의 **Deauth WIPS**에서 감시를 시작합니다. 패키지 생성 및 운영 경로는 [배포 문서](docs/deployment/README.md)를 따릅니다.

합성 입력으로 흐름을 점검하려면, 감시를 정지한 상태에서 `sudo deauth-wips-configure --source local`로 입력을 설정합니다. 같은 **감시 시작** 버튼을 누른 뒤 별도로 설치한 [Mock Packet Streamer](tools/demo_packet_stream/README.md)를 `deauth-wips-mock-streamer --once`로 실행합니다. 앱에서 합성 입력의 기록을 확인할 수 있으며 알림에는 `[TEST]`가 붙습니다. 실시간 수집으로 복귀하려면 감시를 정지하고 `sudo deauth-wips-configure --source monitor`를 실행합니다. 저장된 인터페이스와 채널이 없으면 `--interface`와 `--channel`을 함께 지정합니다.

---

## 👥 참여자

## 📄 라이선스

이 프로젝트는 **GNU General Public License v2.0 only** (`GPL-2.0-only`)로 배포한다. 자세한 조건은 [LICENSE](LICENSE)를 확인한다. 프로젝트가 사용하는 제3자 구성 요소에는 각 구성 요소의 라이선스가 별도로 적용된다.
