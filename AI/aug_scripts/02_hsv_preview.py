# ==================================================================
# 2단계: 갈변 HSV 증강 "미리보기" (그룹마다 5장 · 범위 확정용) · v2
# ------------------------------------------------------------------
# - 목적: 기획서 3.1.1 의 변경 범위(초안)가 적당한지 눈으로 확인한다.
#   너무 세게 바꾸면 갈변이 정상 김치처럼 보여서 "틀린 정답"이 된다.
# - 아직 학습용 증강 사진은 만들지 않는다. 미리보기 사진만 preview/ 에 저장한다.
# - [v2] 박스 전체가 아니라 박스 안의 "갈변 얼룩" 픽셀만 바꾼다(주변보다 어두운 곳).
#   v1 에서는 박스 전체를 바꿔서, 흰 트레이 · 정상 배추까지 변해 사각형 자국이 생겼다([18]).
# - 얼룩 가장자리는 부드러운 마스크(가우시안 블러)로 점점 약하게 바꾼다.
# - 모아보기 한 칸 = 원본(노란 박스) | 결과 | 바뀐 영역(흰색일수록 많이 바뀜)
# - 그룹: B-H(색조만) · B-S(채도만) · B-V(명도만), 한 번에 손잡이 하나만 돌린다.
# - 재현성: seed=42 고정, 실제로 쓴 값은 preview/hsv_preview_params.csv 에 남긴다.
# 실행: ~/exe_01/.venv/bin/python /mnt/c/Users/user1/Documents/kimchi_data/aug_v2/scripts/02_hsv_preview.py
# ==================================================================

import random                      # 무작위 값 뽑기 (seed 로 고정해서 매번 같은 결과)
from pathlib import Path
import cv2                         # 사진 읽기 · 색 공간 변환 · 그리기 · 저장
import numpy as np                 # 사진을 숫자 배열로 다루기
import pandas as pd

# ---------- 1. 경로와 설정 ----------
BASE = Path("/mnt/c/Users/user1/Documents/kimchi_data")
SRC_IMG = BASE / "aug_v2" / "train_real" / "images"   # 1단계에서 복사한 실제 80장 (재료는 여기서만!)
SRC_LBL = BASE / "aug_v2" / "train_real" / "labels"
LIST_CSV = BASE / "data_v3" / "train_real_v3.csv"     # 촬영 세션(capture_group) 정보
PREVIEW = BASE / "aug_v2" / "preview"                  # 미리보기 저장 폴더

SEED = 42
BROWNING = 5            # 갈변 클래스 번호 (configs/dataset.yaml)
N_PER_GROUP = 5         # 그룹마다 미리보기 5장 (기획서 3.1.1)

# 변경 범위 (초안, 기획서 3.1.1). 미리보기를 보고 팀이 확정한다.
#  - OpenCV 의 H 는 0~179 (실제 각도 0~359 를 반으로 줄인 값) → ±2~4 = 실제 ±4~8°
#  - S, V 는 곱하기 배율. 1.0 에 너무 가까우면 변화가 안 보이므로 0.80~0.90 / 1.10~1.20 에서 뽑는다
H_SHIFTS = [-4, -3, -2, 2, 3, 4]
SCALE_LOW, SCALE_HIGH = (0.80, 0.90), (1.10, 1.20)
DARK_THRESHOLD = 15     # [v2] 주변보다 이만큼(0~255 기준) 어두우면 갈변 얼룩 픽셀로 본다

random.seed(SEED)
np.random.seed(SEED)


def read_boxes(lbl_path, w, h):
    """YOLO 라벨(.txt)을 읽어 갈변 박스만 픽셀 좌표 (x1, y1, x2, y2) 로 돌려준다."""
    boxes = []
    for line in lbl_path.read_text().splitlines():
        parts = line.split()
        if len(parts) != 5 or int(parts[0]) != BROWNING:
            continue
        cx, cy, bw, bh = map(float, parts[1:])           # YOLO 는 0~1 비율 좌표 (중심 x, 중심 y, 너비, 높이)
        x1, y1 = int((cx - bw / 2) * w), int((cy - bh / 2) * h)
        x2, y2 = int((cx + bw / 2) * w), int((cy + bh / 2) * h)
        boxes.append((max(x1, 0), max(y1, 0), min(x2, w), min(y2, h)))
    return boxes


def odd(n, lo=3, hi=255):
    """블러 · 필터 크기는 홀수여야 해서, n 을 lo~hi 사이의 홀수로 맞춰 준다."""
    n = int(min(max(n, lo), hi))
    return n if n % 2 else n + 1


def spot_mask(img, boxes):
    """[v2] 박스 전체가 아니라, 박스 안의 '갈변 얼룩' 픽셀만 고른 부드러운 마스크를 만든다.

    v1 문제: 박스 전체(정상 배추 · 흰 트레이 포함)를 바꿔서 사각형 자국이 생겼다.
    원리: 갈변 얼룩은 주변보다 어둡다. 주변 밝기(큰 메디안 블러 = '얼룩을 지운 배경')와
          실제 밝기를 빼서, 주변보다 확실히 어두운 픽셀만 얼룩으로 고른다.
    """
    h, w = img.shape[:2]
    mask = np.zeros((h, w), dtype=np.float32)
    gray_all = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    for x1, y1, x2, y2 in boxes:
        bw, bh = x2 - x1, y2 - y1
        pad = max(bw, bh) // 2                                   # 주변(배경) 밝기를 알려면 박스보다 넓게 봐야 함
        rx1, ry1 = max(x1 - pad, 0), max(y1 - pad, 0)
        rx2, ry2 = min(x2 + pad, w), min(y2 + pad, h)
        gray = gray_all[ry1:ry2, rx1:rx2]

        bg = cv2.medianBlur(gray, odd(max(bw, bh), 15, 255))     # 얼룩을 지운 '배경 밝기' 추정
        dark = bg.astype(np.int16) - gray.astype(np.int16)       # 양수 = 주변보다 어두운 정도
        spot = (dark > DARK_THRESHOLD).astype(np.uint8)

        inside = np.zeros_like(spot)                             # 박스 바깥은 절대 바꾸지 않음
        inside[y1 - ry1:y2 - ry1, x1 - rx1:x2 - rx1] = 1
        spot = spot * inside
        spot = cv2.dilate(spot, np.ones((3, 3), np.uint8), iterations=2)   # 얼룩 테두리까지 살짝 넓히기

        if spot.sum() < 20:                                      # 얼룩을 못 찾으면: 박스 안 작은 타원으로 대신
            cv2.ellipse(spot, ((x1 + x2) // 2 - rx1, (y1 + y2) // 2 - ry1),
                        (max(bw * 35 // 100, 1), max(bh * 35 // 100, 1)), 0, 0, 360, 1, -1)

        soft = cv2.GaussianBlur(spot.astype(np.float32), (0, 0), max(min(bw, bh) / 20, 1.5))  # 가장자리를 부드럽게
        soft = np.clip(soft / max(soft.max(), 1e-6), 0, 1) * inside   # 가장 진한 곳을 1 로 맞추고, 박스 밖은 0
        mask[ry1:ry2, rx1:rx2] = np.maximum(mask[ry1:ry2, rx1:rx2], soft)
    return mask[..., None]                                        # 색 3채널에 똑같이 곱하려고 차원 하나 추가


def apply_hsv(img, mask, group):
    """그룹에 맞는 손잡이 하나만 돌려서, 마스크 강도만큼 원본과 섞는다."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)   # BGR → HSV (계산하려고 실수형으로)
    if group == "H":
        val = random.choice(H_SHIFTS)
        hsv[..., 0] = (hsv[..., 0] + val) % 180          # 색조는 빙 도는 값이라 180 을 넘으면 0 부터 다시
        param = {"dh": val}
    else:
        lo, hi = random.choice([SCALE_LOW, SCALE_HIGH])  # 줄이기 / 늘리기 중 하나
        val = round(random.uniform(lo, hi), 2)
        ch = 1 if group == "S" else 2                    # 1번 칸 = S(채도), 2번 칸 = V(명도)
        hsv[..., ch] = np.clip(hsv[..., ch] * val, 0, 255)
        param = {"ds" if group == "S" else "dv": val}
    changed = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
    out = img * (1 - mask) + changed * mask             # 마스크 1 → 바뀐 색, 0 → 원본, 그 사이 → 섞임
    return out.astype(np.uint8), param


def crop_zoom(img, box, size=420, draw=False):
    """갈변 박스 주변을 넉넉히(박스의 3배) 잘라 확대한다. 4K 를 통째로 줄이면 색 변화가 안 보이기 때문."""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    side = max(int(max(x2 - x1, y2 - y1) * 3), 240)     # 잘라 낼 정사각형 한 변
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    sx, sy = max(cx - side // 2, 0), max(cy - side // 2, 0)
    ex, ey = min(sx + side, w), min(sy + side, h)
    crop = img[sy:ey, sx:ex].copy()
    if draw:                                            # 원본 쪽에만 얇은 박스 표시 (결과 쪽은 색 경계를 가리지 않게 비움)
        cv2.rectangle(crop, (x1 - sx, y1 - sy), (x2 - sx, y2 - sy), (0, 255, 255), 2)
    return cv2.resize(crop, (size, size))


def make_cell(panels, title):
    """'원본 | 결과 | 바뀐 영역' 위에 파일 이름·변경값 글씨를 붙여 한 칸을 만든다."""
    pair = cv2.hconcat(panels)
    bar = np.full((36, pair.shape[1], 3), 255, np.uint8)               # 글씨 쓸 흰 띠
    cv2.putText(bar, title, (8, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1, cv2.LINE_AA)
    return cv2.vconcat([bar, pair])


# ---------- 2. 갈변이 있는 사진 고르기 ----------
groups_of = dict(pd.read_csv(LIST_CSV, encoding="utf-8-sig")[["file_name", "capture_group"]].values)
candidates = []
for lbl in sorted(SRC_LBL.glob("*.txt")):
    if any(l.split() and int(l.split()[0]) == BROWNING for l in lbl.read_text().splitlines()):
        name = lbl.stem + ".jpg"
        candidates.append((groups_of.get(name, "?"), name))
print(f"갈변이 있는 사진: {len(candidates)}장")

# 세션을 골고루: 세션별로 섞은 뒤 돌아가며 한 장씩 뽑는다 (G11 만 몰리지 않게)
by_group = {}
for g, n in candidates:
    by_group.setdefault(g, []).append(n)
for g in by_group:
    random.shuffle(by_group[g])
order = []
while any(by_group.values()):
    for g in sorted(by_group):
        if by_group[g]:
            order.append((g, by_group[g].pop()))
need = N_PER_GROUP * 3
picks = (order * 2)[:need]          # 사진이 15장보다 적으면 한 장을 두 번까지 쓴다

# ---------- 3. 그룹별 미리보기 만들기 ----------
PREVIEW.mkdir(parents=True, exist_ok=True)
rows = []
for gi, group in enumerate(["H", "S", "V"]):
    cells = []
    for g, name in picks[gi * N_PER_GROUP:(gi + 1) * N_PER_GROUP]:
        img = cv2.imread(str(SRC_IMG / name))
        h, w = img.shape[:2]
        boxes = read_boxes(SRC_LBL / (Path(name).stem + ".txt"), w, h)
        mask = spot_mask(img, boxes)
        result, param = apply_hsv(img, mask, group)
        mask_vis = cv2.cvtColor((mask[..., 0] * 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)  # 바뀐 영역을 흑백 그림으로
        v = list(param.values())[0]
        change = f"dh{v:+d}" if group == "H" else f"x{v:.2f}"   # H 는 더하기(+3), S·V 는 곱하기(x0.85) 로 표시
        title = f"{Path(name).stem} [{g}] {group} {change}"
        cells.append(make_cell([crop_zoom(img, boxes[0], draw=True), crop_zoom(result, boxes[0]), crop_zoom(mask_vis, boxes[0])], title))
        rows.append({"group": group, "source_file": name, "source_group": g,
                     "n_browning_box": len(boxes), "mask_px": int((mask > 0.5).sum()), "params": str(param), "seed": SEED})
        print(f"  {group}: {title}")

    # 모아보기: 2열로 배치 (칸이 홀수면 빈 칸을 흰색으로 채움)
    blank = np.full_like(cells[0], 255)
    if len(cells) % 2:
        cells.append(blank)
    sheet = cv2.vconcat([cv2.hconcat(cells[i:i + 2]) for i in range(0, len(cells), 2)])
    out = PREVIEW / f"sheet_browning_{group}_preview_v2.jpg"
    cv2.imwrite(str(out), sheet, [cv2.IMWRITE_JPEG_QUALITY, 95])
    print(f"저장: {out.name}")

pd.DataFrame(rows).to_csv(PREVIEW / "hsv_preview_params_v2.csv", index=False, encoding="utf-8-sig")
print("\n완료 ✅ preview/ 폴더의 sheet_browning_H/S/V_preview_v2.jpg 3장을 확인해 주세요.")
