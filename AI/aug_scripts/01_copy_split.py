# ==================================================================
# 1단계: 학습용 실제 80장 · Final Test 70장 · (비교 실험용) 기존 Train 600장 골라 복사하기
# - [15] 결정: Bridge G07 76장은 후속 프로젝트용 보존분으로 남긴다 → 복사하지 않고, 다른 묶음과 겹치지 않는지만 검사한다.
# ------------------------------------------------------------------
# - 원본 final/ 은 "읽기만" 한다. 절대 바꾸거나 지우지 않는다.
# - CSV(목록표)에 적힌 파일 이름만 골라 aug_v2/ 아래로 "복사"한다.
# - 복사 후 세 가지를 검증하고, 결과를 reports/step1_copy_check.csv 로 남긴다.
#   (1) 장수: 80장 · 70장 · 600장이 사진·라벨 모두 맞는지
#   (2) 겹침: 네 묶음(보존분 포함)끼리 같은 사진이 없는지 (Final Test 가 학습에 섞이면 시험 부정)
#   (3) 박스 수: 라벨 파일 속 클래스별 박스 수가 CSV에 적힌 숫자와 같은지 (80 · 70만, 600은 CSV에 박스 수가 없음)
# - Train 600 은 강사님 지시에 따른 비교 실험용이다 (A: 600 미사용 / B: 600 사용, 학습은 따로 2번).
# 실행: ~/exe_01/.venv/bin/python /mnt/c/Users/user1/Documents/kimchi_data/aug_v2/scripts/01_copy_split.py
# ==================================================================

import shutil                      # 파일 복사 도구
from pathlib import Path           # 경로를 "/" 로 이어 붙일 수 있게 해 주는 도구
import pandas as pd                # CSV(엑셀 같은 표) 읽기 도구

# ---------- 1. 경로 정하기 ----------
BASE = Path("/mnt/c/Users/user1/Documents/kimchi_data")   # 윈도우 문서\kimchi_data 를 WSL 에서 본 경로
SRC_IMG = BASE / "final" / "images"                       # 원본 사진 900장
SRC_LBL = BASE / "final" / "labels"                       # 원본 라벨 900개
CSV_DIR = BASE                                            # 목록표 폴더(data_v2, data_v3)의 부모 폴더
V1_CSV = BASE / "data_v1" / "kimchi_v1_split.csv"         # 예전 분할표 (role 열: train 600 · val 74 · test 80 · bridge 146)
OUT = BASE / "aug_v2"                                     # 이번 증강 작업의 결과를 모두 모을 곳 (깃 폴더 밖)

# 목록표 이름 → 복사해 넣을 폴더 이름
SPLITS = {
    "data_v3/train_real_v3.csv": "train_real",   # 학습용 실제 사진 80장 (예전 Test 80, [15]에서 156 → 80)
    "data_v2/final_test_v2.csv": "final_test",   # 마지막 시험용 70장 (증강 재료로 쓰면 안 됨)
}
RESERVE_CSV = BASE / "data_v3" / "bridge_reserve_v3.csv"  # 보존분 G07 76장: 복사하지 않음 (손대지 않는 사진)

# CSV 열 이름 → YOLO 클래스 번호 (configs/dataset.yaml 기준, 4번은 안 씀)
CLASS_COLS = {
    "leaf_paper": 0,
    "plastic_stone_metal": 1,
    "branch": 2,
    "insect": 3,
    "disease_browning": 5,
    "green_onion_pepper": 6,
}

report = []        # 검증 결과를 한 줄씩 모아 둘 목록
names_by_split = {}  # 겹침 검사용: 묶음별 파일 이름 모음

# ---------- 2. 묶음별 목록 준비 ----------
jobs = []
for csv_name, folder in SPLITS.items():
    # utf-8-sig: CSV 맨 앞에 숨은 표시(BOM)가 있어도 열 이름이 깨지지 않게 읽기
    jobs.append((folder, pd.read_csv(CSV_DIR / csv_name, encoding="utf-8-sig")))
v1 = pd.read_csv(V1_CSV, encoding="utf-8-sig")
jobs.append(("train_600", v1[v1["role"] == "train"]))    # 예전 분할표에서 role 이 train 인 줄만 고르기 → 600장

# ---------- 3. 묶음별로 복사 + 검증 ----------
for folder, df in jobs:

    dst_img = OUT / folder / "images"           # 복사될 사진 폴더
    dst_lbl = OUT / folder / "labels"           # 복사될 라벨 폴더
    dst_img.mkdir(parents=True, exist_ok=True)  # 폴더가 없으면 만들기 (있으면 그냥 넘어감)
    dst_lbl.mkdir(parents=True, exist_ok=True)

    missing = []                                # 원본에 없어서 복사 못 한 파일
    for name in df["file_name"]:
        img = SRC_IMG / name                        # 예: final/images/250411_104332904696.jpg
        lbl = SRC_LBL / (Path(name).stem + ".txt")  # 같은 이름의 라벨: .jpg → .txt
        if not img.exists() or not lbl.exists():
            missing.append(name)
            continue
        shutil.copy2(img, dst_img / img.name)   # copy2: 내용 + 수정 시각까지 그대로 복사
        shutil.copy2(lbl, dst_lbl / lbl.name)

    # (1) 장수 검사: 폴더 안 실제 파일 수를 센다
    n_img = len(list(dst_img.glob("*.jpg")))
    n_lbl = len(list(dst_lbl.glob("*.txt")))

    # (3) 박스 수 검사: 복사된 라벨을 한 줄씩 읽어 클래스 번호별로 센다
    counted = {cid: 0 for cid in CLASS_COLS.values()}
    for txt in dst_lbl.glob("*.txt"):
        for line in txt.read_text().splitlines():
            if line.strip():                     # 빈 줄은 건너뛰기
                cid = int(line.split()[0])       # YOLO 라벨 한 줄의 첫 숫자 = 클래스 번호
                counted[cid] = counted.get(cid, 0) + 1

    print(f"\n[{folder}] 목록 {len(df)}장 → 사진 {n_img} / 라벨 {n_lbl} / 누락 {len(missing)}")
    report.append({"split": folder, "check": "images", "expected": len(df), "actual": n_img})
    report.append({"split": folder, "check": "labels", "expected": len(df), "actual": n_lbl})
    report.append({"split": folder, "check": "missing", "expected": 0, "actual": len(missing)})
    for col, cid in CLASS_COLS.items():
        if col not in df.columns:                # Train 600 목록에는 박스 수 열이 없으니 건너뛰기
            continue
        expected = int(df[col].sum())            # CSV 에 적힌 클래스별 박스 수 합계
        print(f"  {cid} {col:<20} CSV {expected:>4} / 라벨 {counted[cid]:>4}")
        report.append({"split": folder, "check": f"bbox_{col}", "expected": expected, "actual": counted[cid]})

    names_by_split[folder] = set(df["file_name"])

# ---------- 4. (2) 겹침 검사 ----------
# 보존분은 이름 목록만 읽어서 검사에 넣는다 (사진은 복사하지 않음)
names_by_split["bridge_reserve"] = set(pd.read_csv(RESERVE_CSV, encoding="utf-8-sig")["file_name"])
print(f"\n[bridge_reserve] 보존분 {len(names_by_split['bridge_reserve'])}장 (복사 안 함)")
pairs = [("train_real", "final_test"), ("train_600", "final_test"), ("train_600", "train_real"),
         ("bridge_reserve", "train_real"), ("bridge_reserve", "final_test"), ("bridge_reserve", "train_600")]
for a, b in pairs:
    overlap = names_by_split[a] & names_by_split[b]     # & = 두 묶음에 모두 있는 이름
    print(f"[겹침] {a} ∩ {b} = {len(overlap)}장")
    report.append({"split": f"{a}&{b}", "check": "overlap", "expected": 0, "actual": len(overlap)})

# ---------- 5. 결과표 저장 ----------
rep = pd.DataFrame(report)
rep["ok"] = rep["expected"] == rep["actual"]     # 기대값과 실제값이 같으면 True
(OUT / "reports").mkdir(parents=True, exist_ok=True)
rep.to_csv(OUT / "reports" / "step1_copy_check.csv", index=False, encoding="utf-8-sig")

print("\n결과:", "모두 통과 ✅" if rep["ok"].all() else f"불일치 {(~rep['ok']).sum()}건 ❌ (reports/step1_copy_check.csv 확인)")
