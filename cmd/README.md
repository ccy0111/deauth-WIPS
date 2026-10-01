# cmd

사용자가 직접 실행하는 CLI, 데몬, 서비스 진입점을 둔다. 실제 로직은 `src/`를 호출하고 이 디렉터리에는 실행 조립 코드만 최소한으로 유지한다.

처음 실행하는 팀원은 [Packet Capture 인수인계](../docs/packet-capture-handoff.md)를 따른다.

- `packet_capture.py`: Packet Capture에 테스트 소비자를 연결해 익명 통계를 출력한다. `--iface`와 `--channel`로 Linux 실시간 입력을, `--read`로 PCAP 입력을 선택한다. `--frames deauth`는 Deauth만 전달하며 기본값은 `management`다. [실행·검증 안내](../tools/packet_capture_validator/README.md)를 따른다.

`--help` 또는 `-h`로 옵션을 확인한다. PCAP 시각 역전은 기본적으로 실패하며, `--read`에 `--pcap-time-policy clamp`를 지정하면 원본을 보존하면서 객체 시각을 보정해 계속 읽는다. 보정 건수와 최대 보정량은 통계에 표시된다.
