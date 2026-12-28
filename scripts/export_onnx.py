# /// script
# requires-python = ">=3.12"
# dependencies = ["ultralytics==8.4.225", "onnx", "onnxruntime", "torch", "torchvision"]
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
학습한 .pt 를 AI 서버(ONNX Runtime)용 .onnx 로 변환한다. 결과는 같은 폴더에 같은 이름으로 생긴다.
변환할 때만 PyTorch 가 필요해서, 필요한 패키지는 위에 적어 두고 uv 가 임시 환경에 설치한다 (AI 서버에는 안 들어감).

실행 : uv run scripts/export_onnx.py AI/detection-model/models/bundle/bundle02_B_best.pt
주의 : 우리 모델은 .onnx 로 바꿔도 NDA → Git · CI 에 올리지 않는다.
"""
import argparse

from ultralytics import YOLO

parser = argparse.ArgumentParser()
parser.add_argument("weights", help=".pt 파일 경로")
parser.add_argument("--imgsz", type=int, default=1280)
args = parser.parse_args()

# dynamic : 1280 보다 작은 사진도 학습 때와 같은 여백으로 추론할 수 있게 입력 크기를 고정하지 않음
print("변환 완료 :", YOLO(args.weights).export(format="onnx", imgsz=args.imgsz, dynamic=True, simplify=False, device="cpu"))
