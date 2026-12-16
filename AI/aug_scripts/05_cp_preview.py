# ==================================================================
# 4단계(미리보기): 갈변 Copy-Paste 미리보기 10장
# ------------------------------------------------------------------
# 원리 (기획서 3.1.2)
#   - 갈변 박스에서 "갈변 얼룩"만 오려서, 다른 사진의 김치 조각 위에 붙인다.
#   - 그냥 붙이면 스티커처럼 테두리가 보이고, 모델이 그 테두리를 갈변의 단서로 외울 수 있다.
#     그래서 cv2.seamlessClone 을 쓴다. 이 기능은 붙일 조각의 "색 자체"가 아니라
#     "밝기가 변하는 모양(기울기)"만 가져와서, 붙일 자리의 색에 맞춰 다시 계산한다.
#     → 얼룩의 모양과 "주변보다 어둡다"는 성질은 남고, 색 · 밝기는 새 자리에 맞춰진다.
#
# 규칙
#   - 재료(오릴 갈변): 실제 학습 80장 안의 갈변 박스만. 아주 옅은 갈변([22])과
#     라벨 확인이 필요한 사진 3장(결정 10)은 뺀다.
#   - 바탕(붙일 사진): 실제 학습 80장 중 플라스틱 2개 이하 사진 (기획서 2.5). 재료와 같은 사진은 제외.
#   - 붙이는 곳: 김치 조각 위에만. 빈 트레이 · 다른 이물 박스 · 사진 가장자리는 피한다.
#   - 한 장에 갈변 1~3개, 같은 갈변 조각은 최대 4번, 매번 회전 · 뒤집기 · 크기를 다르게.
#   - 라벨: 원래 라벨은 그대로 두고, 붙인 갈변 박스를 한 줄씩 추가한다.
#
# 이 스크립트는 "미리보기"라서 학습 폴더(aug/)에는 아무것도 쓰지 않는다.
# 결과: aug_v2/preview_cp/ 에 모아보기 + 붙인 자리 지도 + 변경값 CSV
# 실행: ~/exe_01/.venv/bin/python /mnt/c/Users/user1/Documents/kimchi_data/aug_v2/scripts/05_cp_preview.py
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
OUT = BASE / "aug_v2" / "preview_cp"                  # 미리보기 전용 폴더

SEED = 7
N_PREVIEW = 10                                        # 미리보기 사진 수
PASTE_PER_IMAGE = (1, 3)                              # 한 장에 붙일 갈변 개수 범위
MAX_USES = 4                                          # 같은 갈변 조각 최대 사용 횟수
SCALE_RANGE = (0.8, 1.2)                              # 크기 배율
MAX_PLASTIC = 2                                       # 바탕 사진 조건: 플라스틱 2개 이하
BROWNING = 5
DARK_THRESHOLD = 15                                   # 얼룩 찾기 기준 (HSV 와 같은 값)

# 김치(배추) 영역 찾기 기준: 트레이는 회색이라 채도(S)가 낮고, 배추는 연두 · 노란빛이라 채도가 있다
KIMCHI_H = (15, 50)                                   # OpenCV 색상(0~179) 중 노랑 ~ 연두
KIMCHI_S_MIN = 70                                     # 이보다 채도가 낮으면 트레이로 본다 (G11 트레이는 배추 옆이 초록빛으로 물들어 S 40~60 → 70 으로 올림)
KIMCHI_RATIO = 0.85                                   # 붙일 자리(여유 포함)의 85% 이상이 김치여야 함
SMALL = 4                                             # 김치 지도는 1/4 크기로 계산 (속도)
KEEP_RATIO = 0.5                                      # 붙인 뒤 얼룩이 원래의 50% 이상 다시 찾아져야 통과 (너무 흐려지면 다른 자리)
KEEP_MAX = 1.5                                        # 원래의 1.5배보다 넓게 어두워지면 "그림자 얼룩"으로 보고 다른 자리
TRIES = 6                                             # 조각 하나당 자리 찾기 최대 시도 횟수

EXCLUDE_SRC = {"250411_133144794149.jpg"}             # [22] 아주 옅은 갈변
LABEL_CHECK = {"250411_133415890554.jpg",             # 결정 10: 라벨 확인이 필요한 사진
               "250424_112139655659.jpg",             #  → 팀 확인 전까지 재료에서 뺀다
               "250411_134156935624.jpg"}

random.seed(SEED)
np.random.seed(SEED)


# ---------- 2. 도구 함수 ----------
def odd(n, lo=3, hi=255):
    """블러 크기는 홀수여야 해서, n 을 lo~hi 사이 홀수로 맞춘다."""
    n = int(min(max(n, lo), hi))
    return n if n % 2 else n + 1


def read_labels(lbl_path, w, h):
    """YOLO 라벨 전체를 (클래스, x1, y1, x2, y2) 픽셀 좌표 목록으로 읽는다."""
    out = []
    for line in lbl_path.read_text().splitlines():
        p = line.split()
        if len(p) != 5:
            continue
        c, cx, cy, bw, bh = int(p[0]), *map(float, p[1:])
        out.append((c, int((cx - bw / 2) * w), int((cy - bh / 2) * h),
                    int((cx + bw / 2) * w), int((cy + bh / 2) * h)))
    return out


def spot_mask_in_box(gray_all, box):
    """박스 안에서 주변보다 어두운 픽셀(갈변 얼룩)만 1 로 표시한다. (02 · 03 스크립트와 같은 방법)"""
    h, w = gray_all.shape
    x1, y1, x2, y2 = box
    bw, bh = x2 - x1, y2 - y1
    pad = max(bw, bh) // 2
    rx1, ry1, rx2, ry2 = max(x1 - pad, 0), max(y1 - pad, 0), min(x2 + pad, w), min(y2 + pad, h)
    gray = gray_all[ry1:ry2, rx1:rx2]
    bg = cv2.medianBlur(gray, odd(max(bw, bh), 15, 255))          # 얼룩을 지운 배경 밝기
    spot = ((bg.astype(np.int16) - gray.astype(np.int16)) > DARK_THRESHOLD).astype(np.uint8)
    return spot[y1 - ry1:y2 - ry1, x1 - rx1:x2 - rx1]             # 박스 크기로 잘라서 돌려줌


def cut_piece(img, box):
    """갈변 조각 하나를 오린다: 조각 사진 + 붙일 모양(마스크) + 조각 안의 박스 위치."""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    spot = spot_mask_in_box(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), box)
    pad = max(6, max(x2 - x1, y2 - y1) // 6)                      # seamlessClone 은 마스크 둘레에 여유가 필요
    px1, py1, px2, py2 = max(x1 - pad, 0), max(y1 - pad, 0), min(x2 + pad, w), min(y2 + pad, h)
    piece = img[py1:py2, px1:px2].copy()
    mask = np.zeros(piece.shape[:2], np.uint8)
    mask[y1 - py1:y2 - py1, x1 - px1:x2 - px1] = spot * 255
    # 얼룩 둘레를 조금 넓혀서, 얼룩 가장자리의 "밝기 변화"까지 함께 가져가게 한다
    mask = cv2.dilate(mask, np.ones((5, 5), np.uint8), iterations=2)
    boxmask = np.zeros(piece.shape[:2], np.uint8)                 # 라벨 박스도 같이 돌리려고 그림으로 만들어 둠
    boxmask[y1 - py1:y2 - py1, x1 - px1:x2 - px1] = 255
    return piece, mask, boxmask, int(spot.sum())


def transform(piece, mask, boxmask, k, flip, scale):
    """90도 단위 회전(k번) · 좌우 뒤집기 · 크기 조절을 세 장에 똑같이 적용한다.
    90도 단위라서 박스가 기울지 않고, 라벨 박스가 커지지 않는다."""
    outs = []
    for i, a in enumerate((piece, mask, boxmask)):
        a = np.rot90(a, k)
        if flip:
            a = np.fliplr(a)
        a = np.ascontiguousarray(a)
        nw, nh = max(int(a.shape[1] * scale), 8), max(int(a.shape[0] * scale), 8)
        interp = cv2.INTER_LINEAR if i == 0 else cv2.INTER_NEAREST   # 마스크는 0/255 를 유지
        outs.append(cv2.resize(a, (nw, nh), interpolation=interp))
    return outs


def kimchi_map(img):
    """1/4 크기 김치 지도: 배추(연두 · 노랑, 채도 있음)=1, 트레이(회색)=0."""
    small = cv2.resize(img, (img.shape[1] // SMALL, img.shape[0] // SMALL), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    m = ((hsv[..., 0] >= KIMCHI_H[0]) & (hsv[..., 0] <= KIMCHI_H[1]) & (hsv[..., 1] >= KIMCHI_S_MIN)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))   # 배추 잎맥 사이 작은 구멍 메우기
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))    # 작은 점(잡음) 지우기
    return m


def find_spot(kmap, w, h, mw, mh, blocked):
    """조각(mw × mh)을 놓을 중심점을 찾는다. 김치 위 · 다른 박스와 안 겹침 · 가장자리 피하기."""
    margin = max(mw, mh) // 2                                      # 조각 둘레 여유 (이 범위까지 김치여야 함)
    ys, xs = np.nonzero(kmap)
    if len(xs) == 0:
        return None
    for _ in range(300):                                          # 김치 픽셀 중에서 무작위로 300번 시도
        j = random.randrange(len(xs))
        cx, cy = xs[j] * SMALL + SMALL // 2, ys[j] * SMALL + SMALL // 2
        x1, y1 = cx - mw // 2 - margin, cy - mh // 2 - margin
        x2, y2 = x1 + mw + 2 * margin, y1 + mh + 2 * margin
        if x1 < 10 or y1 < 10 or x2 > w - 10 or y2 > h - 10:
            continue                                              # 사진 가장자리
        if any(not (x2 < b[0] or x1 > b[2] or y2 < b[1] or y1 > b[3]) for b in blocked):
            continue                                              # 기존 이물 박스 · 먼저 붙인 갈변과 겹침
        sub = kmap[y1 // SMALL:y2 // SMALL, x1 // SMALL:x2 // SMALL]
        if sub.size and sub.mean() >= KIMCHI_RATIO:
            return cx, cy
    return None


def paste(dst, piece, mask, boxmask, center):
    """seamlessClone 으로 붙이고, 붙인 갈변 박스의 위치(x1, y1, x2, y2)를 돌려준다."""
    out = cv2.seamlessClone(piece, dst, mask, center, cv2.NORMAL_CLONE)
    # OpenCV 는 "마스크가 차지하는 사각형"의 가운데를 center 에 맞춘다 → 박스 위치를 똑같이 계산
    inner = mask.copy()
    inner[0, :] = inner[-1, :] = inner[:, 0] = inner[:, -1] = 0
    mx, my, mw, mh = cv2.boundingRect(inner)
    ox, oy = center[0] - mw // 2 - mx, center[1] - mh // 2 - my
    bx, by, bw, bh = cv2.boundingRect(boxmask)
    return out, (bx + ox, by + oy, bx + bw + ox, by + bh + oy)


def zoom(img, box, size=420, draw=False):
    """박스 주변(박스의 3배)을 잘라 확대한다."""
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


def save_sheets(cells, prefix, per_sheet=10):
    names = []
    for k in range(0, len(cells), per_sheet):
        part = cells[k:k + per_sheet]
        while len(part) % 2:
            part.append(np.full_like(part[0], 255))
        sheet = cv2.vconcat([cv2.hconcat(part[i:i + 2]) for i in range(0, len(part), 2)])
        path = OUT / f"{prefix}_{k // per_sheet + 1:02d}.jpg"
        cv2.imwrite(str(path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 90])
        names.append(path.name)
    return names


# ---------- 3. 재료(갈변 조각)와 바탕 사진 고르기 ----------
listed = pd.read_csv(LIST_CSV, encoding="utf-8-sig")
groups_of = dict(listed[["file_name", "capture_group"]].values)

pieces = []                                                       # 갈변 조각 목록
for name in listed.loc[listed["disease_browning"] > 0, "file_name"]:
    if name in EXCLUDE_SRC or name in LABEL_CHECK:
        continue
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    for n, (c, *box) in enumerate(read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)):
        if c != BROWNING:
            continue
        piece, mask, boxmask, spot_px = cut_piece(img, box)
        if (mask > 0).sum() < 100:                                # 얼룩이 안 잡히는 조각은 건너뜀
            print(f"  건너뜀(얼룩 못 찾음): {name}#{n}")
            continue
        pieces.append({"id": f"{name}#{n}", "src": name, "piece": piece, "mask": mask,
                       "boxmask": boxmask, "spot_px": spot_px, "uses": 0})
print(f"갈변 조각: {len(pieces)}개 (최대 {len(pieces) * MAX_USES}번 붙일 수 있음)")

bg = listed[(listed["plastic_stone_metal"] <= MAX_PLASTIC)]
# 세션을 골고루: 세션별로 섞은 뒤 돌아가며 줄 세운다 (G11 에만 몰리지 않게)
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

# ---------- 4. 미리보기 만들기 ----------
OUT.mkdir(parents=True, exist_ok=True)
cells, maps, rows = [], [], []
made = 0
n_faint = 0                                                       # 흐려져서 다시 시도한 횟수
for name in bg_names:
    if made >= N_PREVIEW:
        break
    img = cv2.imread(str(SRC_IMG / name))
    h, w = img.shape[:2]
    labels = read_labels(SRC_LBL / (Path(name).stem + ".txt"), w, h)
    kmap = kimchi_map(img)
    blocked = [tuple(b[1:]) for b in labels]                       # 기존 이물 박스 자리는 피한다
    result = img.copy()
    pasted = []
    want = random.randint(*PASTE_PER_IMAGE)
    # 덜 쓴 조각부터, 바탕과 다른 사진에서 온 조각만
    cands = sorted([p for p in pieces if p["src"] != name and p["uses"] < MAX_USES],
                   key=lambda p: (p["uses"], random.random()))
    for p in cands:
        if len(pasted) >= want:
            break
        k, flip, scale = random.randint(0, 3), random.random() < 0.5, round(random.uniform(*SCALE_RANGE), 2)
        piece, mask, boxmask = transform(p["piece"], p["mask"], p["boxmask"], k, flip, scale)
        need = p["spot_px"] * scale * scale * KEEP_RATIO          # 붙인 뒤 다시 찾아져야 할 얼룩 픽셀 수
        for _ in range(TRIES):
            spot = find_spot(kmap, w, h, piece.shape[1], piece.shape[0], blocked)
            if spot is None:
                break                                             # 이 조각이 들어갈 김치 자리가 없음 → 다음 조각
            trial, box = paste(result, piece, mask, boxmask, spot)
            # 눈에 보이는지 검사: 같은 얼룩 찾기로 붙이기 전/후를 비교해서, 새로 생긴 얼룩 픽셀을 센다
            gain = int(spot_mask_in_box(cv2.cvtColor(trial, cv2.COLOR_BGR2GRAY), box).sum()) - \
                   int(spot_mask_in_box(cv2.cvtColor(result, cv2.COLOR_BGR2GRAY), box).sum())
            if need <= gain <= need / KEEP_RATIO * KEEP_MAX:
                pasted.append({"piece": p["id"], "rot": k * 90, "flip": flip, "scale": scale, "box": box,
                               "before": result, "keep": round(gain / max(p["spot_px"] * scale * scale, 1), 2)})
                result = trial
                blocked.append(box)
                p["uses"] += 1
                break
            n_faint += 1                                          # 너무 흐려지거나 넓게 번짐 → 다른 자리에서 다시
    if not pasted:
        print(f"  {name}: 붙일 김치 자리를 못 찾아 건너뜀")
        continue
    made += 1
    sess = groups_of[name]
    for j, pp in enumerate(pasted, 1):
        diff = cv2.absdiff(result, pp["before"]).max(axis=2)
        diff = cv2.cvtColor(np.clip(diff.astype(np.int16) * 6, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        title = f"{Path(name).stem} [{sess}] {j}/{len(pasted)} <- {pp['piece'][:19]} r{pp['rot']}{' f' if pp['flip'] else ''} x{pp['scale']} keep{pp['keep']}"
        cells.append(make_cell([zoom(pp["before"], pp["box"]), zoom(result, pp["box"], draw=True),
                                zoom(diff, pp["box"])], title))
        rows.append({"background": name, "background_group": sess, "paste_source": pp["piece"],
                     "rot": pp["rot"], "flip": pp["flip"], "scale": pp["scale"], "keep": pp["keep"],
                     "x1": pp["box"][0], "y1": pp["box"][1], "x2": pp["box"][2], "y2": pp["box"][3]})
    # 붙인 자리 지도: 사진 전체를 줄이고, 김치 영역은 초록 · 붙인 갈변은 빨간 박스로 표시
    thumb = cv2.resize(result, (w // SMALL, h // SMALL), interpolation=cv2.INTER_AREA)
    tint = thumb.copy()
    tint[kmap == 1] = (0, 200, 0)
    thumb = cv2.addWeighted(thumb, 0.7, tint, 0.3, 0)
    for pp in pasted:
        x1, y1, x2, y2 = [v // SMALL for v in pp["box"]]
        cv2.rectangle(thumb, (x1 - 6, y1 - 6), (x2 + 6, y2 + 6), (0, 0, 255), 3)
    maps.append(make_cell([cv2.resize(thumb, (630, int(630 * h / w)))], f"{Path(name).stem} [{sess}] paste x{len(pasted)}"))
    print(f"  {name} [{sess}] {len(pasted)}개 붙임")

# ---------- 5. 저장 ----------
sheets = save_sheets(cells, "sheet_cp_preview")
map_sheets = save_sheets(maps, "map_cp_preview", per_sheet=10)
pd.DataFrame(rows).to_csv(OUT / "cp_preview_params.csv", index=False, encoding="utf-8-sig")
print(f"\n미리보기 사진 {made}장 · 붙인 갈변 {len(rows)}개 · 흐려짐·번짐으로 다시 시도 {n_faint}번")
print("모아보기:", sheets, "\n자리 지도:", map_sheets)
print("조각별 사용 횟수:", {p["id"][:19]: p["uses"] for p in pieces if p["uses"]})
print("결과:", "미리보기 완료 ✅" if made == N_PREVIEW else f"확인 필요 ❌ ({made}/{N_PREVIEW}장)")
