import requests
from django.conf import settings


class AIServerError(Exception):
    """
    AI 서버(FastAPI) 호출 실패
    - 서버가 꺼져 있음, 시간 초과, 서버 내부 에러 등
    """


def ai_server_predict(image_file, job_id=None):
    """
    [AI 분석] FastAPI 서버(ai_service/)에 이미지를 보내고 결과를 받음

    입력 : 업로드 파일 또는 저장된 원본 파일 (seek · read 가능)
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

    # 1️⃣ 원본 바이트를 그대로 보냄 (다시 압축하지 않음 → 학습 · 평가 때와 같은 입력)
    # - serializer 검사 등에서 이미 읽었을 수 있어 처음 위치로 되돌림
    image_file.seek(0)

    # 2️⃣ FastAPI 서버로 전송
    try:
        response = requests.post(
            f"{settings.AI_SERVER_URL}/predict",
            files={"image": ("image", image_file)},
            headers={"X-Job-Id": str(job_id)} if job_id else {},
            timeout=settings.AI_SERVER_TIMEOUT,
        )
        response.raise_for_status()
    except requests.RequestException as error:
        raise AIServerError(str(error)) from error

    # 3️⃣ 필요한 값만 꺼내고 OK/NG 판정 (파일 이름 · 크기는 DRF 가 원본 기준으로 채움)
    # - AI 서버는 검출만, "이물로 볼지"는 업무 규칙이라 Django 가 정함 (settings.NOT_DEFECT_CLASSES)
    # - 응답에 값이 빠져 있으면(KeyError) AI 서버가 예전 코드로 실행 중인 경우가 대부분 → 재시작 안내
    try:
        data = response.json()
        defects = [d for d in data["detections"] if d["label"] not in settings.NOT_DEFECT_CLASSES]
        return {
            "is_defect": len(defects) > 0,
            "detections": data["detections"],
            "confidence": max((d["confidence"] for d in defects), default=0.0),   # 이물 중 가장 높은 신뢰도
            "model_name": data["model_name"],
            "model": data["model"],
            "inference_ms": data["inference_ms"],
        }
    except (ValueError, KeyError, TypeError) as error:
        raise AIServerError(
            f"AI 서버 응답 형식이 다릅니다 ({error}). AI 서버를 최신 코드로 재시작하세요."
        ) from error