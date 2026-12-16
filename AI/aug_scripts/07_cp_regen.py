# ==================================================================
# 4-1단계: 갈변 Copy-Paste 탈락 후보 6장 다시 만들기 (규칙 수정판)
# ------------------------------------------------------------------
# - 근거: [27] Claude 1차 확인 (reports/cp_qa_claude_1st.csv) → [28] 결정 (하민 선택, 추천안)
#   · 탈락 6장(cp_06 · 22 · 24 · 28 · 29 · 31)은 붙인 자리 옆에 진한 파 조각 · 그늘이 있었다.
#     seamlessClone 은 붙인 영역 색을 "테두리에 닿은 바탕 색"에서 이어 받기 때문에,
#     테두리에 어두운 물체가 닿으면 그 색이 안쪽으로 번져 그림자처럼 된다.
#   · 새 규칙: 붙일 자리(조각 크기 + 둘레 25%) 안에서 "그 자리 중간 밝기보다 40 이상 어두운 픽셀"이
#     5% 이상이면 피한다. 즉 주변보다 확 어두운 물체(파 조각 · 진한 잎 · 그늘)가 없는 평평한 자리에만 붙인다.
#     (36장 확인 결과: 탈락 후보는 이 값이 11~27%, 경계가 깨끗했던 것은 대부분 0~10%)
#     처음엔 "밝기 120 미만 3%" 규칙을 썼는데, 연한 초록 그늘(밝기 130~150)을 놓쳐서 번짐이 또 생겼다 → 바꿈
# - 탈락 6장은 지우지 않고 aug_v2/aug_rejected/ 로 옮긴다. 기록표: qa_status = REJECT (qa_by = Claude 1차)
# - 조각 사용 횟수는 "살아 있는" cp 사진만 센다 (탈락한 사진에 쓰인 몫은 돌려받음). 최대 4번 유지.
# - 바탕은 아직 cp 에 안 쓴 사진부터 쓴다. 한 장에 1개 (조각 재고가 적어서).
# - 번호는 이어서 37~42. 두 번 실행 방지 안전장치.
# 실행: ~/exe_01/.venv/bin/python /mnt/c/Users/user1/Documents/kimchi_data/aug_v2/scripts/07_cp_regen.py
# ==================================================================

import os
import random
import shutil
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
AUG_IMG = BASE / "aug_v2" / "aug" / "images"
AUG_LBL = BASE / "aug_v2" / "aug" / "labels"
REJ_DIR = BASE / "aug_v2" / "aug_rejected"
MANIFEST = BASE / "aug_v2" / "aug_manifest_v2.csv"
QA_1ST = BASE / "aug_v2" / "reports" / "cp_qa_claude_1st.csv"
OUT = BASE / "aug_v2" / "preview"

SEED = 7777                                           # 재생성용 seed (06 의 77 과 구분)
SCRIPT_VERSION = "07_cp_regen v1"
MAX_USES = 4
SCALE_RANGE = (0.8, 1.2)
MAX_PLASTIC = 2
BROWNING = 5
DARK_THRESHOLD = 15
KIMCHI_H = (15, 50)
KIMCHI_S_MIN = 70
KIMCHI_RATIO = 0.85
SMALL = 4
KEEP_RATIO = 0.5
KEEP_MAX = 1.5
TRIES = 6
DARK_DIFF = 40                                        # [28] 그 자리 중간 밝기보다 이만큼 어두우면 "어두운 물체"
DARK_MAX = 0.05                                       # [28] 붙일 자리의 5% 이상이 어두운 물체면 피한다
RING = 0.25                                           # 조각 둘레로 25% 더 넓혀서 검사 (테두리에 닿는 색을 보려고)
EXCLUDE_SRC = {"250411_133144794149.jpg", "250424_113017660157.jpg"}
LABEL_CHECK = {"250411_133415890554.jpg", "250424_112139655659.jpg", "250411_134156935624.jpg"}
CLASS_COLS = {"leaf_paper": 0, "plastic_stone_metal": 1, "branch": 2, "insect": 3,
              "rubber_glove_unused": 4, "disease_browning": 5, "green_onion_pepper": 6}

src = (Path(__file__).parent / "05_cp_preview.py").read_text(encoding="utf-8")
exec(src[src.index("# ---------- 2. 도구 함수"):src.index("# ---------- 3. 재료")])
random.seed(SEED)
np.random.seed(SEED)


def find_spot_v2(kmap, vfull, w, h, mw, mh, blocked):
    """05 의 자리 찾기 + [28] 새 규칙: 붙일 자리에 어두운 물체(파 조각 · 그늘)가 있으면 피한다."""
    margin = max(mw, mh) // 2
    ys, xs = np.nonzero(kmap)
    for _ in range(300):
        j = random.randrange(len(xs))
        cx, cy = xs[j] * SMALL + SMALL // 2, ys[j] * SMALL + SMALL // 2
        x1, y1 = cx - mw // 2 - margin, cy - mh // 2 - margin
        x2, y2 = x1 + mw + 2 * margin, y1 + mh + 2 * margin
        if x1 < 10 or y1 < 10 or x2 > w - 10 or y2 > h - 10:
            continue
        if any(not (x2 < b[0] or x1 > b[2] or y2 < b[1] or y1 > b[3]) for b in blocked):
            continue
        sub = kmap[y1 // SMALL:y2 // SMALL, x1 // SMALL:x2 // SMALL]
        if not (sub.size and sub.mean() >= KIMCHI_RATIO):
            continue
        r = int(max(mw, mh) * RING)
        reg = vfull[cy - mh // 2 - r:cy + mh // 2 + r, cx - mw // 2 - r:cx + mw // 2 + r].astype(np.int16)
        if (reg < np.median(reg) - DARK_DIFF).mean() >= DARK_MAX:
            continue                                              # 테두리에 어두운 물체가 닿을 수 있는 자리
        return cx, cy
    return None


def class_counts(lines):
    counts = {col: 0 for col in CLASS_COLS}
    rev = {v: k for k, v in CLASS_COLS.items()}
    for line in lines:
        if line.strip():
            counts[rev[int(line.split()[0])]] += 1
    return counts


# ---------- 2. 탈락 후보 옮기기 ----------
qa = pd.read_csv(QA_1ST, encoding="utf-8-sig")
rej = qa[qa["claude_1st"].str.startswith("REJECT")]
REJ_DIR.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
if list(REJ_DIR.glob("aug_browning_cp_*.jpg")):
    sys.exit("이미 다시 만들기를 실행했어요. 두 번 실행하지 않도록 멈췄어요.")
man = pd.read_csv(MANIFEST, encoding="utf-8-sig")
for _, r in rej.iterrows():
    stem = Path(r["aug_file"]).stem
    shutil.move(str(AUG_IMG / f"{stem}.jpg"), str(REJ_DIR / f"{stem}.jpg"))
    shutil.move(str(AUG_LBL / f"{stem}.txt"), str(REJ_DIR / f"{stem}.txt"))
    i = man.index[man["aug_file"] == r["aug_file"]]
    man.loc[i, ["qa_status", "qa_by", "qa_note"]] = ["REJECT", "Claude 1차", r["note"]]
print(f"탈락 후보 {len(rej)}장 → aug_rejected/ 로 옮김")

# ---------- 3. 조각 재고 · 바탕 ----------
live_cp = man[(man["method"] == "cp") & (man["qa_status"] != "REJECT")]
used = {}
for s in live_cp["paste_sources"]:
    for pid in s.split(";"):
        used[pid] = used.get(pid, 0) + 1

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
        pid = f"{name}#{n}"
        pieces.append({"id": pid, "src": name, "piece": piece, "mask": mask, "boxmask": boxmask,
                       "spot_px": spot_px, "uses": used.get(pid, 0)})
print("조각 재고:", sum(MAX_USES - p["uses"] for p in pieces), "번")

bg = listed[listed["plastic_stone_metal"] <= MAX_PLASTIC]
used_bg = set(man.loc[man["method"] == "cp", "source_file"])          # 탈락 포함, cp 에 한 번이라도 쓴 바탕
fresh = [n for n in bg["file_name"] if n not in used_bg]
again = [n for n in man.loc[(man["method"] == "cp") & (man["qa_status"] == "REJECT"), "source_file"]]
random.shuffle(fresh)
bg_names = fresh + again                                              # 안 쓴 바탕 먼저, 모자라면 탈락했던 바탕
print(f"바탕 후보: 안 쓴 {len(fresh)}장 + 탈락했던 {len(again)}장")

# ---------- 4. 다시 만들기 ----------
n_target = len(rej)
next_no = int(man.loc[man["method"] == "cp", "aug_file"].str.extract(r"_(\d+)\.jpg$")[0].astype(int).max()) + 1
rows, cells, made, n_retry = [], [], 0, 0
for name in bg_names:
    if made >= n_target:
        break
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    lbl_lines = [l for l in (SRC_LBL / (Path(name).stem + ".txt")).read_text().splitlines() if l.strip()]
    labels = read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)
    kmap = kimchi_map(img)
    vfull = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)          # 흑백 밝기 (진한 초록도 어둡게 잡힘)
    blocked = [tuple(b[1:]) for b in labels]
    done = None
    cands = sorted([p for p in pieces if p["src"] != name and p["uses"] < MAX_USES],
                   key=lambda p: (p["uses"], random.random()))
    for p in cands:
        k, flip, scale = random.randint(0, 3), random.random() < 0.5, round(random.uniform(*SCALE_RANGE), 2)
        piece, mask, boxmask = transform(p["piece"], p["mask"], p["boxmask"], k, flip, scale)
        need = p["spot_px"] * scale * scale * KEEP_RATIO
        for _ in range(TRIES):
            spot = find_spot_v2(kmap, vfull, w, h, piece.shape[1], piece.shape[0], blocked)
            if spot is None:
                break
            trial, box = paste(img, piece, mask, boxmask, spot)
            gain = int(spot_mask_in_box(cv2.cvtColor(trial, cv2.COLOR_BGR2GRAY), box).sum()) - \
                   int(spot_mask_in_box(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), box).sum())
            if need <= gain <= need / KEEP_RATIO * KEEP_MAX:
                done = {"piece": p["id"], "rot": k * 90, "flip": flip, "scale": scale, "box": box,
                        "keep": round(gain / max(p["spot_px"] * scale * scale, 1), 2), "result": trial}
                p["uses"] += 1
                break
            n_retry += 1
        if done:
            break
    if not done:
        print(f"  {name}: 붙일 자리를 못 찾아 건너뜀")
        continue
    no = next_no + made
    made += 1
    stem, sess = Path(name).stem, groups_of[name]
    aug_name = f"aug_browning_cp_{stem}_{no:02d}"
    x1, y1, x2, y2 = done["box"]
    new_lines = lbl_lines + [f"{BROWNING} {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}"]
    cv2.imwrite(str(AUG_IMG / f"{aug_name}.jpg"), done["result"], [cv2.IMWRITE_JPEG_QUALITY, 95])
    (AUG_LBL / f"{aug_name}.txt").write_text("\n".join(new_lines) + "\n")
    counts = class_counts(new_lines)
    params = [{"src": done["piece"], "rot": done["rot"], "flip": done["flip"], "scale": done["scale"], "keep": done["keep"]}]
    rows.append({"aug_file": f"{aug_name}.jpg", "source_file": name, "source_group": sess,
                 "paste_sources": done["piece"], "target_class": "disease_browning", "method": "cp",
                 "params": str(params), "mask_px": "", "n_bbox": sum(counts.values()), **counts,
                 "qa_status": "PENDING", "qa_by": "", "qa_note": "",
                 "seed": SEED, "created_at": str(date.today()), "script_version": SCRIPT_VERSION})
    diff = cv2.absdiff(done["result"], img).max(axis=2)
    diff = cv2.cvtColor(np.clip(diff.astype(np.int16) * 6, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    title = f"cp_{no:02d} {stem} [{sess}] <- {done['piece'][:19]} r{done['rot']}{' f' if done['flip'] else ''} x{done['scale']} keep{done['keep']}"
    cells.append(make_cell([zoom(img, done["box"]), zoom(done["result"], done["box"], draw=True),
                            zoom(diff, done["box"])], title))
    print(f"  {aug_name} [{sess}]")

# ---------- 5. 저장 · 검증 ----------
sheets = save_sheets(cells, "sheet_browning_cp_regen")
man = pd.concat([man, pd.DataFrame(rows)], ignore_index=True)
man.to_csv(MANIFEST, index=False, encoding="utf-8-sig")

live = man[man["qa_status"] != "REJECT"]
live_cp = live[live["method"] == "cp"]
n_img = len(list(AUG_IMG.glob("aug_browning_cp_*.jpg")))
n_lbl = len(list(AUG_LBL.glob("aug_browning_cp_*.txt")))
uses = {}
for s in live_cp["paste_sources"]:
    for pid in s.split(";"):
        uses[pid] = uses.get(pid, 0) + 1
print(f"\n새로 만든 사진 {made}장 (목표 {n_target}) · 다시 시도 {n_retry}번")
print(f"살아 있는 cp: 사진 {n_img} / 라벨 {n_lbl} / 기록표 {len(live_cp)}")
print("살아 있는 갈변 증강 전체:", live["method"].value_counts().to_dict(), "=", len(live), "장")
print("조각 최대 사용:", max(uses.values()), f"번 (한도 {MAX_USES})")
print("모아보기:", sheets)
ok = made == n_target and n_img == n_lbl == len(live_cp) == 36 and max(uses.values()) <= MAX_USES \
     and live_cp["source_file"].is_unique and len(live) == 73
print("결과:", "모두 통과 ✅" if ok else "확인 필요 ❌")
