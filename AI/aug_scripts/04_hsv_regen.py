# ==================================================================
# 3-1단계: 갈변 HSV 탈락 후보 8장 다시 만들기 (규칙 수정판)
# ------------------------------------------------------------------
# - 근거: [21] Claude 1차 확인 (reports/hsv_qa_claude_1st.csv) → [22] 규칙 수정 결정
#   · V 를 밝게(×1.10 이상) 하면 얼룩이 옅어져 정상처럼 보임 → V 밝게는 ×1.05~1.10 까지만
#   · H 를 + 방향으로 크게(+4) 돌리면 녹색 · 청록 빛 → + 방향은 +2 까지만 (− 방향은 그대로 −2~−4)
#   · 아주 옅은 갈변 250411_133144794149 는 변화가 안 보여서 재료에서 뺀다
#   · S 는 문제가 없어서 범위 그대로
# - 탈락 후보 8장은 지우지 않고 aug_v2/aug_rejected/ 로 옮긴다 (실패도 기록)
# - 기록표: 탈락 줄은 qa_status = REJECT (qa_by = Claude 1차), 새 줄은 PENDING 으로 추가
# - 새 사진은 같은 그룹 안에서 아직 안 쓴 원본으로 만든다 (그룹 안 원본 중복 0 유지)
# 실행: ~/exe_01/.venv/bin/python /mnt/c/Users/user1/Documents/kimchi_data/aug_v2/scripts/04_hsv_regen.py
# ==================================================================

import random
import shutil
import sys
from datetime import date
from pathlib import Path
import cv2
import numpy as np
import pandas as pd

BASE = Path("/mnt/c/Users/user1/Documents/kimchi_data")

# 03 스크립트를 "불러오기만" 하면 37장 생성이 다시 돌아가므로, 필요한 함수만 글자로 읽어 와서 쓴다
src = (BASE / "aug_v2" / "scripts" / "03_hsv_generate.py").read_text(encoding="utf-8")
func_part = src[src.index("# ---------- 2. 도구 함수"):src.index("# ---------- 3. 재료 고르기")]
SRC_IMG = BASE / "aug_v2" / "train_real" / "images"
SRC_LBL = BASE / "aug_v2" / "train_real" / "labels"
AUG_IMG = BASE / "aug_v2" / "aug" / "images"
AUG_LBL = BASE / "aug_v2" / "aug" / "labels"
REJ_DIR = BASE / "aug_v2" / "aug_rejected"            # 탈락 사진 보관 (지우지 않음)
MANIFEST = BASE / "aug_v2" / "aug_manifest_v2.csv"
QA_1ST = BASE / "aug_v2" / "reports" / "hsv_qa_claude_1st.csv"
LIST_CSV = BASE / "data_v3" / "train_real_v3.csv"
PREVIEW = BASE / "aug_v2" / "preview"

SEED = 4242                                            # 재생성용 seed (03 의 42 와 구분, 기록표에 남김)
SCRIPT_VERSION = "04_hsv_regen v1"
BROWNING = 5
DARK_THRESHOLD = 15
H_SHIFTS = [-4, -3, -2, 2]                             # [22] + 방향은 +2 까지만
SCALE_LOW, SCALE_HIGH = (0.80, 0.90), (1.10, 1.20)     # S 는 그대로
V_SCALE_HIGH = (1.05, 1.10)                            # [22] V 밝게는 ×1.10 까지만
EXCLUDE = {"250411_133144794149.jpg"}                  # [22] 아주 옅은 갈변: 재료에서 제외
CLASS_COLS = {"leaf_paper": 0, "plastic_stone_metal": 1, "branch": 2, "insect": 3,
              "rubber_glove_unused": 4, "disease_browning": 5, "green_onion_pepper": 6}

exec(func_part)                                        # odd · read_boxes · spot_mask · crop_zoom · make_cell · class_counts 가져오기
random.seed(SEED)
np.random.seed(SEED)


def apply_hsv_v2(img, mask, group):
    """수정된 범위로 손잡이 하나만 돌린다."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)
    if group == "H":
        val = random.choice(H_SHIFTS)
        hsv[..., 0] = (hsv[..., 0] + val) % 180
        param = {"dh": val}
    else:
        high = SCALE_HIGH if group == "S" else V_SCALE_HIGH
        lo, hi = random.choice([SCALE_LOW, high])
        val = round(random.uniform(lo, hi), 2)
        ch = 1 if group == "S" else 2
        hsv[..., ch] = np.clip(hsv[..., ch] * val, 0, 255)
        param = {"ds" if group == "S" else "dv": val}
    changed = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
    return (img * (1 - mask) + changed * mask).astype(np.uint8), param


# ---------- 1. 탈락 후보 읽기 ----------
# 빈 칸(qa_by 등)이 숫자 칸으로 읽히지 않게 글자(str)로 읽고, 빈 값은 "" 로 채운다
man = pd.read_csv(MANIFEST, encoding="utf-8-sig", dtype={"qa_by": str, "qa_note": str, "paste_sources": str})
man[["qa_by", "qa_note", "paste_sources"]] = man[["qa_by", "qa_note", "paste_sources"]].fillna("")
# 안전장치: 이미 한 번 실행했으면(탈락 표시가 있으면) 멈춘다. 두 번 돌리면 8장이 또 만들어지기 때문
if (man["qa_by"] == "Claude 1차").any():
    sys.exit("이미 다시 만들기를 실행했어요. 다시 돌리지 않아요 (기록표에 Claude 1차 REJECT 가 있음).")
qa = pd.read_csv(QA_1ST, encoding="utf-8-sig")
bad = qa[qa["claude_1st"].isin(["REJECT 후보", "주의"])]
print(f"다시 만들 대상: {len(bad)}장")

# ---------- 2. 탈락 사진 옮기기 + 기록표 표시 ----------
(REJ_DIR / "images").mkdir(parents=True, exist_ok=True)
(REJ_DIR / "labels").mkdir(parents=True, exist_ok=True)
for _, r in bad.iterrows():
    stem = r["aug_file"][:-4]
    for folder, ext, dst in [(AUG_IMG, ".jpg", REJ_DIR / "images"), (AUG_LBL, ".txt", REJ_DIR / "labels")]:
        if (folder / f"{stem}{ext}").exists():
            shutil.move(str(folder / f"{stem}{ext}"), str(dst / f"{stem}{ext}"))
    i = man.index[man["aug_file"] == r["aug_file"]]
    man.loc[i, ["qa_status", "qa_by", "qa_note"]] = ["REJECT", "Claude 1차", r["note"]]
    print(f"  옮김: {stem}  ({r['note']})")

# ---------- 3. 재료 준비 ----------
groups_of = dict(pd.read_csv(LIST_CSV, encoding="utf-8-sig")[["file_name", "capture_group"]].values)
sources = {}
for lbl in sorted(SRC_LBL.glob("*.txt")):
    name = lbl.stem + ".jpg"
    if name in EXCLUDE or not any(l.split() and int(l.split()[0]) == BROWNING for l in lbl.read_text().splitlines()):
        continue
    sources[name] = groups_of[name]

# ---------- 4. 그룹별로 다시 만들기 ----------
need = bad["method"].value_counts().to_dict()          # 예: {"H": 4, "V": 3, "S": 1}
alive = man[man["qa_status"] != "REJECT"]
rows, cells = [], []
for group, n in need.items():
    used = set(alive.loc[alive["method"] == group, "source_file"])      # 이 그룹에 이미 남아 있는 원본
    cand = [s for s in sources if s not in used]
    random.shuffle(cand)
    cand.sort(key=lambda s: sources[s] == "G11")      # G11 이 아닌 세션을 먼저 (세션 섞기)
    assert len(cand) >= n, f"{group} 그룹 재료 부족: 필요 {n}, 후보 {len(cand)}"
    last = man.loc[man["method"] == group, "aug_file"].str.extract(r"_(\d+)\.jpg$")[0].astype(int).max()
    for k, name in enumerate(cand[:n], 1):
        img = cv2.imread(str(SRC_IMG / name))
        h, w = img.shape[:2]
        stem = Path(name).stem
        boxes = read_boxes(SRC_LBL / f"{stem}.txt", w, h)
        mask = spot_mask(img, boxes)
        result, param = apply_hsv_v2(img, mask, group)
        aug_name = f"aug_browning_{group}_{stem}_{last + k:02d}"         # 번호는 이어서 (이름 겹침 방지)
        cv2.imwrite(str(AUG_IMG / f"{aug_name}.jpg"), result, [cv2.IMWRITE_JPEG_QUALITY, 95])
        shutil.copy2(SRC_LBL / f"{stem}.txt", AUG_LBL / f"{aug_name}.txt")
        counts = class_counts(SRC_LBL / f"{stem}.txt")
        rows.append({"aug_file": f"{aug_name}.jpg", "source_file": name, "source_group": sources[name],
                     "paste_sources": "", "target_class": "disease_browning", "method": group,
                     "params": str(param), "mask_px": int((mask > 0.5).sum()),
                     "n_bbox": sum(counts.values()), **counts,
                     "qa_status": "PENDING", "qa_by": "", "qa_note": "",
                     "seed": SEED, "created_at": str(date.today()), "script_version": SCRIPT_VERSION})
        v = list(param.values())[0]
        change = f"dh{v:+d}" if group == "H" else f"x{v:.2f}"
        mask_vis = cv2.cvtColor((mask[..., 0] * 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        cells.append(make_cell([crop_zoom(img, boxes[0], draw=True), crop_zoom(result, boxes[0]),
                                crop_zoom(mask_vis, boxes[0])], f"{aug_name} [{sources[name]}] {change}"))
        print(f"  새로 만듦: {aug_name} [{sources[name]}] {change}")

# ---------- 5. 모아보기 + 기록표 저장 + 검증 ----------
while len(cells) % 2:
    cells.append(np.full_like(cells[0], 255))
sheet = cv2.vconcat([cv2.hconcat(cells[i:i + 2]) for i in range(0, len(cells), 2)])
cv2.imwrite(str(PREVIEW / "sheet_browning_regen_01.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
print("모아보기 저장: sheet_browning_regen_01.jpg")

man = pd.concat([man, pd.DataFrame(rows)], ignore_index=True)
man.to_csv(MANIFEST, index=False, encoding="utf-8-sig")

alive = man[man["qa_status"] != "REJECT"]
n_img = len(list(AUG_IMG.glob("aug_browning_*.jpg")))
n_lbl = len(list(AUG_LBL.glob("aug_browning_*.txt")))
dup = alive.groupby("method")["source_file"].apply(lambda s: s.duplicated().sum()).sum()
print(f"\n살아 있는 증강: 사진 {n_img} / 라벨 {n_lbl} / 기록표 {len(alive)} (목표 37)")
print("그룹별:", alive["method"].value_counts().to_dict(), "· 탈락 보관:", int((man['qa_status'] == 'REJECT').sum()), "장")
print("그룹 안 원본 중복:", int(dup), "· 옅은 갈변 사용:", int(alive['source_file'].isin(EXCLUDE).sum()))
ok = n_img == n_lbl == len(alive) == 37 and dup == 0 and not alive["source_file"].isin(EXCLUDE).any()
print("결과:", "모두 통과 ✅" if ok else "확인 필요 ❌")
