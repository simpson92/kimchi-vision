# ==================================================================
# 8단계(미리보기): 벌레 Copy-Paste 미리보기
# ------------------------------------------------------------------
# 원리 (기획서 3.2)
#   - insect 박스는 24개로, 개미 · 파리 · 거미 모양(장난감 벌레)이고 크기는 100픽셀 안팎이다.
#   - 누끼: GrabCut 결과에서 "바탕보다 DARK 만큼 어두운 곳"만 남긴다(벌레는 검정 · 갈색이라 배추 · 트레이보다 어둡다).
#     나뭇가지 때와 달리 안쪽 구멍을 다 메우지 않는다. 다 메우면 다리 사이의 배추까지 같이 따라오기 때문이다.
#     그래서 아주 작은 구멍(박스의 1% 미만, 몸통 안 반짝임 등)만 메우고, 배추의 노란 초록(H ≥ 33 이고 S ≥ 60)은 뺀다.
#   - 재료는 눈으로 고른 11개만 쓴다(USE_PIECES). 배추에 가려 몸이 잘린 벌레, 흐릿한 벌레는 뺐다.
#   - 붙이기: 다리가 4픽셀 정도로 가늘어서 가장자리 흐림(FEATHER)을 1픽셀로 줄였다(2픽셀이면 다리가 흐려짐).
#     나머지는 같다(90도 회전 · 뒤집기 · 크기 0.7~1.3배, 한 장 1~3개, 조각 최대 4번).
#   - 바탕: 플라스틱 2개 이하. 조각이 나온 그 사진에는 같은 조각을 붙이지 않는다.
#
# 이 스크립트는 미리보기라서 학습 폴더(aug/)에는 쓰지 않는다 → aug_v2/preview_insect/
#   - pieces_insect.jpg : 쓰는 조각 11개의 누끼 결과 (빨갛게 칠한 곳 = 버려지는 배경)
#   - sheet_insect_preview_NN.jpg : 붙이기 전 | 붙인 후 | 바뀐 영역
#   - map_insect_preview_01.jpg : 사진 전체에서 붙인 자리
# 실행: ~/exe_01/.venv/bin/python /mnt/c/Users/user1/Documents/kimchi_data/aug_v2/scripts/14_insect_preview.py
# ==================================================================

import os
import random
import sys
from pathlib import Path
import cv2
import numpy as np
import pandas as pd

# ---------- 1. 경로와 설정 ----------
BASE = Path(os.environ.get("KIMCHI_BASE", "/mnt/c/Users/user1/Documents/kimchi_data"))
SRC_IMG = BASE / "aug_v2" / "train_real" / "images"
SRC_LBL = BASE / "aug_v2" / "train_real" / "labels"
LIST_CSV = BASE / "data_v3" / "train_real_v3.csv"
OUT = BASE / "aug_v2" / "preview_insect"

SEED = 15
N_PREVIEW = 10
PASTE_PER_IMAGE = (1, 3)
MAX_USES = 4
SCALE_RANGE = (0.7, 1.3)                              # 기획서 3.2 ③
MAX_PLASTIC = 2
INSECT = 3                                            # 클래스 3 = insect
GC_ITER = 5                                           # GrabCut 반복 횟수
DARK = 35                                             # 바탕(박스 바깥)보다 35 이상 어두운 곳만 벌레로 봄
SMALL_HOLE = 0.01                                     # 박스의 1% 보다 작은 구멍만 메움 (다리 사이는 그대로)
GREEN_H, GREEN_S = 33, 60                             # 색상 H ≥ 33 이고 채도 S ≥ 60 이면 배추의 노란 초록 → 뺌
FEATHER = 1.0                                         # 가장자리 흐림 정도(픽셀). 다리가 가늘어서 1픽셀
INNER = (0.05, 0.08)                                  # 사진 가장자리(트레이 테두리) 피하기: 가로 5% · 세로 8%
SMALL = 4
# 눈으로 고른 벌레 조각 11개 (나머지 13개는 배추에 가려 몸이 잘렸거나, 흐릿하거나, 배추가 같이 따짐)
USE_PIECES = {"250411_133144794149.jpg#3": "개미", "250411_133329581087.jpg#2": "개미",
              "250411_133502277094.jpg#3": "개미", "250411_134059250467.jpg#1": "거미",
              "250411_134246962589.jpg#0": "파리", "250411_135120060204.jpg#2": "기타",
              "250411_135428632799.jpg#2": "파리", "250411_133550188212.jpg#1": "파리",
              "250424_112818764337.jpg#4": "기타", "250424_112841184247.jpg#4": "파리",
              "250424_113017660157.jpg#1": "파리"}

random.seed(SEED)
np.random.seed(SEED)


# ---------- 2. 도구 함수 ----------
def read_labels(lbl_path, w, h):
    out = []
    for line in lbl_path.read_text().splitlines():
        p = line.split()
        if len(p) != 5:
            continue
        c, cx, cy, bw, bh = int(p[0]), *map(float, p[1:])
        out.append((c, int((cx - bw / 2) * w), int((cy - bh / 2) * h), int((cx + bw / 2) * w), int((cy + bh / 2) * h)))
    return out


def fill_holes(m):
    """마스크(0/1) 안쪽에 갇힌 구멍을 메운다 (바깥과 이어진 곳은 그대로)."""
    ff = np.pad(m, 1) * 255
    cv2.floodFill(ff, np.zeros((ff.shape[0] + 2, ff.shape[1] + 2), np.uint8), (0, 0), 255)
    return m | (ff[1:-1, 1:-1] == 0).astype(np.uint8)


def largest(m):
    """제일 큰 덩어리만 남긴다 (부스러기 제거)."""
    k, lab, st, _ = cv2.connectedComponentsWithStats(m)
    return (lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])).astype(np.uint8) if k > 1 else m


def cut_out(img, box):
    """GrabCut + "바탕보다 어두움" + "배추 색 아님" 으로 벌레 모양만 오린다. 다리 사이 틈은 메우지 않는다.
    돌려주는 것: 조각 사진, 마스크(0/255), 박스 대비 채움 비율, (보기용 crop, fg)."""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    pad = max(x2 - x1, y2 - y1) // 2                              # 박스 바깥 여유 = "확실한 배경" 힌트
    rx1, ry1, rx2, ry2 = max(x1 - pad, 0), max(y1 - pad, 0), min(x2 + pad, w), min(y2 + pad, h)
    crop = img[ry1:ry2, rx1:rx2].copy()
    m = np.zeros(crop.shape[:2], np.uint8)
    cv2.grabCut(crop, m, (x1 - rx1, y1 - ry1, x2 - x1, y2 - y1), np.zeros((1, 65)), np.zeros((1, 65)),
                GC_ITER, cv2.GC_INIT_WITH_RECT)
    gc = ((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD)).astype(np.uint8)
    inbox = np.zeros_like(gc)
    inbox[y1 - ry1:y2 - ry1, x1 - rx1:x2 - rx1] = 1
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    dark = (gray < np.median(gray[inbox == 0]) - DARK).astype(np.uint8)     # 바탕보다 어두운 곳
    fg = cv2.morphologyEx(gc & dark & inbox, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    fg = largest(fg)
    holes = fill_holes(fg) & (1 - fg)                             # 안쪽 구멍들
    k, lab, st, _ = cv2.connectedComponentsWithStats(holes)
    for j in range(1, k):
        if st[j, cv2.CC_STAT_AREA] < SMALL_HOLE * inbox.sum():   # 작은 구멍만 메움 (다리 사이 큰 틈은 그대로)
            fg[lab == j] = 1
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    green = ((hsv[..., 0] >= GREEN_H) & (hsv[..., 1] >= GREEN_S)).astype(np.uint8)
    fg = largest(fg & (1 - green))                                # 배추 색 빼고 제일 큰 덩어리
    ys, xs = np.nonzero(fg)
    fill = fg.sum() / max((x2 - x1) * (y2 - y1), 1)
    sx1, sy1, sx2, sy2 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    return crop[sy1:sy2, sx1:sx2].copy(), fg[sy1:sy2, sx1:sx2] * 255, round(float(fill), 2), (crop, fg)


def transform(piece, mask, k, flip, scale):
    """90도 회전 · 좌우 뒤집기 · 크기 조절을 조각과 마스크에 똑같이."""
    outs = []
    for i, a in enumerate((piece, mask)):
        a = np.rot90(a, k)
        if flip:
            a = np.fliplr(a)
        a = np.ascontiguousarray(a)
        nw, nh = max(int(a.shape[1] * scale), 6), max(int(a.shape[0] * scale), 6)
        outs.append(cv2.resize(a, (nw, nh), interpolation=cv2.INTER_LINEAR if i == 0 else cv2.INTER_NEAREST))
    return outs


def find_place(w, h, pw, ph, blocked):
    """트레이 안쪽에서, 기존 박스 · 먼저 붙인 조각과 겹치지 않는 왼쪽 위 좌표를 찾는다."""
    mx, my = int(w * INNER[0]), int(h * INNER[1])
    gap = max(pw, ph) // 4                                        # 박스끼리 살짝 띄우기
    for _ in range(300):
        x1, y1 = random.randint(mx, w - mx - pw), random.randint(my, h - my - ph)
        x2, y2 = x1 + pw, y1 + ph
        if any(not (x2 + gap < b[0] or x1 - gap > b[2] or y2 + gap < b[1] or y1 - gap > b[3]) for b in blocked):
            continue
        return x1, y1
    return None


def feather_paste(dst, piece, mask, x1, y1):
    """마스크 가장자리를 FEATHER 픽셀만큼 흐리게 해서 섞는다 (스티커 같은 테두리 방지)."""
    alpha = cv2.GaussianBlur(mask.astype(np.float32) / 255, (0, 0), FEATHER)[..., None]
    alpha = np.minimum(alpha, (mask > 0)[..., None] * 1.0 + alpha)  # 안쪽은 1, 바깥으로 살짝 번짐
    ph, pw = mask.shape
    roi = dst[y1:y1 + ph, x1:x1 + pw].astype(np.float32)
    dst = dst.copy()
    dst[y1:y1 + ph, x1:x1 + pw] = (alpha * piece + (1 - alpha) * roi).astype(np.uint8)
    return dst


def zoom(img, box, size=420, draw=False):
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    side = max(int(max(x2 - x1, y2 - y1) * 3), 240)
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    sx, sy = min(max(cx - side // 2, 0), max(w - side, 0)), min(max(cy - side // 2, 0), max(h - side, 0))
    crop = img[sy:sy + side, sx:sx + side].copy()
    if draw:
        cv2.rectangle(crop, (x1 - sx, y1 - sy), (x2 - sx, y2 - sy), (0, 255, 255), 2)
    return cv2.resize(crop, (size, size))


def make_cell(panels, title):
    row = cv2.hconcat(panels)
    bar = np.full((36, row.shape[1], 3), 255, np.uint8)
    cv2.putText(bar, title, (8, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA)
    return cv2.vconcat([bar, row])


def save_sheets(cells, prefix, per_sheet=10, cols=2):
    names = []
    for k in range(0, len(cells), per_sheet):
        part = cells[k:k + per_sheet]
        while len(part) % cols:
            part.append(np.full_like(part[0], 255))
        sheet = cv2.vconcat([cv2.hconcat(part[i:i + cols]) for i in range(0, len(part), cols)])
        path = OUT / f"{prefix}_{k // per_sheet + 1:02d}.jpg"
        cv2.imwrite(str(path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
        names.append(path.name)
    return names


# ---------- 3. 재료 오리기 ----------
OUT.mkdir(parents=True, exist_ok=True)
listed = pd.read_csv(LIST_CSV, encoding="utf-8-sig")
groups_of = dict(listed[["file_name", "capture_group"]].values)
pieces, piece_cells = [], []
for pid, kind_ko in USE_PIECES.items():
    name, n = pid.split("#")
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    c, *box = read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)[int(n)]
    if c != INSECT:                                               # 라벨 순서가 바뀌었으면 바로 알려줌
        sys.exit(f"{pid} 가 벌레(클래스 3) 박스가 아니에요. 라벨 파일을 확인해 주세요.")
    piece, mask, fill, (crop, fg) = cut_out(img, box)
    vis = crop.copy()
    vis[fg == 0] = (0, 0, 180)                                    # 버려지는 배경은 빨갛게
    vis = cv2.resize(vis, (260, 260))
    cv2.putText(vis, f"{Path(name).stem[-9:]}#{n} f{fill}", (4, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
    piece_cells.append(vis)
    kind = {"개미": "ant", "파리": "fly", "거미": "spider", "기타": "other"}[kind_ko]   # 그림 제목에는 한글이 안 나와서 영어로
    pieces.append({"id": pid, "src": name, "kind": kind, "piece": piece, "mask": mask, "uses": 0})
while len(piece_cells) % 7:
    piece_cells.append(np.full_like(piece_cells[0], 255))
rows = [cv2.hconcat(piece_cells[i:i + 7]) for i in range(0, len(piece_cells), 7)]
cv2.imwrite(str(OUT / "pieces_insect.jpg"), cv2.vconcat(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
print(f"벌레 조각: {len(pieces)}개 (최대 {len(pieces) * MAX_USES}번) · 누끼 결과 pieces_insect.jpg")


def pick_pieces(want, bg_name):
    """덜 쓴 조각부터 고른다. 바탕과 같은 사진에서 나온 조각은 뺀다."""
    ok = [p for p in pieces if p["uses"] < MAX_USES and p["src"] != bg_name]
    return sorted(ok, key=lambda p: (p["uses"], random.random()))[:want]


# 바탕: 세션을 골고루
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
print(f"바탕 후보: {len(bg_names)}장 (플라스틱 {MAX_PLASTIC}개 이하)")

# ---------- 4. 미리보기 ----------
cells, maps, out_rows = [], [], []
for name in bg_names[:N_PREVIEW]:
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    blocked = [tuple(b[1:]) for b in read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)]
    result, pasted = img.copy(), []
    want = random.randint(*PASTE_PER_IMAGE)
    for p in pick_pieces(want, name):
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
    sess = groups_of[name]
    for j, pp in enumerate(pasted, 1):
        diff = cv2.absdiff(result, pp["before"]).max(axis=2)
        diff = cv2.cvtColor(np.clip(diff.astype(np.int16) * 3, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        title = f"{Path(name).stem} [{sess}] {j}/{len(pasted)} <- {pp['kind']} {pp['piece'].replace('.jpg', '')[7:]} r{pp['rot']}{' f' if pp['flip'] else ''} x{pp['scale']}"
        cells.append(make_cell([zoom(pp["before"], pp["box"]), zoom(result, pp["box"], draw=True),
                                zoom(diff, pp["box"])], title))
        out_rows.append({"background": name, "background_group": sess, "paste_source": pp["piece"], "kind": pp["kind"],
                         "rot": pp["rot"], "flip": pp["flip"], "scale": pp["scale"],
                         "x1": pp["box"][0], "y1": pp["box"][1], "x2": pp["box"][2], "y2": pp["box"][3]})
    thumb = cv2.resize(result, (w // SMALL, h // SMALL), interpolation=cv2.INTER_AREA)
    for pp in pasted:
        bx1, by1, bx2, by2 = [v // SMALL for v in pp["box"]]
        cv2.rectangle(thumb, (bx1 - 6, by1 - 6), (bx2 + 6, by2 + 6), (0, 0, 255), 3)
    maps.append(make_cell([cv2.resize(thumb, (630, int(630 * h / w)))], f"{Path(name).stem} [{sess}] paste x{len(pasted)}"))
    print(f"  {name} [{sess}] {len(pasted)}개 붙임")

# ---------- 5. 저장 ----------
sheets = save_sheets(cells, "sheet_insect_preview")
map_sheets = save_sheets(maps, "map_insect_preview")
pd.DataFrame(out_rows).to_csv(OUT / "insect_preview_params.csv", index=False, encoding="utf-8-sig")
print(f"\n미리보기 사진 {len(maps)}장 · 붙인 벌레 {len(out_rows)}개")
print("모아보기:", sheets, "\n자리 지도:", map_sheets)
print("결과:", "미리보기 완료 ✅" if len(maps) == N_PREVIEW and out_rows else "확인 필요 ❌")
