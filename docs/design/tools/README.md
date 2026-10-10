# tools 설계 문서

`tools/`에서 개발하는 보조 프로그램과 오프라인 개발 파이프라인의 설계 문서를 모은다.

- `data_generator/`: 데이터 분할·생성 절차의 설계 요구사항
- `detector_parameter_tuner/`: 탐지 규칙의 입력, 실행, 평가와 파라미터 탐색 절차의 설계 요구사항
- [`wifi_monitor_validator/`](wifi_monitor_validator/README.md): 초기 프레임 관찰 도구의 역할, 의존성 및 오프라인 회귀 테스트 명세
- [`fake_dbus_notification_service/`](fake_dbus_notification_service/README.md): Notification Bridge가 호출하는 Freedesktop 알림 서비스의 테스트 대역
