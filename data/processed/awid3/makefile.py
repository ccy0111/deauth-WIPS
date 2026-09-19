from pathlib import Path
from collections import Counter
import hashlib
import json

import pandas as pd


# ============================================================
# 1. Path 
# ============================================================

INPUT_ROOT = Path("/kaggle/input")
OUTPUT_ROOT = Path("/kaggle/working/awid3_deauth_selected")

PARQUET_DIR = OUTPUT_ROOT / "parquet"
METADATA_DIR = OUTPUT_ROOT / "metadata"

PARQUET_DIR.mkdir(parents=True, exist_ok=True)
METADATA_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# 2. Columns
# - 원본 프레임 추적 정보
# - 시간 정보
# - 무선 수신 정보
# - IEEE 802.11 프레임 필드
# - 평가용 Label
# ============================================================

REQUESTED_COLUMNS = [
    # 원본 프레임 추적 및 시간
    "frame.number",
    "frame.time",
    "frame.time_epoch",
    "frame.time_relative",
    "frame.time_delta",
    "frame.time_delta_displayed",
    "frame.len",

    # Radiotap 정보
    "radiotap.channel.freq",
    "radiotap.channel.flags.cck",
    "radiotap.channel.flags.ofdm",
    "radiotap.datarate",
    "radiotap.dbm_antsignal",
    "radiotap.mactime",

    # Wi-Fi Radio 정보
    "wlan_radio.channel",
    "wlan_radio.frequency",
    "wlan_radio.signal_dbm",
    "wlan_radio.data_rate",
    "wlan_radio.phy",
    "wlan_radio.timestamp",
    "wlan_radio.start_tsf",
    "wlan_radio.end_tsf",

    # 802.11 Frame Control
    "wlan.fc.type",
    "wlan.fc.subtype",
    "wlan.fc.ds",
    "wlan.fc.frag",
    "wlan.fc.retry",
    "wlan.fc.protected",
    "wlan.fc.pwrmgt",
    "wlan.fc.moredata",
    "wlan.fc.order",

    # 주소
    "wlan.sa",
    "wlan.da",
    "wlan.bssid",
    "wlan.ta",
    "wlan.ra",

    # 프레임 상태
    "wlan.seq",
    "wlan.duration",
    "wlan.fixed.reason_code",
    "wlan.fcs.bad_checksum",

    # PMF capability
    "wlan.rsn.capabilities.mfpc",

    # 평가용 정답
    "Label",
]


# # ============================================================
# # 3. Deauth CSV 탐색
# # ============================================================

all_csv_files = sorted(INPUT_ROOT.rglob("*.csv"))

deauth_csv_files = [
    path
    for path in all_csv_files
    if "deauth" in str(path).lower()
]

# print(f"전체 CSV 파일 수: {len(all_csv_files):,}")
# print(f"Deauth 관련 CSV 파일 수: {len(deauth_csv_files):,}")

# for path in deauth_csv_files[:20]:
#     size_mb = path.stat().st_size / 1024**2
#     print(f"{size_mb:10.2f} MB | {path}")

# ============================================================
# 4. 필요한 열 chunk 단위로 Parquet 저장
# ============================================================

CHUNK_SIZE = 250_000

manifest_rows = []
global_label_counts = Counter()
global_row_count = 0

all_present_columns = set()
all_missing_columns = set()

for file_index, csv_path in enumerate(deauth_csv_files, start=1):
    relative_path = csv_path.relative_to(INPUT_ROOT)

    # 같은 이름의 파일이 다른 폴더에 있을 수 있으므로
    # 전체 상대 경로를 이용해 고유 ID를 생성한다.
    source_id = hashlib.sha1(
        str(relative_path).encode("utf-8")
    ).hexdigest()[:12]

    print()
    print(
        f"[{file_index}/{len(deauth_csv_files)}] "
        f"처리 시작: {relative_path}"
    )

    # 헤더만 읽어 실제 존재하는 열을 확인한다.
    header = pd.read_csv(
        csv_path,
        nrows=0,
        low_memory=False,
    ).columns.tolist()

    present_columns = [
        column
        for column in REQUESTED_COLUMNS
        if column in header
    ]

    missing_columns = [
        column
        for column in REQUESTED_COLUMNS
        if column not in header
    ]

    all_present_columns.update(present_columns)
    all_missing_columns.update(missing_columns)

    print(f"  존재하는 선택 열: {len(present_columns)}")
    print(f"  없는 선택 열: {len(missing_columns)}")

    if "Label" not in present_columns:
        raise ValueError(
            f"{relative_path} 파일에 Label 열이 없습니다."
        )

    file_label_counts = Counter()
    file_row_count = 0

    reader = pd.read_csv(
        csv_path,
        usecols=present_columns,
        dtype="string",
        chunksize=CHUNK_SIZE,
        keep_default_na=False,
        low_memory=False,
    )

    for chunk_index, chunk in enumerate(reader):
        chunk = chunk.copy()

        # 원본 파일과 원본 행을 다시 찾기 위한 추적 정보다.
        chunk.insert(0, "source_file", str(relative_path))
        chunk.insert(
            1,
            "source_row",
            range(
                file_row_count,
                file_row_count + len(chunk),
            ),
        )

        # Label 문자열의 앞뒤 공백만 정리한다.
        # Label을 다른 값으로 변환하지 않는다.
        chunk["Label"] = chunk["Label"].str.strip()

        chunk_label_counts = Counter(
            value
            for value in chunk["Label"]
            if value != ""
        )

        file_label_counts.update(chunk_label_counts)
        global_label_counts.update(chunk_label_counts)

        output_name = (
            f"{source_id}"
            f"-part-{chunk_index:05d}.parquet"
        )
        output_path = PARQUET_DIR / output_name

        chunk.to_parquet(
            output_path,
            index=False,
            engine="pyarrow",
            compression="zstd",
        )

        file_row_count += len(chunk)
        global_row_count += len(chunk)

        print(
            f"  part {chunk_index:05d} | "
            f"{len(chunk):,}행 | "
            f"누적 {file_row_count:,}행"
        )

    manifest_rows.append(
        {
            "source_id": source_id,
            "source_file": str(relative_path),
            "source_size_bytes": csv_path.stat().st_size,
            "row_count": file_row_count,
            "present_column_count": len(present_columns),
            "missing_column_count": len(missing_columns),
            "present_columns": json.dumps(
                present_columns,
                ensure_ascii=False,
            ),
            "missing_columns": json.dumps(
                missing_columns,
                ensure_ascii=False,
            ),
            "label_counts": json.dumps(
                dict(file_label_counts),
                ensure_ascii=False,
            ),
        }
    )

    print(f"  파일 처리 완료: {file_row_count:,}행")
    print(f"  Label 분포: {dict(file_label_counts)}")

print()
print("전체 처리 완료")
print(f"전체 행 수: {global_row_count:,}")
print(f"전체 Label 분포: {dict(global_label_counts)}")

# ============================================================
# 5. 처리 결과 메타데이터 저장
# ============================================================

manifest_df = pd.DataFrame(manifest_rows)

manifest_path = METADATA_DIR / "manifest.csv"
manifest_df.to_csv(
    manifest_path,
    index=False,
)

label_counts_df = (
    pd.DataFrame(
        global_label_counts.items(),
        columns=["Label", "count"],
    )
    .sort_values("count", ascending=False)
)

label_counts_path = METADATA_DIR / "label_counts.csv"
label_counts_df.to_csv(
    label_counts_path,
    index=False,
)

schema_info = {
    "requested_columns": REQUESTED_COLUMNS,
    "present_columns": sorted(all_present_columns),
    "missing_columns_seen": sorted(all_missing_columns),
    "total_source_files": len(deauth_csv_files),
    "total_rows": global_row_count,
    "output_format": "parquet",
    "compression": "zstd",
    "notes": {
        "Label": "평가용 정답이며 규칙 엔진 입력으로 사용하지 않음",
        "frame.number": "원본 프레임 추적용",
        "source_file": "원본 CSV 추적용으로 추가",
        "source_row": "원본 CSV 내부 행 추적용으로 추가",
    },
}

schema_path = METADATA_DIR / "schema.json"

with schema_path.open("w", encoding="utf-8") as file:
    json.dump(
        schema_info,
        file,
        ensure_ascii=False,
        indent=2,
    )

print("저장 완료:")
print(f"- Parquet: {PARQUET_DIR}")
print(f"- Manifest: {manifest_path}")
print(f"- Label 분포: {label_counts_path}")
print(f"- Schema: {schema_path}")

print()
print(label_counts_df)


## 압축 및 다운로드
## kaggle에서 위 코드 실행 후 아래로 zip 후 저장하기

## import shutil

# shutil.make_archive(
#     "/kaggle/working/awid3_deauth_selected",
#     "zip",
#     "/kaggle/working",
#     "awid3_deauth_selected",
# )