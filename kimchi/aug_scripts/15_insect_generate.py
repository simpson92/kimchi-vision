# ==================================================================
# 8단계: 벌레 Copy-Paste "본 생성" 15장
# ------------------------------------------------------------------
# - 방법은 14_insect_preview.py 와 같다 ([37]): GrabCut + "바탕보다 어두움" 누끼(다리 사이 틈은 안 메움) →
#   90도 회전 · 뒤집기 · 크기 0.7~1.3 → 가장자리 1픽셀 흐리게(feathering) 붙이기.
#   조각은 14 에서 눈으로 고른 11개(개미 3 · 파리 5 · 거미 1 · 기타 2).
# - 한 장에 1~3개, 조각 최대 4번. 재고(11 × 4 = 44번)가 "남은 장수 × 2" 보다 적으면 한 장에 1개만.
# - 바탕은 한 장에 한 번만 (50장 중 15장), 세션을 섞는다. 조각이 나온 사진에는 그 조각을 안 붙인다.
# - 결과: aug_v2/aug/images · labels 에 aug_insect_cp_*.jpg / .txt (원래 라벨 + 붙인 벌레 박스, 클래스 3)
#         aug_manifest_v2.csv 에 15줄 추가 (target_class = insect, method = cp, PENDING)
#         preview/sheet_insect_cp_NN.jpg
# - 두 번 실행 방지: aug_insect_cp_* 가 이미 있으면 멈춘다.
# 실행: ~/exe_01/.venv/bin/python /mnt/c/Users/user1/Documents/kimchi_data/aug_v2/scripts/15_insect_generate.py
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
OUT = BASE / "aug_v2" / "preview"

SEED = 15
SCRIPT_VERSION = "15_insect_generate v1"
N_TARGET = 15                                         # [17] 확정 배분
PASTE_PER_IMAGE = (1, 3)
MAX_USES = 4
SCALE_RANGE = (0.7, 1.3)
MAX_PLASTIC = 2
INSECT = 3
GC_ITER = 5
DARK = 35
SMALL_HOLE = 0.01
GREEN_H, GREEN_S = 33, 60
FEATHER = 1.0
INNER = (0.05, 0.08)
SMALL = 4
CLASS_COLS = {"leaf_paper": 0, "plastic_stone_metal": 1, "branch": 2, "insect": 3,
              "rubber_glove_unused": 4, "disease_browning": 5, "green_onion_pepper": 6}

# 14 의 도구 함수와 고른 조각 목록만 가져온다 (14 를 통째로 불러오면 미리보기가 다시 돈다)
src = (Path(__file__).parent / "14_insect_preview.py").read_text(encoding="utf-8")
exec(src[src.index("# ---------- 2. 도구 함수"):src.index("# ---------- 3. 재료 오리기")])
exec(src[src.index("USE_PIECES = {"):src.index("random.seed(SEED)")])   # USE_PIECES 만
random.seed(SEED)
np.random.seed(SEED)

OUT_IMG.mkdir(parents=True, exist_ok=True)
OUT_LBL.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
if list(OUT_IMG.glob("aug_insect_cp_*.jpg")):
    sys.exit("이미 벌레 결과가 있어요. 두 번 실행하지 않도록 멈췄어요.")


def class_counts(lines):
    counts = {col: 0 for col in CLASS_COLS}
    rev = {v: k for k, v in CLASS_COLS.items()}
    for line in lines:
        if line.strip():
            counts[rev[int(line.split()[0])]] += 1
    return counts


# ---------- 2. 재료 · 바탕 ----------
listed = pd.read_csv(LIST_CSV, encoding="utf-8-sig")
groups_of = dict(listed[["file_name", "capture_group"]].values)
pieces = []
for pid, kind_ko in USE_PIECES.items():
    name, n = pid.split("#")
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    c, *box = read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)[int(n)]
    if c != INSECT:                                               # 라벨 순서가 바뀌었으면 바로 알려줌
        sys.exit(f"{pid} 가 벌레(클래스 3) 박스가 아니에요. 라벨 파일을 확인해 주세요.")
    piece, mask, fill, _ = cut_out(img, box)
    kind = {"개미": "ant", "파리": "fly", "거미": "spider", "기타": "other"}[kind_ko]   # 그림 제목에는 한글이 안 나와서 영어로
    pieces.append({"id": pid, "src": name, "kind": kind, "piece": piece, "mask": mask, "uses": 0})
print(f"벌레 조각: {len(pieces)}개 (최대 {len(pieces) * MAX_USES}번)")


def pick_order(bg_name):
    """붙일 후보 순서: 덜 쓴 조각부터. 바탕과 같은 사진에서 나온 조각은 뺀다."""
    ok = [p for p in pieces if p["uses"] < MAX_USES and p["src"] != bg_name]
    return sorted(ok, key=lambda p: (p["uses"], random.random()))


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

# ---------- 3. 생성 ----------
rows, cells, made = [], [], 0
for name in bg_names:
    if made >= N_TARGET:
        break
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    lbl_lines = [l for l in (SRC_LBL / (Path(name).stem + ".txt")).read_text().splitlines() if l.strip()]
    blocked = [tuple(b[1:]) for b in read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)]
    stock = sum(MAX_USES - p["uses"] for p in pieces)
    left = N_TARGET - made
    want = 1 if stock < left * 2 else random.randint(PASTE_PER_IMAGE[0], min(PASTE_PER_IMAGE[1], stock // left))
    result, pasted = img.copy(), []
    for p in pick_order(name):
        if len(pasted) >= want:
            break
        k, flip, scale = random.randint(0, 3), random.random() < 0.5, round(random.uniform(*SCALE_RANGE), 2)
        piece, mask = transform(p["piece"], p["mask"], k, flip, scale)
        place = find_place(w, h, piece.shape[1], piece.shape[0], blocked)
        if place is None:
            continue
        x1, y1 = place
        before = result
        result = feather_paste(result, piece, mask, x1, y1)
        box = (x1, y1, x1 + piece.shape[1], y1 + piece.shape[0])
        blocked.append(box)
        p["uses"] += 1
        pasted.append({"piece": p["id"], "kind": p["kind"], "rot": k * 90, "flip": flip, "scale": scale, "box": box, "before": before})
    if not pasted:
        print(f"  {name}: 붙일 자리를 못 찾아 건너뜀")
        continue
    made += 1
    stem, sess = Path(name).stem, groups_of[name]
    aug_name = f"aug_insect_cp_{stem}_{made:02d}"                # 기획서 4.2 이름 규칙
    new_lines = list(lbl_lines)
    for pp in pasted:
        bx1, by1, bx2, by2 = pp["box"]
        new_lines.append(f"{INSECT} {(bx1 + bx2) / 2 / w:.6f} {(by1 + by2) / 2 / h:.6f} {(bx2 - bx1) / w:.6f} {(by2 - by1) / h:.6f}")
    cv2.imwrite(str(OUT_IMG / f"{aug_name}.jpg"), result, [cv2.IMWRITE_JPEG_QUALITY, 95])
    (OUT_LBL / f"{aug_name}.txt").write_text("\n".join(new_lines) + "\n")
    counts = class_counts(new_lines)
    params = [{"src": pp["piece"], "kind": pp["kind"], "rot": pp["rot"], "flip": pp["flip"], "scale": pp["scale"]} for pp in pasted]
    rows.append({"aug_file": f"{aug_name}.jpg", "source_file": name, "source_group": sess,
                 "paste_sources": ";".join(pp["piece"] for pp in pasted), "target_class": "insect",
                 "method": "cp", "params": str(params), "mask_px": "",
                 "n_bbox": sum(counts.values()), **counts,
                 "qa_status": "PENDING", "qa_by": "", "qa_note": "",
                 "seed": SEED, "created_at": str(date.today()), "script_version": SCRIPT_VERSION})
    for j, pp in enumerate(pasted, 1):
        diff = cv2.absdiff(result, pp["before"]).max(axis=2)
        diff = cv2.cvtColor(np.clip(diff.astype(np.int16) * 3, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        title = f"in_{made:02d} {stem} [{sess}] {j}/{len(pasted)} <- {pp['kind']} {pp['piece'].replace('.jpg', '')[7:]} r{pp['rot']}{' f' if pp['flip'] else ''} x{pp['scale']}"
        cells.append(make_cell([zoom(pp["before"], pp["box"]), zoom(result, pp["box"], draw=True),
                                zoom(diff, pp["box"])], title))
    print(f"  {aug_name} [{sess}] {len(pasted)}개")

# ---------- 4. 모아보기 · 기록표 · 검증 ----------
sheets = save_sheets(cells, "sheet_insect_cp")
old = pd.read_csv(MANIFEST, encoding="utf-8-sig")
new = pd.DataFrame(rows)
man = pd.concat([old, new], ignore_index=True)
man.to_csv(MANIFEST, index=False, encoding="utf-8-sig")

n_img = len(list(OUT_IMG.glob("aug_insect_cp_*.jpg")))
n_lbl = len(list(OUT_LBL.glob("aug_insect_cp_*.txt")))
n_paste = sum(len(r["paste_sources"].split(";")) for r in rows)
kind_of = {p["id"]: p["kind"] for p in pieces}
kind_counts = pd.Series([kind_of[s] for r in rows for s in r["paste_sources"].split(";")]).value_counts().to_dict()
live = man[man["qa_status"] != "REJECT"]
print(f"\n생성: 사진 {n_img} / 라벨 {n_lbl} (목표 {N_TARGET}) · 붙인 벌레 {n_paste}개 {kind_counts}")
print("세션별:", new["source_group"].value_counts().to_dict())
print("조각 최대 사용:", max(p["uses"] for p in pieces), f"번 (한도 {MAX_USES})")
print("살아 있는 증강 전체:", live.groupby("target_class").size().to_dict(), "=", len(live), "장")
print("모아보기:", sheets)
ok = n_img == n_lbl == N_TARGET and max(p["uses"] for p in pieces) <= MAX_USES and new["source_file"].is_unique
print("결과:", "모두 통과 ✅" if ok else "확인 필요 ❌")
