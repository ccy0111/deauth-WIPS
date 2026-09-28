# 📡 Deauth WIDS

## 🔎 프로젝트 소개

Deauth WIDS는 Wi-Fi 연결을 강제로 끊는 **Deauthentication 공격**을 탐지하는 프로젝트입니다.

무선 네트워크에서 오가는 연결 해제 신호를 관찰하고, 짧은 시간에 같은 신호가 반복되는 등 공격으로 의심되는 패턴을 발견하면 사용자에게 알립니다. 정상적인 연결 종료와 공격을 가능한 한 구분하고, 탐지 이유를 사람이 이해할 수 있도록 보여주는 것을 목표로 합니다.

공개 무선 네트워크 데이터셋인 AWID3를 활용해 탐지 규칙을 개발하고 검증하며, 최종적으로 Linux 환경에서 동작하는 WIDS(Wireless Intrusion Detection System)를 구현합니다.

## 🛠️ 기술 스택

- Python 가상환경은 저장소 루트의 `.venv`를 사용한다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

가상환경을 활성화하지 않고 `.venv/bin/python`을 직접 사용해도 된다.

## 👥 참여자
