import ast
import os
import threading
import time
from functools import lru_cache

import cv2
import numpy as np
import onnxruntime as ort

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
    if MODEL_PATH.suffix != ".onnx":
        raise ValueError(f"ONNX 모델만 쓸 수 있습니다: {MODEL_PATH} (변환 : scripts/export_onnx.py)")
    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"모델 파일이 없습니다: {MODEL_PATH}")

    # CPU 스레드 수 : ONNX Runtime 은 OMP_NUM_THREADS 를 스스로 읽지 않아서 직접 넘김 (0 = 알아서)
    options = ort.SessionOptions()
    options.intra_op_num_threads = int(os.getenv("OMP_NUM_THREADS", "0"))
    return ort.InferenceSession(str(MODEL_PATH), options, providers=["CPUExecutionProvider"])


@lru_cache(maxsize=1)
def class_names_get():
    """[클래스 이름] 변환할 때 ONNX 파일 안에 같이 저장된 {번호: 이름}"""
    return ast.literal_eval(ai_model_get().get_modelmeta().custom_metadata_map["names"])


@lru_cache(maxsize=1)
def roi_cfg_get():
    """[김치 영역 · 창 나누기 설정] roi.yaml 을 한 번만 읽음"""
    if not ROI_CFG_PATH.exists():
        raise FileNotFoundError(f"ROI 설정 파일이 없습니다: {ROI_CFG_PATH}")
    return load_cfg(ROI_CFG_PATH)


def tile_predict(crop):
    """
    [창 1개 추론] ultralytics 의 predict 와 같은 순서 · 같은 값 (전처리 → 추론 → 겹친 박스 제거)
    입력 : 창 이미지 (BGR)
    출력 : [(class_id, 점수, (x1, y1, x2, y2))]  좌표는 창 기준 픽셀
    """
    # 1. 레터박스 : 비율을 지켜 크기를 맞추고, 32 의 배수가 되게 남는 곳을 회색(114)으로 채움
    h, w = crop.shape[:2]
    ratio = min(IMGSZ / h, IMGSZ / w)
    new_w, new_h = max(round(w * ratio), 1), max(round(h * ratio), 1)
    pad_x, pad_y = (IMGSZ - new_w) % 32 / 2, (IMGSZ - new_h) % 32 / 2
    left, top = round(pad_x - 0.1), round(pad_y - 0.1)
    if (new_w, new_h) != (w, h):
        crop = cv2.resize(crop, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    crop = cv2.copyMakeBorder(
        crop, top, round(pad_y + 0.1), left, round(pad_x + 0.1), cv2.BORDER_CONSTANT, value=(114, 114, 114),
    )

    # 2. BGR → RGB, (높이, 너비, 색) → (1, 색, 높이, 너비), 0~255 → 0~1
    blob = np.ascontiguousarray(crop[..., ::-1].transpose(2, 0, 1)[None], dtype=np.float32) / 255

    # 3. 추론 → 박스 후보마다 [중심x, 중심y, 너비, 높이, 클래스별 점수...]
    session = ai_model_get()
    out = session.run(None, {session.get_inputs()[0].name: blob})[0][0].T
    classes, scores = out[:, 4:].argmax(1), out[:, 4:].max(1)
    ok = scores > CONF
    boxes, classes, scores = out[ok, :4], classes[ok], scores[ok]
    if not len(boxes):
        return []

    # 4. 같은 클래스끼리 많이 겹친 박스 제거 (IoU 0.5 초과, 창마다 최대 300개 : ultralytics 기본값)
    boxes[:, :2] -= boxes[:, 2:] / 2            # 중심 → 왼쪽 위
    keep = cv2.dnn.NMSBoxesBatched(boxes.tolist(), scores.tolist(), classes.tolist(), CONF, 0.5)[:300]

    # 5. 레터박스 전 창 좌표로 되돌리기
    pred = []
    for i in keep:
        x, y, bw, bh = boxes[i].tolist()
        x1, x2 = np.clip([(x - left) * w / new_w, (x + bw - left) * w / new_w], 0, w).tolist()
        y1, y2 = np.clip([(y - top) * h / new_h, (y + bh - top) * h / new_h], 0, h).tolist()
        pred.append((int(classes[i]), float(scores[i]), (x1, y1, x2, y2)))
    return pred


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
    names = class_names_get()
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

        # 3. 창마다 추론 → 원래 좌표로 옮기기 → 합치기
        pred = []
        for t in tiles:
            for c, s, b in tile_predict(img[t[1]:t[3], t[0]:t[2]]):
                pred.append((c, s, (b[0] + t[0], b[1] + t[1], b[2] + t[0], b[3] + t[1])))
        merged = merge_boxes(pred)

        inference_ms = round((time.perf_counter() - start) * 1000, 2)
        AI_INFERENCE.observe(inference_ms / 1000)

    # 검출 박스 → JSON 으로 바꾸기 (점수 높은 순)
    detections = []
    for class_id, score, box in sorted(merged, key=lambda x: -x[1]):
        detections.append({
            "class_id": class_id,                                   # DB DetectionResult.class_id 로 저장
            "label": names.get(class_id, str(class_id)),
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
