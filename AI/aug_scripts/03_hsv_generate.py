# ==================================================================
# 3단계: 갈변 HSV 분리 증강 "본 생성" 37장 (H 13 · S 12 · V 12)
# ------------------------------------------------------------------
# - 범위는 [20]에서 확정: H ±2~4 (OpenCV 기준) · S, V ×0.80~0.90 또는 ×1.10~1.20
# - 바꾸는 곳: 갈변 박스 안의 "갈변 얼룩" 픽셀만 (2단계 v2 와 같은 방법, [18][19])
# - 재료: 실제 학습 80장 안의 갈변 사진 17장만 (Final Test · 보존분은 절대 안 씀)
#   · 한 그룹 안에서는 같은 원본을 두 번 쓰지 않는다 → 원본 한 장은 최대 3번(H · S · V 각 1번)
#   · 세션을 골고루 섞는다 (G11 에만 몰리지 않게)
#   · 얼룩이 거의 안 잡히는 아주 옅은 갈변은 건너뛴다 ([19]): 바뀐 영역 < MIN_MASK_PX
# - 라벨: 색만 바꾸고 위치는 그대로라, 원본 라벨을 그대로 복사한다.
# - 결과: aug_v2/aug/images · labels, aug_v2/aug_manifest_v2.csv, preview/sheet_browning_{H,S,V}_NN.jpg
# - 모든 결과는 qa_status = PENDING. 모아보기로 검수한 뒤 PASS 만 학습에 넣는다.
# 실행: ~/exe_01/.venv/bin/python /mnt/c/Users/user1/Documents/kimchi_data/aug_v2/scripts/03_hsv_generate.py
# ==================================================================

import random
import shutil
from datetime import date
from pathlib import Path
import cv2
import numpy as np
import pandas as pd

# ---------- 1. 경로와 설정 ----------
BASE = Path("/mnt/c/Users/user1/Documents/kimchi_data")
SRC_IMG = BASE / "aug_v2" / "train_real" / "images"
SRC_LBL = BASE / "aug_v2" / "train_real" / "labels"
LIST_CSV = BASE / "data_v3" / "train_real_v3.csv"
OUT_IMG = BASE / "aug_v2" / "aug" / "images"          # 증강 결과 사진
OUT_LBL = BASE / "aug_v2" / "aug" / "labels"          # 증강 결과 라벨
MANIFEST = BASE / "aug_v2" / "aug_manifest_v2.csv"    # 증강 기록표 (기획서 4.3)
PREVIEW = BASE / "aug_v2" / "preview"

SEED = 42
SCRIPT_VERSION = "03_hsv_generate v1"
BROWNING = 5
COUNTS = {"H": 13, "S": 12, "V": 12}                  # 확정 배분 (기획서 3.1.1)
H_SHIFTS = [-4, -3, -2, 2, 3, 4]                      # 확정 범위 ([20])
SCALE_LOW, SCALE_HIGH = (0.80, 0.90), (1.10, 1.20)
DARK_THRESHOLD = 15                                   # 2단계 v2 와 같은 값
MIN_MASK_PX = 100                                     # 바뀐 영역이 이보다 작으면 "얼룩을 못 찾은" 사진으로 보고 건너뜀

# CSV 열 이름 → 클래스 번호 (기존 CSV 와 같은 형식으로 기록표를 쓰려고)
CLASS_COLS = {"leaf_paper": 0, "plastic_stone_metal": 1, "branch": 2, "insect": 3,
              "rubber_glove_unused": 4, "disease_browning": 5, "green_onion_pepper": 6}

random.seed(SEED)
np.random.seed(SEED)


# ---------- 2. 도구 함수 (2단계 v2 와 같은 방법) ----------
def odd(n, lo=3, hi=255):
    """블러 · 필터 크기는 홀수여야 해서, n 을 lo~hi 사이의 홀수로 맞춰 준다."""
    n = int(min(max(n, lo), hi))
    return n if n % 2 else n + 1


def read_boxes(lbl_path, w, h):
    """YOLO 라벨에서 갈변 박스만 픽셀 좌표 (x1, y1, x2, y2) 로 돌려준다."""
    boxes = []
    for line in lbl_path.read_text().splitlines():
        parts = line.split()
        if len(parts) != 5 or int(parts[0]) != BROWNING:
            continue
        cx, cy, bw, bh = map(float, parts[1:])
        x1, y1 = int((cx - bw / 2) * w), int((cy - bh / 2) * h)
        x2, y2 = int((cx + bw / 2) * w), int((cy + bh / 2) * h)
        boxes.append((max(x1, 0), max(y1, 0), min(x2, w), min(y2, h)))
    return boxes


def spot_mask(img, boxes):
    """박스 안에서 주변보다 어두운 픽셀(갈변 얼룩)만 고른 부드러운 마스크. (자세한 원리는 02_hsv_preview.py)"""
    h, w = img.shape[:2]
    mask = np.zeros((h, w), dtype=np.float32)
    gray_all = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    for x1, y1, x2, y2 in boxes:
        bw, bh = x2 - x1, y2 - y1
        pad = max(bw, bh) // 2
        rx1, ry1, rx2, ry2 = max(x1 - pad, 0), max(y1 - pad, 0), min(x2 + pad, w), min(y2 + pad, h)
        gray = gray_all[ry1:ry2, rx1:rx2]
        bg = cv2.medianBlur(gray, odd(max(bw, bh), 15, 255))            # 얼룩을 지운 배경 밝기
        spot = ((bg.astype(np.int16) - gray.astype(np.int16)) > DARK_THRESHOLD).astype(np.uint8)
        inside = np.zeros_like(spot)
        inside[y1 - ry1:y2 - ry1, x1 - rx1:x2 - rx1] = 1                # 박스 밖은 절대 안 바꿈
        spot = cv2.dilate(spot * inside, np.ones((3, 3), np.uint8), iterations=2)
        soft = cv2.GaussianBlur(spot.astype(np.float32), (0, 0), max(min(bw, bh) / 20, 1.5))
        soft = np.clip(soft / max(soft.max(), 1e-6), 0, 1) * inside
        mask[ry1:ry2, rx1:rx2] = np.maximum(mask[ry1:ry2, rx1:rx2], soft)
    return mask[..., None]


def apply_hsv(img, mask, group):
    """손잡이 하나(H 또는 S 또는 V)만 돌리고, 마스크 강도만큼 원본과 섞는다."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)
    if group == "H":
        val = random.choice(H_SHIFTS)
        hsv[..., 0] = (hsv[..., 0] + val) % 180
        param = {"dh": val}
    else:
        lo, hi = random.choice([SCALE_LOW, SCALE_HIGH])
        val = round(random.uniform(lo, hi), 2)
        ch = 1 if group == "S" else 2
        hsv[..., ch] = np.clip(hsv[..., ch] * val, 0, 255)
        param = {"ds" if group == "S" else "dv": val}
    changed = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
    return (img * (1 - mask) + changed * mask).astype(np.uint8), param


def crop_zoom(img, box, size=420, draw=False):
    """갈변 박스 주변(박스의 3배)을 잘라 확대한다."""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    side = max(int(max(x2 - x1, y2 - y1) * 3), 240)
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    sx, sy = max(cx - side // 2, 0), max(cy - side // 2, 0)
    ex, ey = min(sx + side, w), min(sy + side, h)
    crop = img[sy:ey, sx:ex].copy()
    if draw:
        cv2.rectangle(crop, (x1 - sx, y1 - sy), (x2 - sx, y2 - sy), (0, 255, 255), 2)
    return cv2.resize(crop, (size, size))


def make_cell(panels, title):
    """'원본 | 결과 | 바뀐 영역' 위에 제목 띠를 붙여 한 칸을 만든다."""
    row = cv2.hconcat(panels)
    bar = np.full((36, row.shape[1], 3), 255, np.uint8)
    cv2.putText(bar, title, (8, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
    return cv2.vconcat([bar, row])


def class_counts(lbl_path):
    """라벨 파일의 클래스별 박스 수 (기록표의 n_bbox + 클래스 7개 열)."""
    counts = {col: 0 for col in CLASS_COLS}
    rev = {v: k for k, v in CLASS_COLS.items()}
    for line in lbl_path.read_text().splitlines():
        if line.strip():
            counts[rev[int(line.split()[0])]] += 1
    return counts


# ---------- 3. 재료 고르기 ----------
listed = pd.read_csv(LIST_CSV, encoding="utf-8-sig")
groups_of = dict(listed[["file_name", "capture_group"]].values)

sources = []      # (세션, 파일 이름, 사진, 박스, 마스크)
skipped = []
for lbl in sorted(SRC_LBL.glob("*.txt")):
    name = lbl.stem + ".jpg"
    assert name in groups_of, f"{name} 은 실제 80장 목록에 없어요 (재료 출처 위반)"   # 안전장치
    if not any(l.split() and int(l.split()[0]) == BROWNING for l in lbl.read_text().splitlines()):
        continue                                            # 갈변이 없는 사진은 사진을 열지도 않고 넘어감 (속도)
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    boxes = read_boxes(lbl, w, h)
    if not boxes:
        continue                                            # 갈변이 없는 사진
    mask = spot_mask(img, boxes)
    mask_px = int((mask > 0.5).sum())
    if mask_px < MIN_MASK_PX:
        skipped.append((name, mask_px))                     # 얼룩을 못 찾은 아주 옅은 갈변
        continue
    sources.append((groups_of[name], name, boxes, mask_px))
print(f"갈변 재료: {len(sources)}장 사용 / 건너뜀 {len(skipped)}장 {skipped}")

# 세션을 골고루: 세션별로 섞은 뒤 돌아가며 줄 세운다
by_group = {}
for s in sources:
    by_group.setdefault(s[0], []).append(s)
for g in by_group:
    random.shuffle(by_group[g])
order = []
while any(by_group.values()):
    for g in sorted(by_group):
        if by_group[g]:
            order.append(by_group[g].pop())
assert len(order) >= max(COUNTS.values()), "재료가 부족해요: 한 그룹 안에서 원본이 겹치게 돼요"

# ---------- 4. 생성 ----------
OUT_IMG.mkdir(parents=True, exist_ok=True)
OUT_LBL.mkdir(parents=True, exist_ok=True)
PREVIEW.mkdir(parents=True, exist_ok=True)
rows, cells = [], {g: [] for g in COUNTS}
start = 0
for group, n in COUNTS.items():
    # 그룹마다 줄의 시작 위치를 바꿔서, 그룹끼리 같은 원본만 반복되지 않게 한다
    picks = [order[(start + i) % len(order)] for i in range(n)]
    start += n
    for i, (sess, name, boxes, _) in enumerate(picks, 1):
        img = cv2.imread(str(SRC_IMG / name))
        mask = spot_mask(img, boxes)
        result, param = apply_hsv(img, mask, group)

        stem = Path(name).stem
        aug_name = f"aug_browning_{group}_{stem}_{i:02d}"     # 기획서 4.2 이름 규칙
        cv2.imwrite(str(OUT_IMG / f"{aug_name}.jpg"), result, [cv2.IMWRITE_JPEG_QUALITY, 95])
        shutil.copy2(SRC_LBL / f"{stem}.txt", OUT_LBL / f"{aug_name}.txt")   # 위치는 그대로 → 라벨 복사

        counts = class_counts(SRC_LBL / f"{stem}.txt")
        rows.append({"aug_file": f"{aug_name}.jpg", "source_file": name, "source_group": sess,
                     "paste_sources": "", "target_class": "disease_browning", "method": group,
                     "params": str(param), "mask_px": int((mask > 0.5).sum()),
                     "n_bbox": sum(counts.values()), **counts,
                     "qa_status": "PENDING", "qa_by": "", "qa_note": "",
                     "seed": SEED, "created_at": str(date.today()), "script_version": SCRIPT_VERSION})

        v = list(param.values())[0]
        change = f"dh{v:+d}" if group == "H" else f"x{v:.2f}"
        mask_vis = cv2.cvtColor((mask[..., 0] * 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        cells[group].append(make_cell([crop_zoom(img, boxes[0], draw=True), crop_zoom(result, boxes[0]),
                                       crop_zoom(mask_vis, boxes[0])], f"{aug_name} [{sess}] {change}"))
        print(f"  {aug_name} [{sess}] {change}")

# ---------- 5. 모아보기 (한 장에 2열 × 5행 = 10칸) ----------
for group, cs in cells.items():
    for k in range(0, len(cs), 10):
        part = cs[k:k + 10]
        while len(part) % 2:
            part.append(np.full_like(part[0], 255))
        sheet = cv2.vconcat([cv2.hconcat(part[i:i + 2]) for i in range(0, len(part), 2)])
        out = PREVIEW / f"sheet_browning_{group}_{k // 10 + 1:02d}.jpg"
        cv2.imwrite(str(out), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
        print(f"모아보기 저장: {out.name}")

# ---------- 6. 기록표 저장 + 검증 ----------
df = pd.DataFrame(rows)
df.to_csv(MANIFEST, index=False, encoding="utf-8-sig")
n_img = len(list(OUT_IMG.glob("aug_browning_*.jpg")))
n_lbl = len(list(OUT_LBL.glob("aug_browning_*.txt")))
print(f"\n생성: 사진 {n_img} / 라벨 {n_lbl} (목표 {sum(COUNTS.values())})")
print("그룹별:", df["method"].value_counts().to_dict())
print("세션별:", df["source_group"].value_counts().to_dict())
print("원본 한 장당 최대 사용:", df["source_file"].value_counts().max(), "번")
ok = n_img == n_lbl == sum(COUNTS.values()) and df.groupby("method")["source_file"].nunique().eq(df["method"].value_counts()).all()
print("결과:", "모두 통과 ✅" if ok else "확인 필요 ❌")
