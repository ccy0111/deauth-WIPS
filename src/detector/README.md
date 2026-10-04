# Detector

이 기능은 [`Detector` 실시간 원본 명세](../../docs/design/system_architecture/detector/detector.md)를 구현한 것이다.

다음 검증을 완료했으며, 전체 16개 테스트가 통과했다.

- 파라미터 튜너 Detector Core와 retry 중복 제거, burst 점수 및 후보 상태 판정 일치
- 공용 튜닝 파라미터 적용과 Window/BSSID별 `ATTACK` 후보 전달
- Window 양끝 포함, 겹침, 패킷 공백 중 확정과 빈 Window 미출력
- 같은 시각의 FIFO 처리와 확정된 Window에 대한 늦은 이벤트 제외
- 단조 시계 오류의 `ComponentFailure` 변환과 종료 시 미완료 Window 폐기
- `DetectorWorker`의 탐지 결과 및 실패 전달

테스트 범위와 실행 방법은 [`Detector Validator`](../../tools/detector_validator/README.md)에 기록한다.
