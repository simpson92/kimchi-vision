import threading
import time
from functools import lru_cache

import cv2
import numpy as np
from ultralytics import YOLO

from .config import (
    CONF,
    IMGSZ,
    MODEL_BASE_NAME,
    MODEL_NAME,
    MODEL_PATH,
    MODEL_VERSION,
    ROI_CFG_PATH,
    WEIGHTS_PATH_LABEL,
)
from .metrics import AI_INFERENCE, AI_INFLIGHT, AI_LOCK_WAIT
from .roi_mask import load_cfg, make_mask, make_tiles

# 추론은 한 번에 1건만 (Worker 여러 개가 같은 모델 객체를 동시에 쓰지 않게)
predict_lock = threading.Lock()


@lru_cache(maxsize=1)
def ai_model_get():
    """
    [모델 로드]
    - 처음 한 번만 파일에서 읽고, 이후에는 메모리에 있는 모델을 그대로 사용
    - 요청마다 모델을 다시 읽으면 매우 느려집니다.
    """
    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"모델 파일이 없습니다: {MODEL_PATH}")

    return YOLO(str(MODEL_PATH))


@lru_cache(maxsize=1)
def roi_cfg_get():
    """[김치 영역 · 창 나누기 설정] roi.yaml 을 한 번만 읽음"""
    if not ROI_CFG_PATH.exists():
        raise FileNotFoundError(f"ROI 설정 파일이 없습니다: {ROI_CFG_PATH}")
    return load_cfg(ROI_CFG_PATH)


def merge_boxes(pred, iou_thr=0.5, ios_thr=0.7):
    """
    [창 결과 합치기] (학습 · 평가 20번과 같은 규칙)
    - 겹친 창에서 같은 물체를 두 번 찾은 것을 하나로
    - 같은 클래스에서 점수 높은 박스부터 남기고,
      IoU ≥ 0.5 이거나 작은 박스의 70% 이상이 겹치면(창 경계에서 잘린 조각) 버림
    """
    keep = []
    for c in sorted({k for k, _, _ in pred}):
        items = sorted([(s, b) for k, s, b in pred if k == c], key=lambda x: -x[0])
        sc = np.array([s for s, _ in items])
        bx = np.array([b for _, b in items], dtype=float).reshape(-1, 4)
        area = (bx[:, 2] - bx[:, 0]) * (bx[:, 3] - bx[:, 1])
        alive = np.ones(len(items), bool)
        for i in range(len(items)):
            if not alive[i]:
                continue
            keep.append((c, float(sc[i]), bx[i].tolist()))
            r = np.where(alive)[0]
            r = r[r > i]
            if not len(r):
                break
            iw = np.clip(np.minimum(bx[r, 2], bx[i, 2]) - np.maximum(bx[r, 0], bx[i, 0]), 0, None)
            ih = np.clip(np.minimum(bx[r, 3], bx[i, 3]) - np.maximum(bx[r, 1], bx[i, 1]), 0, None)
            inter = iw * ih
            iou_v = inter / np.maximum(area[r] + area[i] - inter, 1e-9)
            ios_v = inter / np.maximum(np.minimum(area[r], area[i]), 1e-9)
            alive[r[(iou_v >= iou_thr) | (ios_v >= ios_thr)]] = False
    return keep


def ai_model_predict(image):
    """
    [이물 검출] bundle02_B : 김치 창 훑기
    입력 : Pillow 이미지 (RGB)
    흐름 :
      1. 김치 영역 찾기 (채도로 배추 찾기 → 구멍 메우기 → 가장자리 넓히기)
      2. 원본을 줄이지 않고 1280 창(겹침 20%)으로 나눈 뒤 김치가 15% 이상인 창만 고름
         (김치 창이 하나도 없으면 모든 창을 씀 → 놓침 방지)
      3. 창마다 추론 → 원래 사진 좌표로 옮김 → 겹친 박스 합치기
    출력 :
    {
        "detections": [{"class_id": int, "label": str, "confidence": float, "bbox": [x1, y1, x2, y2]}],
        "model_name": str,       # 화면 표시용 (예: kimchi-yolo11-bundle02_B)
        "model": {               # DB(AIModel) 기록용 : 실제로 추론에 쓴 모델 정보
            "name": str, "version": str, "weights_path": str, "imgsz": int, "conf_threshold": float,
        },
        "inference_ms": float,   # 김치 영역 찾기 + 창 추론 + 합치기 전체 시간
        "lock_wait_ms": float,   # predict_lock 앞에서 기다린 시간 (로그용, 응답에는 안 넣음)
    }
    - bbox 는 원본 이미지 기준 픽셀 좌표
    - OK/NG 판정(is_defect · confidence)은 하지 않음 → Django ai_gateway 가 업무 규칙으로 판정
    """
    model = ai_model_get()
    cfg = roi_cfg_get()

    # 잠금을 얻은 뒤부터 잼 → 다른 요청을 기다린 시간은 inference_ms 에 안 들어감
    AI_INFLIGHT.inc()                          # P6 : lock 앞 줄에 1건 추가
    wait_start = time.perf_counter()
    with predict_lock:
        AI_INFLIGHT.dec()                      # 줄에서 빠져 추론 시작
        start = time.perf_counter()
        lock_wait_ms = round((start - wait_start) * 1000, 2)
        AI_LOCK_WAIT.observe(lock_wait_ms / 1000)

        # Pillow(RGB) → OpenCV(BGR) : 학습 · 평가 때 cv2.imread 로 읽은 것과 같은 색 순서
        img = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)

        # 1~2. 김치 영역 → 김치 창 고르기
        all_tiles = make_tiles(make_mask(img, cfg), cfg)
        tiles = [t for t in all_tiles if t[5]] or all_tiles
        crops = [img[t[1]:t[3], t[0]:t[2]] for t in tiles]

        # 3. 창마다 추론 → 원래 좌표로 옮기기 → 합치기
        pred = []
        for t, r in zip(tiles, model.predict(crops, imgsz=IMGSZ, conf=CONF, verbose=False)):
            for c, s, b in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxy.tolist()):
                pred.append((int(c), float(s), (b[0] + t[0], b[1] + t[1], b[2] + t[0], b[3] + t[1])))
        merged = merge_boxes(pred)

        inference_ms = round((time.perf_counter() - start) * 1000, 2)
        AI_INFERENCE.observe(inference_ms / 1000)

    # 검출 박스 → JSON 으로 바꾸기 (점수 높은 순)
    detections = []
    for class_id, score, box in sorted(merged, key=lambda x: -x[1]):
        detections.append({
            "class_id": class_id,                                   # DB DetectionResult.class_id 로 저장
            "label": model.names.get(class_id, str(class_id)),
            "confidence": round(score, 4),
            "bbox": [round(v, 1) for v in box],
        })

    return {
        "detections": detections,
        "model_name": MODEL_NAME,
        "model": {
            "name": MODEL_BASE_NAME,
            "version": MODEL_VERSION,
            "weights_path": WEIGHTS_PATH_LABEL,
            "imgsz": IMGSZ,
            "conf_threshold": CONF,
        },
        "inference_ms": inference_ms,
        "lock_wait_ms": lock_wait_ms,
    }
