"""30_final_test.py · bundle02_B 와 exp001 을 같은 조건으로 평가
  python 30_final_test.py --set val     예행연습 (Val 74장 · 예전 기록과 같은지 확인)
  python 30_final_test.py --set final   Final Test 70장 (딱 1번)
"""
import argparse, csv, hashlib, sys, time
from pathlib import Path
import cv2
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--set", choices=["val", "final"], required=True)
args = ap.parse_args()

BASE = Path("/mnt/c/Users/user1/Documents/kimchi_data")
AUG2 = BASE / "aug_v2"
sys.path.insert(0, str(AUG2 / "scripts"))
from roi_mask import load_cfg, make_mask, make_tiles

OUT = AUG2 / "reports" / "final_test_eval"
OUT.mkdir(parents=True, exist_ok=True)
PASS_FILE = OUT / "val_rehearsal_pass.txt"
RESULT = OUT / f"{args.set}_metrics.csv"
IMG, LBL, N_IMG, N_BOX = {
    "val": (AUG2 / "train_sets/B/images/val", AUG2 / "train_sets/B/labels/val", 74, 388),
    "final": (AUG2 / "final_test/images", AUG2 / "final_test/labels", 70, 369),
}[args.set]
WEIGHTS = {"bundle02_B": ("bundle02_B_best.pt", "31049146247f"),
           "exp001": ("exp001_best.pt", "029c0e92e594")}
VAL_REF = {"bundle02_B": (358, 27), "exp001": (329, 40)}   # 예전 Val 기록 (찾음, 오검출)
CLASSES = {0: "나뭇잎·종이", 1: "플라스틱·돌·금속", 2: "나뭇가지", 3: "벌레", 5: "갈변", 6: "파·고추"}
CONF = 0.25
THRS = np.arange(0.5, 0.951, 0.05)

# ---------- 시작 전 확인 ----------
if args.set == "final":
    if not PASS_FILE.exists():
        sys.exit("[중단] 예행연습(--set val)을 먼저 통과해야 합니다.")
    if RESULT.exists() or list(OUT.glob("final_*_preds.csv")):
        sys.exit(f"[중단] Final Test 는 이미 실행했습니다: {OUT}")
for name, (f, sha) in WEIGHTS.items():
    got = hashlib.sha256((AUG2 / "models" / f).read_bytes()).hexdigest()[:12]
    if got != sha:
        sys.exit(f"[중단] {name} 가중치가 다릅니다: {got}")

imgs = sorted(IMG.glob("*.jpg"))
gts, n_box = {c: {} for c in CLASSES}, 0
for p in imgs:
    h, w = cv2.imread(str(p)).shape[:2]
    for line in (LBL / f"{p.stem}.txt").read_text().splitlines():
        q = line.split()
        if len(q) == 5 and int(q[0]) in CLASSES:
            x, y, bw, bh = (float(v) for v in q[1:])
            gts[int(q[0])].setdefault(p.name, []).append(
                [(x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h])
            n_box += 1
if (len(imgs), n_box) != (N_IMG, N_BOX):
    sys.exit(f"[중단] 사진 {len(imgs)}장 · 이물 {n_box}개 (기대 {N_IMG}장 · {N_BOX}개)")
print(f"확인 완료: 사진 {len(imgs)}장 · 이물 {n_box}개 · 가중치 2개")


# ---------- 예측 ----------
def merge_boxes(pred, iou_thr=0.5, ios_thr=0.7):
    keep = []
    for c in sorted({k for k, _, _ in pred}):
        left = sorted([(s, b) for k, s, b in pred if k == c], key=lambda t: -t[0])
        while left:
            s, a = left.pop(0)
            keep.append((c, s, a))
            rest = []
            for s2, b in left:
                inter = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
                sa = (a[2] - a[0]) * (a[3] - a[1])
                sb = (b[2] - b[0]) * (b[3] - b[1])
                if (inter / max(sa + sb - inter, 1e-9) < iou_thr
                        and inter / max(min(sa, sb), 1e-9) < ios_thr):
                    rest.append((s2, b))
            left = rest
    return keep


def make_bundle():
    from ultralytics import YOLO
    model = YOLO(str(AUG2 / "models" / WEIGHTS["bundle02_B"][0]))
    cfg = load_cfg(AUG2 / "configs" / "roi.yaml")

    def run(p):
        img = cv2.imread(str(p))
        tiles = [t for t in make_tiles(make_mask(img, cfg), cfg) if t[5]]
        crops = [img[t[1]:t[3], t[0]:t[2]] for t in tiles]
        pred = []
        if crops:
            for t, r in zip(tiles, model.predict(crops, imgsz=1280, conf=0.001, verbose=False)):
                for c, s, b in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxy.tolist()):
                    pred.append((int(c), float(s), [b[0] + t[0], b[1] + t[1], b[2] + t[0], b[3] + t[1]]))
        return merge_boxes(pred)
    return run


def make_exp001():
    from sahi import AutoDetectionModel
    from sahi.predict import get_prediction
    det = AutoDetectionModel.from_pretrained(
        model_type="ultralytics", model_path=str(AUG2 / "models" / WEIGHTS["exp001"][0]),
        confidence_threshold=0.001, device="cuda:0", image_size=1280)

    def run(p):
        r = get_prediction(str(p), det)
        return [(o.category.id, float(o.score.value), list(o.bbox.to_xyxy())) for o in r.object_prediction_list]
    return run


# ---------- 채점 (28번과 같은 계산법) ----------
def iou(a, b):
    inter = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def match(items, gt, thr=0.5):
    used, tps = set(), []
    for n, s, b in sorted(items, key=lambda t: -t[1]):
        best, bj = thr, -1
        for j, g in enumerate(gt.get(n, [])):
            v = iou(b, g)
            if (n, j) not in used and v >= best:
                best, bj = v, j
        if bj >= 0:
            used.add((n, bj))
        tps.append(int(bj >= 0))
    return np.array(tps)


def ap_at(items, gt, thr):
    n_gt = sum(len(v) for v in gt.values())
    tp = match(items, gt, thr)
    if len(tp) == 0 or n_gt == 0:
        return 0.0
    ctp = np.cumsum(tp)
    rec = np.concatenate(([0.0], ctp / n_gt, [1.0]))
    pre = np.concatenate(([1.0], ctp / np.arange(1, len(tp) + 1), [0.0]))
    pre = np.flip(np.maximum.accumulate(np.flip(pre)))
    x = np.linspace(0, 1, 101)
    y = np.interp(x, rec, pre)
    return float(((y[1:] + y[:-1]) / 2 * np.diff(x)).sum())


rows, ok = [], True
for name, make in [("bundle02_B", make_bundle), ("exp001", make_exp001)]:
    run = make()
    run(imgs[0])                      # 예열 (시간에서 뺌)
    preds, t0 = [], time.perf_counter()
    for i, p in enumerate(imgs, 1):
        preds += [(p.name, c, s, b) for c, s, b in run(p)]
        print(f"\r{name} {i}/{len(imgs)}", end="", flush=True)
    ms = (time.perf_counter() - t0) / len(imgs) * 1000
    with open(OUT / f"{args.set}_{name}_preds.csv", "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(["image", "cls", "score", "x1", "y1", "x2", "y2"])
        wr.writerows([[n, c, round(s, 4)] + [round(v, 1) for v in b] for n, c, s, b in preds])

    cls_rows = []
    for c, kor in CLASSES.items():
        items = [(n, s, b) for n, k, s, b in preds if k == c]
        hi = [t for t in items if t[1] >= CONF]
        tp, gt = int(match(hi, gts[c]).sum()), sum(len(v) for v in gts[c].values())
        aps = [ap_at(items, gts[c], t) for t in THRS]
        cls_rows.append([name, kor, gt, tp, gt - tp, len(hi) - tp, aps[0], float(np.mean(aps))])
    GT, TP, FN, FP = (sum(r[i] for r in cls_rows) for i in (2, 3, 4, 5))
    total = [name, "전체", GT, TP, FN, FP,
             float(np.mean([r[6] for r in cls_rows])), float(np.mean([r[7] for r in cls_rows]))]
    print(f"\n=== {name} · {args.set} {len(imgs)}장 · {ms:.0f} ms/장 ===")
    print(f"재현율 {TP / GT:.1%} · 정밀도 {TP / max(TP + FP, 1):.1%} · F1 {2 * TP / (2 * TP + FP + FN):.1%}"
          f" · mAP50 {total[6]:.3f} · mAP50-95 {total[7]:.3f}")
    for r in [total] + cls_rows:
        print(f"  {r[1]}: 찾음 {r[3]}/{r[2]} · 놓침 {r[4]} · 오검출 {r[5]} · AP50 {r[6]:.3f}")
        rows.append(r[:6] + [round(r[6], 4), round(r[7], 4), round(ms, 1)])
    if args.set == "val":
        rt, rf = VAL_REF[name]
        good = abs(TP - rt) <= 2 and abs(FP - rf) <= 2
        ok = ok and good
        print(f"  예전 기록 찾음 {rt} · 오검출 {rf} → {'일치' if good else '다름'}")

with open(RESULT, "w", newline="", encoding="utf-8-sig") as f:
    wr = csv.writer(f)
    wr.writerow(["model", "class", "gt", "tp", "fn", "fp", "ap50", "ap50_95", "ms_per_img"])
    wr.writerows(rows)
print(f"\n저장: {RESULT}")
if args.set == "val":
    if ok:
        PASS_FILE.write_text("pass\n")
        print("예행연습 통과 → --set final 을 실행할 수 있습니다.")
    else:
        PASS_FILE.unlink(missing_ok=True)
        print("예행연습 불일치 → Final Test 를 실행하지 말고 이 화면을 보내주세요.")
