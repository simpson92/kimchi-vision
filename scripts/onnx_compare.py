# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "ultralytics==8.4.225", "torch", "torchvision",
#     "onnxruntime", "prometheus-client", "pyyaml",
# ]
#
# [tool.uv.sources]
# torch = [{ index = "pytorch-cpu" }]
# torchvision = [{ index = "pytorch-cpu" }]
#
# [[tool.uv.index]]
# name = "pytorch-cpu"
# url = "https://download.pytorch.org/whl/cpu"
# explicit = true
# ///
"""
같은 사진을 .pt(ultralytics) 와 .onnx(AI 서버 코드) 에 넣어 검출 결과가 같은지 비교한다. 내 PC 에서만 실행.
창 나누기 · 합치기는 둘 다 AI 서버 코드를 쓰고, "창 1개 추론" 만 바꿔 끼운다.

실행 : uv run scripts/onnx_compare.py <모델.pt> <모델.onnx> <사진 폴더>
출력 : 사진마다 박스 수 · 짝이 안 맞는 박스 수 · 가장 큰 점수 차이 · OK/NG 일치 여부 (사진은 저장 · 전송하지 않음)
"""
import os
import sys
from pathlib import Path

from PIL import Image
from ultralytics import YOLO

pt_path, onnx_path, folder = sys.argv[1:4]
os.environ["AI_MODEL_PATH"] = str(Path(onnx_path).resolve())
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ai_service"))
from app import model as server  # noqa: E402  (모델 경로를 정한 뒤에 불러와야 함)

yolo = YOLO(pt_path)
onnx_tile_predict = server.tile_predict


def pt_tile_predict(crop):
    boxes = yolo.predict(crop, imgsz=server.IMGSZ, conf=server.CONF, verbose=False)[0].boxes
    return list(zip(map(int, boxes.cls.tolist()), boxes.conf.tolist(), boxes.xyxy.tolist()))


def detect(tile_predict, image):
    server.tile_predict = tile_predict
    return server.ai_model_predict(image)["detections"]


def iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1])
    return w * h / max(area - w * h, 1e-9)


total = bad = 0
for path in sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")):
    image = Image.open(path).convert("RGB")
    a, b = detect(pt_tile_predict, image), detect(onnx_tile_predict, image)

    left, gaps = list(b), []
    for box in a:       # 같은 클래스 · IoU 0.9 이상이면 같은 박스
        same = [x for x in left if x["label"] == box["label"] and iou(x["bbox"], box["bbox"]) >= 0.9]
        if same:
            gaps.append(abs(same[0]["confidence"] - box["confidence"]))
            left.remove(same[0])
    missed = len(a) - len(gaps) + len(left)
    total, bad = total + 1, bad + (missed > 0)
    print(f"{path.name}: pt {len(a)}개 · onnx {len(b)}개 · 짝 없음 {missed}개 · 점수 차이 최대 {max(gaps, default=0):.4f}"
          f" · OK/NG {'같음' if bool(a) == bool(b) else '다름'}")
print(f"\n사진 {total}장 중 결과가 다른 사진 {bad}장")
sys.exit(bad > 0 or total == 0)
