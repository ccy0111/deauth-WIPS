# 데이터셋 생성 모듈

원본 또는 가공 데이터의 메타데이터를 읽어 개발·검증·테스트용 데이터셋 명세를 재현 가능하게 생성한다. 현재 구현은 Parquet 자체를 복제하지 않고, 각 원본 파일의 역할을 지정하는 분할 데이터셋을 생성한다.

데이터 역할, 누수 방지, 그룹 분할과 재사용 금지에 관한 요구사항은 [`docs/design/tools/data_generator/dataset-split-policy.md`](../../docs/design/tools/data_generator/dataset-split-policy.md)를 따른다. 이 README는 모듈의 실행 방법과 공개 입·출력만 설명하며 분할 정책의 원본으로 사용하지 않는다.

`split_awid3_deauth.py`는 AWID3 가공 데이터의 `manifest.csv`만 읽어 `split-v1` 분할 명세를 만든다. 원본 Parquet을 이동하거나 복제하지 않는다.

```bash
python3 tools/data_generator/split_awid3_deauth.py \
  data/processed/awid3/deauth_selected/metadata/manifest.csv \
  data/processed/awid3/deauth_selected/splits/split-v1
```

이 모듈의 출력 계약은 `assignment.csv`와 `summary.json`이다. Pipeline은 이 명세를 소비하지만, 이 모듈의 분할 알고리즘 내부에는 의존하지 않는다.

`analyze_deauth_bursts.py`는 지정한 split 역할에서 실제 Deauthentication 프레임만 선별하고, BSSID별 burst 크기 분포를 익명 집계한다. MAC 주소 등 원본 식별자는 출력하지 않는다.
