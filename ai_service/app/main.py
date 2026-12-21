import logging
import time

from contextlib import asynccontextmanager
from io import BytesIO

from fastapi import FastAPI, File, Header, HTTPException, Response, UploadFile
from PIL import Image
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .config import MAX_UPLOAD_BYTES, MODEL_NAME, MODEL_PATH
from .model import ai_model_get, ai_model_predict

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    [서버 시작/종료]
    - 서버가 켜질 때 모델을 미리 한 번 로드
    - 그래야 첫 번째 추론 요청이 느려지지 않습니다.
    """
    ai_model_get()
    yield


app = FastAPI(title="Kimchi AI Server", lifespan=lifespan)


@app.get("/health")
def health_api():
    """
    [상태 확인]
    GET /health
    - 서버가 켜져 있고 모델이 로드됐는지 확인
    """
    return {"status": "ok", "model_name": MODEL_NAME, "model_file": MODEL_PATH.name}


@app.get("/metrics")
def metrics_api():
    """
    [모니터링]
    GET /metrics
    - Prometheus 가 5초마다 가져가는 숫자 (CPU · 메모리 기본 지표 + P6 추론 · lock 대기 · 줄 선 요청 수)
    """
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/predict")
def predict_api(image: UploadFile = File(...), x_job_id: str | None = Header(default=None)):
    """
    [이물 검출]
    POST /predict (multipart/form-data)
    - image : 검사할 이미지

    흐름:
    1. 용량 검사 (10MB 초과 → 413)
    2. 이미지 열기 (이미지가 아니면 → 400)
    3. YOLO 추론
    4. 결과 반환
    """

    start = time.perf_counter()

    # 1️⃣ 용량 검사 (10MB + 1바이트까지만 읽어서 초과 여부 판단)
    data = image.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="이미지는 10MB 이하만 올릴 수 있습니다.")

    # 2️⃣ 이미지 열기
    try:
        pil_image = Image.open(BytesIO(data)).convert("RGB")
    except Exception:
        # 이미지가 아니거나 깨진 파일
        raise HTTPException(status_code=400, detail="이미지 파일이 아닙니다.")

    # 3️⃣ 추론
    result = ai_model_predict(pil_image)
    lock_wait_ms = result.pop("lock_wait_ms")   # 로그에만 남김 (Django 로 보내는 응답 모양은 그대로)

    logger.info(
        "event=predict_done job_id=%s duration_ms=%s lock_wait_ms=%s inference_ms=%s detections=%s",
        x_job_id, int((time.perf_counter() - start) * 1000), lock_wait_ms, result["inference_ms"], len(result["detections"]),
    )

    # 4️⃣ 결과 반환
    return {
        "file_name": image.filename,
        "width": pil_image.width,
        "height": pil_image.height,
        **result,
    }