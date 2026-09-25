# detector

규칙 개발 파이프라인의 독립 Detector Core다. 파일 형식, AWID3, 정답 Label,
평가 지표를 알지 않으며 `NormalizedEvent + DetectionConfig -> DetectionResult`
계약만 구현한다.

`Rule` 프로토콜 구현을 `RuleRegistry`에 등록해 사용한다. 이 디렉터리에는 특정
공격을 판정하는 실제 규칙을 두지 않는다. 설정은 실행 전에 검증되고 SHA-256
해시가 결과에 기록된다. 이벤트는 `source_id` 내부에서 시간순이어야 하며 서로
다른 source와 group 사이의 persistence/cooldown 상태는 공유되지 않는다.

코어는 파일을 읽거나 쓰지 않는다. Adapter가 이벤트를 만들고 호출자가 결과를
계약 형식으로 저장한다. 빈 Window는 만들지 않으며 Window 경계는 Unix epoch의
`window_stride` 배수에 정렬된다. 공격 임계값을 넘었지만 persistence를 아직
충족하지 않았거나 cooldown 중인 Window는 `WARNING`으로 출력한다.
