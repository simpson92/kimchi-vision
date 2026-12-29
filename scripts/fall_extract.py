# /// script
# requires-python = ">=3.12"
# dependencies = ["ultralytics==8.4.225", "torch", "torchvision"]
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
[S4 준비] 낙상 영상 프레임 → 관절 좌표 JSON (시스템 밖, PC에서 미리 한 번만)
- 사전학습 자세 모델 yolo11n-pose 로 프레임마다 사람 관절 17개(COCO 순서)를 뽑음
- 좌표는 0~1 로 나눈 값(xyn) → 영상 크기와 상관없이 같은 규칙으로 판정
- 한 프레임에 사람이 여럿이면 가장 큰 사람 1명만 남김, 못 찾으면 person = null
- 결과 JSON 은 S4 재생 스크립트가 "카메라인 척" Django 로 보냄

실행 (영상 폴더에서, 필요한 패키지는 위에 적힌 대로 uv 가 임시 환경에 설치) :
  uv run ~/ai_vision/kimchi-vision/scripts/fall_extract.py --src . --out ../fall_skeletons
"""
import argparse
import json
from pathlib import Path

from ultralytics import YOLO


def person_pick(result):
    """프레임 한 장의 결과에서 가장 큰 사람 1명 → dict (없으면 None)"""
    if result.boxes is None or len(result.boxes) == 0:
        return None

    boxes = result.boxes.xyxyn.tolist()
    areas = [(x2 - x1) * (y2 - y1) for x1, y1, x2, y2 in boxes]
    best = areas.index(max(areas))

    xy = result.keypoints.xyn[best].tolist()
    conf = result.keypoints.conf[best].tolist()
    return {
        "box": [round(v, 4) for v in boxes[best]],
        "conf": round(float(result.boxes.conf[best]), 3),
        "kpts": [[round(x, 4), round(y, 4), round(c, 3)] for (x, y), c in zip(xy, conf)],
    }


def sequence_extract(model, folder, fps):
    """프레임 폴더 하나 → JSON 으로 쓸 dict"""
    images = sorted(folder.rglob("*.png"))
    frames = []
    for i, image in enumerate(images):
        result = model.predict(str(image), classes=[0], conf=0.3, verbose=False)[0]
        frames.append({"i": i, "t": round(i / fps, 3), "person": person_pick(result)})

    found = sum(1 for f in frames if f["person"])
    print(f"{folder.name}: 프레임 {len(frames)} · 사람 찾음 {found}")
    return {"source": folder.name, "fps": fps, "frames": frames}


def main():
    parser = argparse.ArgumentParser(description="S4 준비 : 프레임 폴더 → 관절 좌표 JSON")
    parser.add_argument("--src", required=True, help="프레임 폴더들이 있는 곳 (레포 밖)")
    parser.add_argument("--out", required=True, help="JSON 저장 폴더 (레포 밖)")
    parser.add_argument("--fps", type=int, default=30, help="원본 영상 초당 프레임 (UR Fall = 30)")
    parser.add_argument("--model", default="yolo11n-pose.pt", help="자세 모델 (없으면 자동 다운로드)")
    args = parser.parse_args()

    model = YOLO(args.model)
    out_dir = Path(args.out).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    for folder in sorted(p for p in Path(args.src).expanduser().iterdir() if p.is_dir()):
        data = sequence_extract(model, folder, args.fps)
        out_file = out_dir / f"{folder.name}.json"
        out_file.write_text(json.dumps(data, ensure_ascii=False))
        print(f"  → {out_file}")


if __name__ == "__main__":
    main()
