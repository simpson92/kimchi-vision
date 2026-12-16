# ==================================================================
# 4단계: 갈변 Copy-Paste "본 생성" 36장
# ------------------------------------------------------------------
# - 방법은 05_cp_preview.py 와 같다 ([24][25]): 갈변 얼룩만 오려 seamlessClone 으로 배추 위에 붙인다.
# - [26] 결정 (하민 선택, 추천안 A):
#   · 250424_113017660157 조각은 뺀다 → 얼룩 찾기가 갈변이 아니라 "잎 가장자리 그림자"를 잡아서,
#     붙이면 잎이 찢긴 듯한 테두리가 생겼다 (preview_cp/sheet_cp_preview_03.jpg)
#   · 보이는지 기준은 그대로 50% (KEEP_RATIO 0.5), 번짐 기준 1.5배. 옅은 것은 팀 교차검수에서 거른다.
# - 바탕 사진 한 장은 한 번만 쓴다 (36장 = 서로 다른 바탕 36장). 세션을 골고루 섞는다.
# - 결과: aug_v2/aug/images · labels 에 aug_browning_cp_*.jpg / .txt (원래 라벨 + 붙인 갈변 박스)
#         aug_manifest_v2.csv 에 36줄 추가 (method = cp, qa_status = PENDING)
#         preview/sheet_browning_cp_NN.jpg (붙이기 전 | 붙인 후 | 바뀐 영역)
# - 두 번 실행되지 않도록 안전장치: aug_browning_cp_* 가 이미 있으면 멈춘다.
# 실행: ~/exe_01/.venv/bin/python /mnt/c/Users/user1/Documents/kimchi_data/aug_v2/scripts/06_cp_generate.py
# ==================================================================

import os
import random
import sys
from datetime import date
from pathlib import Path
import cv2
import numpy as np
import pandas as pd

# ---------- 1. 경로와 설정 ----------
BASE = Path(os.environ.get("KIMCHI_BASE", "/mnt/c/Users/user1/Documents/kimchi_data"))
SRC_IMG = BASE / "aug_v2" / "train_real" / "images"
SRC_LBL = BASE / "aug_v2" / "train_real" / "labels"
LIST_CSV = BASE / "data_v3" / "train_real_v3.csv"
OUT_IMG = BASE / "aug_v2" / "aug" / "images"
OUT_LBL = BASE / "aug_v2" / "aug" / "labels"
MANIFEST = BASE / "aug_v2" / "aug_manifest_v2.csv"
OUT = BASE / "aug_v2" / "preview"                     # 모아보기 저장 위치 (save_sheets 가 씀)

SEED = 77
SCRIPT_VERSION = "06_cp_generate v1"
N_TARGET = 36                                         # 확정 배분 (기획서 3.1.2)
PASTE_PER_IMAGE = (1, 3)
MAX_USES = 4
SCALE_RANGE = (0.8, 1.2)
MAX_PLASTIC = 2
BROWNING = 5
DARK_THRESHOLD = 15
KIMCHI_H = (15, 50)
KIMCHI_S_MIN = 70                                     # [25] G11 트레이 때문에 35 → 70
KIMCHI_RATIO = 0.85
SMALL = 4
KEEP_RATIO = 0.5                                      # [26] 그대로
KEEP_MAX = 1.5
TRIES = 6
EXCLUDE_SRC = {"250411_133144794149.jpg",             # [22] 아주 옅은 갈변
               "250424_113017660157.jpg"}             # [26] 잎 가장자리 그림자를 잡는 조각
LABEL_CHECK = {"250411_133415890554.jpg", "250424_112139655659.jpg", "250411_134156935624.jpg"}   # 결정 10
CLASS_COLS = {"leaf_paper": 0, "plastic_stone_metal": 1, "branch": 2, "insect": 3,
              "rubber_glove_unused": 4, "disease_browning": 5, "green_onion_pepper": 6}

# 05 스크립트를 불러오면 미리보기가 다시 돌므로, 도구 함수 부분만 글자로 읽어 와서 쓴다 (04 와 같은 방법)
src = (Path(__file__).parent / "05_cp_preview.py").read_text(encoding="utf-8")
exec(src[src.index("# ---------- 2. 도구 함수"):src.index("# ---------- 3. 재료")])

random.seed(SEED)
np.random.seed(SEED)

# ---------- 2. 안전장치 ----------
OUT_IMG.mkdir(parents=True, exist_ok=True)
OUT_LBL.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
if list(OUT_IMG.glob("aug_browning_cp_*.jpg")):
    sys.exit("이미 Copy-Paste 결과가 있어요. 두 번 실행하지 않도록 멈췄어요. (다시 만들려면 먼저 상의해 주세요)")


def class_counts(lines):
    counts = {col: 0 for col in CLASS_COLS}
    rev = {v: k for k, v in CLASS_COLS.items()}
    for line in lines:
        if line.strip():
            counts[rev[int(line.split()[0])]] += 1
    return counts


# ---------- 3. 재료(갈변 조각)와 바탕 ----------
listed = pd.read_csv(LIST_CSV, encoding="utf-8-sig")
groups_of = dict(listed[["file_name", "capture_group"]].values)

pieces = []
for name in listed.loc[listed["disease_browning"] > 0, "file_name"]:
    if name in EXCLUDE_SRC or name in LABEL_CHECK:
        continue
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    for n, (c, *box) in enumerate(read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)):
        if c != BROWNING:
            continue
        piece, mask, boxmask, spot_px = cut_piece(img, box)
        if (mask > 0).sum() < 100:
            continue
        pieces.append({"id": f"{name}#{n}", "src": name, "piece": piece, "mask": mask,
                       "boxmask": boxmask, "spot_px": spot_px, "uses": 0})
print(f"갈변 조각: {len(pieces)}개 (최대 {len(pieces) * MAX_USES}번)")

bg = listed[listed["plastic_stone_metal"] <= MAX_PLASTIC]
by_group = {}
for n, g in bg[["file_name", "capture_group"]].values:
    by_group.setdefault(g, []).append(n)
for g in by_group:
    random.shuffle(by_group[g])
bg_names = []
while any(by_group.values()):
    for g in sorted(by_group):
        if by_group[g]:
            bg_names.append(by_group[g].pop())
print(f"바탕 후보: {len(bg_names)}장")

# ---------- 4. 생성 ----------
rows, cells = [], []
made, n_retry = 0, 0
for name in bg_names:
    if made >= N_TARGET:
        break
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    lbl_lines = [l for l in (SRC_LBL / (Path(name).stem + ".txt")).read_text().splitlines() if l.strip()]
    labels = read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)
    kmap = kimchi_map(img)
    blocked = [tuple(b[1:]) for b in labels]
    result, pasted = img.copy(), []
    # 조각 재고 관리: 조각 12개 × 최대 4번 = 48번뿐이라, 앞에서 2~3개씩 쓰면 36장을 못 채운다
    #  → 남은 재고가 "남은 장수 × 2" 보다 적으면 한 장에 1개만 붙인다
    stock = sum(MAX_USES - p["uses"] for p in pieces)
    left = N_TARGET - made
    want = 1 if stock < left * 2 else random.randint(PASTE_PER_IMAGE[0], min(PASTE_PER_IMAGE[1], stock // left))
    cands = sorted([p for p in pieces if p["src"] != name and p["uses"] < MAX_USES],
                   key=lambda p: (p["uses"], random.random()))
    for p in cands:
        if len(pasted) >= want:
            break
        k, flip, scale = random.randint(0, 3), random.random() < 0.5, round(random.uniform(*SCALE_RANGE), 2)
        piece, mask, boxmask = transform(p["piece"], p["mask"], p["boxmask"], k, flip, scale)
        need = p["spot_px"] * scale * scale * KEEP_RATIO
        for _ in range(TRIES):
            spot = find_spot(kmap, w, h, piece.shape[1], piece.shape[0], blocked)
            if spot is None:
                break
            trial, box = paste(result, piece, mask, boxmask, spot)
            gain = int(spot_mask_in_box(cv2.cvtColor(trial, cv2.COLOR_BGR2GRAY), box).sum()) - \
                   int(spot_mask_in_box(cv2.cvtColor(result, cv2.COLOR_BGR2GRAY), box).sum())
            if need <= gain <= need / KEEP_RATIO * KEEP_MAX:
                pasted.append({"piece": p["id"], "rot": k * 90, "flip": flip, "scale": scale, "box": box,
                               "before": result, "keep": round(gain / max(p["spot_px"] * scale * scale, 1), 2)})
                result = trial
                blocked.append(box)
                p["uses"] += 1
                break
            n_retry += 1
    if not pasted:
        print(f"  {name}: 붙일 자리를 못 찾아 건너뜀")
        continue
    made += 1
    stem, sess = Path(name).stem, groups_of[name]
    aug_name = f"aug_browning_cp_{stem}_{made:02d}"            # 기획서 4.2 이름 규칙
    # 라벨: 원래 줄 + 붙인 갈변 박스 (YOLO 형식: 클래스 cx cy w h, 0~1 비율)
    new_lines = list(lbl_lines)
    for pp in pasted:
        x1, y1, x2, y2 = pp["box"]
        new_lines.append(f"{BROWNING} {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}")
    cv2.imwrite(str(OUT_IMG / f"{aug_name}.jpg"), result, [cv2.IMWRITE_JPEG_QUALITY, 95])
    (OUT_LBL / f"{aug_name}.txt").write_text("\n".join(new_lines) + "\n")

    counts = class_counts(new_lines)
    params = [{"src": pp["piece"], "rot": pp["rot"], "flip": pp["flip"], "scale": pp["scale"], "keep": pp["keep"]}
              for pp in pasted]
    rows.append({"aug_file": f"{aug_name}.jpg", "source_file": name, "source_group": sess,
                 "paste_sources": ";".join(pp["piece"] for pp in pasted), "target_class": "disease_browning",
                 "method": "cp", "params": str(params), "mask_px": "",
                 "n_bbox": sum(counts.values()), **counts,
                 "qa_status": "PENDING", "qa_by": "", "qa_note": "",
                 "seed": SEED, "created_at": str(date.today()), "script_version": SCRIPT_VERSION})
    for j, pp in enumerate(pasted, 1):
        diff = cv2.absdiff(result, pp["before"]).max(axis=2)
        diff = cv2.cvtColor(np.clip(diff.astype(np.int16) * 6, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        title = f"cp_{made:02d} {stem} [{sess}] {j}/{len(pasted)} <- {pp['piece'][:19]} r{pp['rot']}{' f' if pp['flip'] else ''} x{pp['scale']} keep{pp['keep']}"
        cells.append(make_cell([zoom(pp["before"], pp["box"]), zoom(result, pp["box"], draw=True),
                                zoom(diff, pp["box"])], title))
    print(f"  {aug_name} [{sess}] {len(pasted)}개")

# ---------- 5. 모아보기 · 기록표 · 검증 ----------
sheets = save_sheets(cells, "sheet_browning_cp")
old = pd.read_csv(MANIFEST, encoding="utf-8-sig") if MANIFEST.exists() else pd.DataFrame()
new = pd.DataFrame(rows)
pd.concat([old, new], ignore_index=True).to_csv(MANIFEST, index=False, encoding="utf-8-sig")

n_img = len(list(OUT_IMG.glob("aug_browning_cp_*.jpg")))
n_lbl = len(list(OUT_LBL.glob("aug_browning_cp_*.txt")))
n_paste = sum(len(eval(r["params"])) for r in rows)
print(f"\n생성: 사진 {n_img} / 라벨 {n_lbl} (목표 {N_TARGET}) · 붙인 갈변 {n_paste}개 · 다시 시도 {n_retry}번")
print("세션별:", new["source_group"].value_counts().to_dict() if len(new) else {})
print("조각별 사용:", {p["id"][:19]: p["uses"] for p in pieces})
print("조각 최대 사용:", max(p["uses"] for p in pieces), f"번 (한도 {MAX_USES})")
print("모아보기:", sheets)
ok = n_img == n_lbl == N_TARGET and max(p["uses"] for p in pieces) <= MAX_USES and new["source_file"].is_unique
print("결과:", "모두 통과 ✅" if ok else "확인 필요 ❌")
