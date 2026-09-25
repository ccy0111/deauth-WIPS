# Input normalization tool

CSV 또는 PCAP을 탐지기용 `NormalizedEvent`와 평가 전용 `GroundTruth`로 분리한다. 공격 규칙이나 label 해석은 수행하지 않는다. 자세한 계약은 `docs/design/pipeline/contracts.md`와 `01-input.md`를 따른다.

```bash
python3 -m tools.pipeline.input.cli INPUT.csv OUTPUT_DIR --format csv
python3 -m tools.pipeline.input.cli INPUT.pcap OUTPUT_DIR --format pcap
```

PCAP 입력에는 `tshark`, Parquet 산출물에는 `pyarrow`가 필요하다. PCAP 자체에서는 GroundTruth를 만들지 않으므로 평가하려면 별도 annotation 변환이 필요하다. 출력 디렉터리는 새 경로여야 하며 기존 산출물을 덮어쓰지 않는다.

CSV와 PCAP 레코드는 각각 `csv.DictReader`와 `tshark` 표준 출력으로 순차 파싱한다. CSV의 `Label`은 각 원본 행과 같은 시각을 가진 point GroundTruth(`start_time == end_time`)로 보존한다. 연속 point를 이벤트 구간으로 병합하는 정책은 입력 단계가 추론하지 않으며 평가 단계가 명시적으로 적용한다.
