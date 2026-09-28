# Detector Core

정규화된 패킷 이벤트를 시간 Window로 묶어 BSSID별 Deauthentication burst를 판정한다. 공개 계약과 판정 규칙은 `docs/design/tools/detector_development_pipeline/02-detector-core.md`를 따른다.

## 공개 함수

```python
from tools.detector_development_pipeline.detector import detect

results = detect(events, params)
```

- `events`: `NormalizedEvent` iterable
- `params`: `DetectorParams`
- 반환값: Window와 BSSID 순서의 `list[DetectionResult]`

함수는 전달된 이벤트를 변경하지 않는다. Capture Session별 첫 이벤트가 첫 Window의 시작점이며, 서로 다른 `source_id`의 전역 ATTACK 후보 집계는 공유하지 않는다.
