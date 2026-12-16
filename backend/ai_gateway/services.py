from io import BytesIO

import requests
from django.conf import settings
from PIL import Image


class AIServerError(Exception):
    """
    AI 서버(FastAPI) 호출 실패
    - 서버가 꺼져 있음, 시간 초과, 서버 내부 에러 등
    """


def upload_open(image_file):
    """
    [이미지 읽기]
    업로드된 파일 → Pillow 이미지(RGB)

    - serializer 검사 과정에서 파일을 한 번 읽었기 때문에
      seek(0) 으로 처음 위치로 되돌린 뒤 다시 읽습니다.
    """
    image_file.seek(0)
    image = Image.open(image_file)
    return image.convert("RGB")


def ai_server_predict(image, job_id=None):
    """
    [AI 분석] FastAPI 서버(ai_service/)에 이미지를 보내고 결과를 받음

    입력 : Pillow 이미지
    출력 :
    {
        "is_defect": bool,
        "detections": [{"class_id": int, "label": str, "confidence": float, "bbox": [x1, y1, x2, y2]}],
        "confidence": float,
        "model_name": str,
        "model": {"name": str, "version": str, "weights_path": str, "imgsz": int, "conf_threshold": float},
        "inference_ms": float,
    }

    - 2번의 더미 함수와 입력 · 출력 모양이 같기 때문에 view 는 거의 바꾸지 않습니다.
    - 라이브 이벤트(이미지 들어오면 → 저장 → 분석)에서도 이 함수를 그대로 호출합니다.
    """

    # 1️⃣ Pillow 이미지 → JPEG 바이트 (메모리에서만, 파일 저장 없음)
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=95)
    buffer.seek(0)

    # 2️⃣ FastAPI 서버로 전송
    try:
        response = requests.post(
            f"{settings.AI_SERVER_URL}/predict",
            files={"image": ("image.jpg", buffer, "image/jpeg")},
            headers={"X-Job-Id": str(job_id)} if job_id else {},
            timeout=settings.AI_SERVER_TIMEOUT,
        )
        response.raise_for_status()
    except requests.RequestException as error:
        raise AIServerError(str(error)) from error

    # 3️⃣ 필요한 값만 꺼내서 반환 (파일 이름 · 크기는 DRF 가 원본 기준으로 채움)
    # 응답에 값이 빠져 있으면(KeyError) AI 서버가 예전 코드로 실행 중인 경우가 대부분 → 재시작 안내
    try:
        data = response.json()
        return {
            "is_defect": data["is_defect"],
            "detections": data["detections"],
            "confidence": data["confidence"],
            "model_name": data["model_name"],
            "model": data["model"],
            "inference_ms": data["inference_ms"],
        }
    except (ValueError, KeyError, TypeError) as error:
        raise AIServerError(
            f"AI 서버 응답 형식이 다릅니다 ({error}). AI 서버를 최신 코드로 재시작하세요."
        ) from error