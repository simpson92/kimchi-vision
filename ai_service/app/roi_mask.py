"""ROI 배경 가리기 공통 함수 — 21번 확인 · 학습 폴더 변환 · 평가 · 추론이 모두 이 파일 하나를 쓴다.

    from roi_mask import load_cfg, make_mask, apply_roi
    cfg = load_cfg()                      # configs/roi.yaml
    keep = make_mask(img_bgr, cfg)        # True = 김치(남김) · False = 배경(가림)
    out = apply_roi(img_bgr, keep, cfg)   # 배경을 fill 색으로 칠한 사진 (크기 · 라벨 좌표 그대로)
    tiles = make_tiles(keep, cfg)         # 1280 창 나누기 + 김치 창 고르기 (bundle02)
    labels = boxes_in_tile(gt, tile, cfg) # 정답 박스 → 창 좌표 라벨
"""
from pathlib import Path

import cv2
import numpy as np
import yaml

DEFAULT_CFG = Path(__file__).resolve().parents[1] / "configs" / "roi.yaml"


def load_cfg(path=DEFAULT_CFG) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _kernel(px: float):
    k = max(1, int(round(px))) | 1          # 홀수
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))


def make_mask(img: np.ndarray, cfg: dict) -> np.ndarray:
    """원본 크기 bool 마스크 (True = 남길 곳)."""
    H, W = img.shape[:2]
    sc = min(1.0, cfg["work_long_side"] / max(H, W))
    small = cv2.resize(img, (round(W * sc), round(H * sc)), interpolation=cv2.INTER_AREA) if sc < 1 else img
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    m = ((hsv[..., 1] >= cfg["s_min"]) & (hsv[..., 2] >= cfg["v_min"])).astype(np.uint8) * 255

    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, _kernel(cfg["open_px"] * sc))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, _kernel(cfg["close_px"] * sc))

    # 구멍 메우기: 테두리에서 바깥 배경을 채운 뒤, 남은 0 = 덩어리 안 구멍
    pad = cv2.copyMakeBorder(m, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    cv2.floodFill(pad, None, (0, 0), 255)
    m = m | cv2.bitwise_not(pad)[1:-1, 1:-1]

    # 작은 조각 버리기
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    big = np.where(stats[1:, cv2.CC_STAT_AREA] >= cfg["min_area_ratio"] * m.size)[0] + 1
    m = np.isin(lab, big).astype(np.uint8) * 255

    m = cv2.dilate(m, _kernel(cfg["margin_px"] * sc))
    if sc < 1:
        m = cv2.resize(m, (W, H), interpolation=cv2.INTER_NEAREST)
    return m > 0


def apply_roi(img: np.ndarray, keep: np.ndarray, cfg: dict) -> np.ndarray:
    out = img.copy()
    out[~keep] = cfg["fill_bgr"]
    return out


def masked_ratio(keep: np.ndarray, box) -> float:
    """박스(x1, y1, x2, y2) 안에서 가려지는 비율 (0~1)."""
    H, W = keep.shape
    x1, y1 = max(0, int(box[0])), max(0, int(box[1]))
    x2, y2 = min(W, int(np.ceil(box[2]))), min(H, int(np.ceil(box[3])))
    if x2 <= x1 or y2 <= y1:
        return 0.0
    return 1.0 - float(keep[y1:y2, x1:x2].mean())


# ---------- 창(타일) 나누기 ----------
def _starts(length: int, tile: int, stride: int):
    if length <= tile:
        return [0]
    s = list(range(0, length - tile, stride))
    s.append(length - tile)                 # 마지막 창은 끝에 맞춤
    return sorted(set(s))


def make_tiles(keep: np.ndarray, cfg: dict):
    """모든 창 [(x1, y1, x2, y2, 김치비율, 남김여부)] (원본 좌표)."""
    H, W = keep.shape
    t = cfg["tile"]
    stride = max(1, int(t * (1 - cfg["overlap"])))
    out = []
    for y in _starts(H, t, stride):
        for x in _starts(W, t, stride):
            x2, y2 = min(W, x + t), min(H, y + t)
            r = float(keep[y:y2, x:x2].mean())
            out.append((x, y, x2, y2, r, r >= cfg["min_kimchi_ratio"]))
    return out


def boxes_in_tile(boxes, tile, cfg):
    """정답 [(cls, (x1,y1,x2,y2))] → 창 안 라벨 [(cls, 창 좌표 박스, 들어온 비율)] (box_keep_ratio 이상만)."""
    tx1, ty1, tx2, ty2 = tile[:4]
    out = []
    for c, (x1, y1, x2, y2) in boxes:
        ix1, iy1, ix2, iy2 = max(x1, tx1), max(y1, ty1), min(x2, tx2), min(y2, ty2)
        if ix2 <= ix1 or iy2 <= iy1:
            continue
        r = (ix2 - ix1) * (iy2 - iy1) / max(1e-9, (x2 - x1) * (y2 - y1))
        if r >= cfg["box_keep_ratio"]:
            out.append((c, (ix1 - tx1, iy1 - ty1, ix2 - tx1, iy2 - ty1), r))
    return out
