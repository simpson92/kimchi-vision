"""슬라이드 16 '같은 사진, 640 vs 1280' 4칸 이미지 만들기 (발표용 · 1회성).

사용법 (prj08 폴더 · venv 켠 뒤):
    python make_slide16_panels.py

결과: demo/slide16/ 에 ①원본 ②정답 ③640 ④1280 PNG 4장 (모두 같은 영역을 확대)
※ demo/ 는 Git 제외 폴더 (회사 데이터) · 이 결과로 모델을 바꾸거나 다시 학습하지 않음
"""
from pathlib import Path
from PIL import Image, ImageDraw
from ultralytics import YOLO

NAME = "250411_141809689183"                       # 슬라이드에 적힌 Val 사진
IMG = Path("data/yolo/images/val") / f"{NAME}.jpg"
GT_TXT = Path("data/yolo/labels/val") / f"{NAME}.txt"
MODELS = {                                         # 칸 이름: (가중치, 입력 크기) - 평가 때와 같은 조건
    "3_640": ("models/baseline/baseline_best.pt", 640),
    "4_1280": ("models/improved/exp001_best.pt", 1280),
}
CONF, IOU_MATCH = 0.25, 0.5                        # 11 · 15 평가와 같은 기준 (conf 0.25 · IoU 0.5 · 같은 Class)
GREEN, RED, YELLOW = (0, 200, 70), (230, 40, 40), (255, 200, 0)   # 13_failure_images.py 와 같은 색
OUT = Path("demo/slide16")
MARGIN = 0.35        # 이물들을 감싼 영역 바깥 여백 (영역 크기의 35%)
OUT_W = 1200         # 저장 너비(px) · 4칸 모두 같은 크기
MIN_BOX = 28         # 화면에 그릴 박스의 최소 크기(px) · 작은 이물도 보이게


def yolo_to_px(xc, yc, w, h, W, H):
    """YOLO 정규화 좌표 → 픽셀 (x1, y1, x2, y2)"""
    return ((xc - w / 2) * W, (yc - h / 2) * H, (xc + w / 2) * W, (yc + h / 2) * H)


def iou(a, b):
    """두 박스의 겹침 비율 (0~1)"""
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def matched_gt(gts, preds):
    """같은 Class · IoU 0.5 이상으로 짝지어진 정답 번호 집합 (한 예측은 한 정답만)"""
    found = set()
    for pc, pb in sorted(preds, key=lambda t: -t[1][4]):   # 확신도 높은 예측부터
        best, best_i = 0.0, None
        for gi, (gc, gb) in enumerate(gts):
            if gi in found or gc != pc:
                continue
            v = iou(gb, pb[:4])
            if v > best:
                best, best_i = v, gi
        if best_i is not None and best >= IOU_MATCH:
            found.add(best_i)
    return found


def main():
    img = Image.open(IMG).convert("RGB")
    W, H = img.size

    # 정답 읽기: [(class, (x1, y1, x2, y2)), ...]
    gts = []
    for line in GT_TXT.read_text(encoding="utf-8").split("\n"):
        if line.strip():
            c, xc, yc, w, h = line.split()
            gts.append((int(c), yolo_to_px(float(xc), float(yc), float(w), float(h), W, H)))

    # 두 모델로 예측: [(class, (x1, y1, x2, y2, conf)), ...]
    preds = {}
    for key, (weight, imgsz) in MODELS.items():
        r = YOLO(weight).predict(str(IMG), conf=CONF, imgsz=imgsz, verbose=False)[0]
        preds[key] = [(int(c), (*b, s)) for c, s, b in
                      zip(r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxy.tolist())]

    # 확대 영역: 정답 + 모든 예측을 감싸는 사각형 + 여백 (4칸 모두 같은 영역)
    boxes = [b for _, b in gts] + [b[:4] for p in preds.values() for _, b in p]
    x1, y1 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x2, y2 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    mx, my = (x2 - x1) * MARGIN + 40, (y2 - y1) * MARGIN + 40
    crop = (max(0, x1 - mx), max(0, y1 - my), min(W, x2 + mx), min(H, y2 + my))
    scale = OUT_W / (crop[2] - crop[0])
    lw = 4                                          # 확대 후 선 두께(px)

    def panel(draw_fn, name):
        """같은 영역을 잘라 확대한 뒤, 박스를 확대된 좌표로 그려 저장"""
        p = img.crop(tuple(int(v) for v in crop))
        p = p.resize((OUT_W, int(p.height * scale)), Image.LANCZOS)
        d = ImageDraw.Draw(p)
        def to(b):
            # 확대 좌표로 바꾸고, 너무 작은 박스는 최소 MIN_BOX px 로 키워서 화면에서 보이게 (중심은 그대로)
            r = [(b[0] - crop[0]) * scale, (b[1] - crop[1]) * scale,
                 (b[2] - crop[0]) * scale, (b[3] - crop[1]) * scale]
            cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            hw, hh = max((r[2] - r[0]) / 2, MIN_BOX / 2), max((r[3] - r[1]) / 2, MIN_BOX / 2)
            return [cx - hw, cy - hh, cx + hw, cy + hh]
        draw_fn(d, to)
        OUT.mkdir(parents=True, exist_ok=True)
        p.save(OUT / f"{name}.png")
        print("저장:", OUT / f"{name}.png")

    pad = 6   # 정답 · 놓침 박스는 예측 박스보다 조금 크게 (겹쳐도 구분되게)
    grow = lambda r: [r[0] - pad, r[1] - pad, r[2] + pad, r[3] + pad]

    panel(lambda d, to: None, "1_원본")
    panel(lambda d, to: [d.rectangle(grow(to(b)), outline=GREEN, width=lw) for _, b in gts], "2_정답")
    for key, p in preds.items():
        found = matched_gt(gts, p)

        def draw(d, to, p=p, found=found):
            for gi, (_, b) in enumerate(gts):           # 놓친 정답만 노랑
                if gi not in found:
                    d.rectangle(grow(to(b)), outline=YELLOW, width=lw)
            for _, b in p:                               # 예측은 모두 빨강
                d.rectangle(to(b[:4]), outline=RED, width=lw)

        panel(draw, key)
        print(f"  {key}: 예측 {len(p)} · 맞힘 {len(found)} · 놓침 {len(gts) - len(found)} · 오검출 {len(p) - len(found)}")

    # 원본 전체 + 확대 영역 표시 (① 칸에 작게 넣을 때)
    full = img.copy()
    ImageDraw.Draw(full).rectangle([int(v) for v in crop], outline=YELLOW, width=max(6, W // 300))
    full.thumbnail((1200, 1200))
    full.save(OUT / "1_원본_전체_영역표시.png")
    print("저장:", OUT / "1_원본_전체_영역표시.png")


if __name__ == "__main__":
    main()
