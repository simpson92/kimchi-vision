# ==================================================================
# 5단계(미리보기): 파고추 Copy-Paste 미리보기
# ------------------------------------------------------------------
# 원리 (기획서 3.2)
#   - 파 조각은 갈변과 달리 "따로 떨어진 물건"이다. 그래서 박스를 통째로 오리지 않고,
#     파 모양대로만 오려낸다(누끼). 박스 안의 트레이 · 배추까지 같이 오리면 그 배경도 정답처럼 배운다.
#   - 누끼 방법: 기획서는 SAM 을 적었지만, 이 PC 에는 SAM 모델이 없어서 OpenCV 의 GrabCut 을 쓴다.
#     GrabCut 은 "박스 바깥 = 확실한 배경"이라는 힌트로 색 분포를 배워서, 박스 안을 물체 / 배경으로 나눈다.
#   - 붙이기: 갈변과 달리 seamlessClone 을 쓰지 않는다. seamlessClone 은 색을 바탕에 맞춰 바꿔서
#     진한 초록 파가 연하게 변해 버린다. 대신 마스크 가장자리만 살짝 흐리게(feathering) 해서 섞는다.
#
# 규칙
#   - 재료: 실제 80장 안 파고추 사진 4장(G01) · 박스 20개. 누끼가 잘못된 조각은 버린다(기획서 ① 주의점).
#   - 바탕: 실제 80장 중 플라스틱 2개 이하, 재료와 다른 사진. 세션을 섞는다.
#   - 변형: 좌우 뒤집기 · 90도 단위 회전 · 크기 0.7~1.3배. 한 장에 1~3개, 같은 조각 최대 4번.
#   - 붙이는 곳: 트레이 안쪽 어디든(배추 위 · 빈 트레이 모두 실제로 있는 모습). 기존 이물 박스와 겹치지 않게.
#   - 라벨: 원래 라벨 + 붙인 파 모양의 박스(클래스 6).
#
# 이 스크립트는 미리보기라서 학습 폴더(aug/)에는 쓰지 않는다 → aug_v2/preview_pepper/
#   - pieces_pepper.jpg : 조각 20개의 누끼 결과 (어둡게 된 곳 = 버려지는 배경)
#   - sheet_pepper_preview_NN.jpg : 붙이기 전 | 붙인 후 | 바뀐 영역
#   - map_pepper_preview_01.jpg : 사진 전체에서 붙인 자리
# 실행: ~/exe_01/.venv/bin/python /mnt/c/Users/user1/Documents/kimchi_data/aug_v2/scripts/08_pepper_preview.py
# ==================================================================

import os
import random
from pathlib import Path
import cv2
import numpy as np
import pandas as pd

# ---------- 1. 경로와 설정 ----------
BASE = Path(os.environ.get("KIMCHI_BASE", "/mnt/c/Users/user1/Documents/kimchi_data"))
SRC_IMG = BASE / "aug_v2" / "train_real" / "images"
SRC_LBL = BASE / "aug_v2" / "train_real" / "labels"
LIST_CSV = BASE / "data_v3" / "train_real_v3.csv"
OUT = BASE / "aug_v2" / "preview_pepper"

SEED = 42
N_PREVIEW = 10
PASTE_PER_IMAGE = (1, 3)
MAX_USES = 4
SCALE_RANGE = (0.7, 1.3)                              # 기획서 3.2 ③
MAX_PLASTIC = 2
PEPPER = 5 + 1                                        # 클래스 6 = green_onion_pepper
GC_ITER = 8                                           # GrabCut 반복 횟수
MIN_FILL = 0.3                                        # 누끼가 박스의 30% 도 안 되면 "덜 딴" 것으로 보고 버림
FEATHER = 2.0                                         # 가장자리 흐림 정도(픽셀)
INNER = (0.05, 0.08)                                  # 사진 가장자리(트레이 테두리) 피하기: 가로 5% · 세로 8%
SMALL = 4
# 눈으로 확인하고 버리는 조각 (누끼에 배추가 같이 따짐 / 파가 배추에 가려짐)
BAD_PIECES = {"250410_144403911987.jpg#2": "파가 배추 사이에 섞여 배추까지 같이 따짐",
              "250410_144449962356.jpg#3": "배추가 파 위를 덮고 있어 배추까지 같이 따짐",
              "250410_144532010108.jpg#3": "배추가 파 위를 덮고 있음",
              "250410_144532010108.jpg#4": "배추 조각이 같이 따짐"}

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


def cut_out(img, box):
    """GrabCut 으로 박스 안의 파 모양만 오린다. 돌려주는 것: 조각 사진, 마스크(0/255), 박스 대비 채움 비율."""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    pad = max(x2 - x1, y2 - y1) // 2                              # 박스 바깥 여유 = "확실한 배경" 힌트
    rx1, ry1, rx2, ry2 = max(x1 - pad, 0), max(y1 - pad, 0), min(x2 + pad, w), min(y2 + pad, h)
    crop = img[ry1:ry2, rx1:rx2].copy()
    m = np.zeros(crop.shape[:2], np.uint8)
    cv2.grabCut(crop, m, (x1 - rx1, y1 - ry1, x2 - x1, y2 - y1), np.zeros((1, 65)), np.zeros((1, 65)),
                GC_ITER, cv2.GC_INIT_WITH_RECT)
    fg = ((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD)).astype(np.uint8)
    k, lab, st, _ = cv2.connectedComponentsWithStats(fg)          # 제일 큰 덩어리만 남김 (부스러기 제거)
    if k > 1:
        fg = (lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))   # 작은 구멍 메우기
    fill = fg.sum() / max((x2 - x1) * (y2 - y1), 1)
    ys, xs = np.nonzero(fg)                                       # 마스크에 딱 맞게 다시 자르기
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
for name in listed.loc[listed["green_onion_pepper"] > 0, "file_name"]:
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    for n, (c, *box) in enumerate(read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)):
        if c != PEPPER:
            continue
        pid = f"{name}#{n}"
        piece, mask, fill, (crop, fg) = cut_out(img, box)
        if fill < MIN_FILL:
            why = f"누끼가 박스의 {fill:.0%} 뿐 (덜 따짐)"
        else:
            why = BAD_PIECES.get(pid, "")
        vis = crop.copy()
        vis[fg == 0] = (vis[fg == 0] * 0.25).astype(np.uint8)       # 버려지는 배경은 어둡게
        vis = cv2.resize(vis, (300, 300))
        cv2.putText(vis, f"{Path(name).stem[-6:]}#{n} fill{fill}", (5, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (0, 0, 255) if why else (0, 200, 0), 2)
        cv2.putText(vis, "DROP" if why else "USE", (5, 290), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                    (0, 0, 255) if why else (0, 200, 0), 2)
        piece_cells.append(vis)
        if why:
            print(f"  조각 버림: {pid} - {why}")
            continue
        pieces.append({"id": pid, "src": name, "piece": piece, "mask": mask, "uses": 0})
rows = [cv2.hconcat(piece_cells[i:i + 5]) for i in range(0, len(piece_cells), 5)]
cv2.imwrite(str(OUT / "pieces_pepper.jpg"), cv2.vconcat(rows), [cv2.IMWRITE_JPEG_QUALITY, 90])
print(f"파 조각: {len(pieces)}개 사용 (최대 {len(pieces) * MAX_USES}번) · 누끼 결과 pieces_pepper.jpg")

# 바탕: 세션을 골고루
bg = listed[(listed["plastic_stone_metal"] <= MAX_PLASTIC) & (listed["green_onion_pepper"] == 0)]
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
print(f"바탕 후보: {len(bg_names)}장 (플라스틱 {MAX_PLASTIC}개 이하, 파고추 사진 제외)")

# ---------- 4. 미리보기 ----------
cells, maps, out_rows = [], [], []
for name in bg_names[:N_PREVIEW]:
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    blocked = [tuple(b[1:]) for b in read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)]
    result, pasted = img.copy(), []
    want = random.randint(*PASTE_PER_IMAGE)
    cands = sorted([p for p in pieces if p["uses"] < MAX_USES], key=lambda p: (p["uses"], random.random()))
    for p in cands[:want]:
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
        pasted.append({"piece": p["id"], "rot": k * 90, "flip": flip, "scale": scale, "box": box, "before": before})
    sess = groups_of[name]
    for j, pp in enumerate(pasted, 1):
        diff = cv2.absdiff(result, pp["before"]).max(axis=2)
        diff = cv2.cvtColor(np.clip(diff.astype(np.int16) * 3, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        title = f"{Path(name).stem} [{sess}] {j}/{len(pasted)} <- {pp['piece'].replace('.jpg', '')[7:]} r{pp['rot']}{' f' if pp['flip'] else ''} x{pp['scale']}"
        cells.append(make_cell([zoom(pp["before"], pp["box"]), zoom(result, pp["box"], draw=True),
                                zoom(diff, pp["box"])], title))
        out_rows.append({"background": name, "background_group": sess, "paste_source": pp["piece"],
                         "rot": pp["rot"], "flip": pp["flip"], "scale": pp["scale"],
                         "x1": pp["box"][0], "y1": pp["box"][1], "x2": pp["box"][2], "y2": pp["box"][3]})
    thumb = cv2.resize(result, (w // SMALL, h // SMALL), interpolation=cv2.INTER_AREA)
    for pp in pasted:
        bx1, by1, bx2, by2 = [v // SMALL for v in pp["box"]]
        cv2.rectangle(thumb, (bx1 - 6, by1 - 6), (bx2 + 6, by2 + 6), (0, 0, 255), 3)
    maps.append(make_cell([cv2.resize(thumb, (630, int(630 * h / w)))], f"{Path(name).stem} [{sess}] paste x{len(pasted)}"))
    print(f"  {name} [{sess}] {len(pasted)}개 붙임")

# ---------- 5. 저장 ----------
sheets = save_sheets(cells, "sheet_pepper_preview")
map_sheets = save_sheets(maps, "map_pepper_preview")
pd.DataFrame(out_rows).to_csv(OUT / "pepper_preview_params.csv", index=False, encoding="utf-8-sig")
print(f"\n미리보기 사진 {len(maps)}장 · 붙인 파 {len(out_rows)}개")
print("모아보기:", sheets, "\n자리 지도:", map_sheets)
print("결과:", "미리보기 완료 ✅" if len(maps) == N_PREVIEW and out_rows else "확인 필요 ❌")
