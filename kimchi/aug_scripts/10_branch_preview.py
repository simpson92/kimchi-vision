# ==================================================================
# 6단계(미리보기): 나뭇가지 Copy-Paste 미리보기
# ------------------------------------------------------------------
# 원리 (기획서 3.2)
#   - 파고추처럼 "따로 떨어진 물건"이라 모양대로만 오려서(누끼) 붙인다.
#   - 재료를 살펴보니 branch 박스 112개(작은 부스러기 제외) 중 대부분이 "솔방울"이고, 막대 모양 가지는 소수다.
#     솔방울은 이미 거의 모든 G11 사진에 들어 있으므로, 붙일 때는 막대 가지를 더 자주 뽑는다(TWIG_SHARE).
#   - 누끼: GrabCut 만 쓰면 솔방울 옆 배추 조각까지 같이 따진다. 그래서 GrabCut 결과에서
#       ① 박스 바깥 바탕보다 DARK 만큼 어두운 곳만 남기고 (가지 · 솔방울은 갈색이라 바탕보다 어둡다)
#       ② 배추 색(노란 초록, 밝은 흰색)은 뺀다 (색상 H ≥ HUE_MAX 또는 밝기 V ≥ V_MAX).
#   - 자동으로 걸러내기: 누끼가 박스 길이의 85% 미만이면(SPAN_MIN) 덜 따진 것으로 보고 버린다.
#     눈으로 보고 버리는 조각은 BAD_PIECES 에 이유와 함께 적는다(배추에 가려 모양이 이상함, 흐릿한 부스러기 등).
#   - 붙이기: 파고추와 같다(feathering, 90도 회전 · 뒤집기 · 크기 0.7~1.3배, 한 장 1~3개, 조각 최대 4번).
#   - 바탕: 플라스틱 2개 이하. 조각이 나온 그 사진에는 같은 조각을 붙이지 않는다.
#
# 이 스크립트는 미리보기라서 학습 폴더(aug/)에는 쓰지 않는다 → aug_v2/preview_branch/
#   - pieces_branch.jpg : 조각 누끼 결과 (어둡게 된 곳 = 버려지는 배경, 초록 USE / 빨강 DROP)
#   - sheet_branch_preview_NN.jpg : 붙이기 전 | 붙인 후 | 바뀐 영역
#   - map_branch_preview_01.jpg : 사진 전체에서 붙인 자리
# 실행: ~/exe_01/.venv/bin/python /mnt/c/Users/user1/Documents/kimchi_data/aug_v2/scripts/10_branch_preview.py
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
OUT = BASE / "aug_v2" / "preview_branch"

SEED = 22
N_PREVIEW = 10
PASTE_PER_IMAGE = (1, 3)
MAX_USES = 4
SCALE_RANGE = (0.7, 1.3)                              # 기획서 3.2 ③
MAX_PLASTIC = 2
BRANCH = 2                                            # 클래스 2 = branch
MIN_SIDE = 60                                         # 긴 변이 60픽셀도 안 되는 부스러기 박스는 재료로 안 씀
GC_ITER = 5                                           # GrabCut 반복 횟수
DARK = 35                                             # 바탕(박스 바깥)보다 35 이상 어두운 곳만 물체로 봄
HUE_MAX = 32                                          # 색상 H 가 32 이상이면 배추의 노란 초록 → 뺌
V_MAX = 135                                           # 밝기 V 가 135 이상이면 밝은 배추 · 트레이 → 뺌
SPAN_MIN = 0.85                                       # 누끼 길이가 박스 긴 변의 85% 미만이면 덜 따진 것
MIN_FILL = 0.08                                       # 누끼 넓이가 박스의 8% 미만이면 너무 가늘어서 버림
CONE_FILL = 0.4                                       # 박스를 40% 이상 채우면 솔방울, 아니면 막대 가지
TWIG_SHARE = 0.6                                      # 붙일 때 막대 가지를 뽑을 확률
FEATHER = 2.0                                         # 가장자리 흐림 정도(픽셀)
INNER = (0.05, 0.08)                                  # 사진 가장자리(트레이 테두리) 피하기: 가로 5% · 세로 8%
SMALL = 4
# 눈으로 확인하고 버리는 조각
BAD_PIECES = {"250411_133724174349.jpg#1": "솔방울이 배추에 반쯤 가려 모양이 이상함",
              "250411_134422867708.jpg#2": "솔방울이 배추에 가려 C 자 모양",
              "250424_110748018790.jpg#1": "솔방울이 배추에 가려 조각남",
              "250424_110907410038.jpg#3": "솔방울 한쪽이 배추에 가려 파임",
              "250424_111020116028.jpg#7": "솔방울 위에 배추가 덮임",
              "250424_111106537338.jpg#4": "솔방울이 배추에 가려 반만 남음",
              "250424_111201206403.jpg#5": "솔방울 위에 배추 조각이 덮임",
              "250424_112004831679.jpg#5": "흐릿한 껍질 부스러기 (가지 모양 아님)",
              "250424_112445358653.jpg#2": "흐릿한 껍질 부스러기 (가지 모양 아님)",
              "250424_111302561521.jpg#1": "흐릿한 껍질 부스러기 (가지 모양 아님)",
              "250424_112256216378.jpg#7": "나무껍질 · 잎 조각이라 가지 모양 아님"}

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
    """GrabCut + "바탕보다 어두움" + "배추 색 아님" 으로 가지 · 솔방울 모양만 오린다.
    돌려주는 것: 조각 사진, 마스크(0/255), 박스 대비 채움 비율, 박스 대비 길이 비율, (보기용 crop, fg)."""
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
    dark = (gray < np.median(gray[inbox == 0]) - DARK).astype(np.uint8)     # ① 바탕보다 어두운 곳
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    notkim = ((hsv[..., 0] < HUE_MAX) & (hsv[..., 2] < V_MAX)).astype(np.uint8)   # ② 배추 색 아님
    fg = cv2.morphologyEx(gc & dark & inbox, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    fg = fill_holes(largest(fg)) & notkim
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    fg = fill_holes(largest(fg))                                   # 솔방울 비늘 사이 밝은 틈도 메움
    ys, xs = np.nonzero(fg)
    if len(xs) == 0:
        return None, None, 0.0, 0.0, (crop, fg)
    fill = fg.sum() / max((x2 - x1) * (y2 - y1), 1)
    span = max(xs.max() - xs.min(), ys.max() - ys.min()) / max(x2 - x1, y2 - y1)
    sx1, sy1, sx2, sy2 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    return (crop[sy1:sy2, sx1:sx2].copy(), fg[sy1:sy2, sx1:sx2] * 255,
            round(float(fill), 2), round(float(span), 2), (crop, fg))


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
for name in listed.loc[listed["branch"] > 0, "file_name"]:
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    for n, (c, *box) in enumerate(read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)):
        if c != BRANCH or max(box[2] - box[0], box[3] - box[1]) < MIN_SIDE:
            continue
        pid = f"{name}#{n}"
        piece, mask, fill, span, (crop, fg) = cut_out(img, box)
        if fill < MIN_FILL:
            why = f"누끼가 박스의 {fill:.0%} 뿐 (너무 가늘거나 안 따짐)"
        elif span < SPAN_MIN:
            why = f"누끼 길이가 박스의 {span:.0%} 뿐 (덜 따짐)"
        else:
            why = BAD_PIECES.get(pid, "")
        kind = "cone" if fill >= CONE_FILL else "twig"
        vis = crop.copy()
        vis[fg == 0] = (vis[fg == 0] * 0.25).astype(np.uint8)       # 버려지는 배경은 어둡게
        vis = cv2.resize(vis, (240, 240))
        col = (0, 0, 255) if why else (0, 200, 0)
        cv2.putText(vis, f"{Path(name).stem[-9:]}#{n}", (4, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 2)
        cv2.putText(vis, f"{'DROP' if why else 'USE'} {kind} f{fill} s{span}", (4, 232),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, col, 2)
        piece_cells.append(vis)
        if why:
            print(f"  조각 버림: {pid} - {why}")
            continue
        pieces.append({"id": pid, "src": name, "kind": kind, "piece": piece, "mask": mask, "uses": 0})
while len(piece_cells) % 10:
    piece_cells.append(np.full_like(piece_cells[0], 255))
rows = [cv2.hconcat(piece_cells[i:i + 10]) for i in range(0, len(piece_cells), 10)]
cv2.imwrite(str(OUT / "pieces_branch.jpg"), cv2.vconcat(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
n_twig = sum(p["kind"] == "twig" for p in pieces)
print(f"가지 조각: {len(pieces)}개 사용 (막대 가지 {n_twig} · 솔방울 {len(pieces) - n_twig}) · 누끼 결과 pieces_branch.jpg")


def pick_pieces(want, bg_name):
    """막대 가지를 TWIG_SHARE 확률로 먼저 뽑고, 덜 쓴 조각부터. 바탕과 같은 사진에서 나온 조각은 뺀다."""
    chosen = []
    for _ in range(want):
        ok = [p for p in pieces if p["uses"] < MAX_USES and p["src"] != bg_name and all(p is not q for q in chosen)]
        if not ok:
            break
        kind = "twig" if random.random() < TWIG_SHARE else "cone"
        pool = [p for p in ok if p["kind"] == kind] or ok             # 그 종류가 다 떨어지면 남은 것에서
        chosen.append(min(pool, key=lambda p: (p["uses"], random.random())))
    return chosen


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
sheets = save_sheets(cells, "sheet_branch_preview")
map_sheets = save_sheets(maps, "map_branch_preview")
pd.DataFrame(out_rows).to_csv(OUT / "branch_preview_params.csv", index=False, encoding="utf-8-sig")
n_twig_pasted = sum(r["kind"] == "twig" for r in out_rows)       # 붙인 것 중 막대 가지 수
print(f"\n미리보기 사진 {len(maps)}장 · 붙인 가지 {len(out_rows)}개 (막대 {n_twig_pasted})")
print("모아보기:", sheets, "\n자리 지도:", map_sheets)
print("결과:", "미리보기 완료 ✅" if len(maps) == N_PREVIEW and out_rows else "확인 필요 ❌")
