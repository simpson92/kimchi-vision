import math
import requests
from django.conf import settings
from prometheus_client import Counter

# [모니터링 P5] AI 서버 호출 실패를 원인별로 셈 (timeout · connection · http)
# - AI 서버가 꺼지면 FastAPI 는 아무것도 못 남기므로 부르는 쪽(Worker)에서 셈
AI_CALL_ERRORS = Counter("kimchi_ai_call_errors_total", "AI 서버 호출 실패 (원인별)", ["reason"])
for reason in ("timeout", "connection", "http"):   # 처음부터 0 (실패가 없어도 No data 가 아님)
    AI_CALL_ERRORS.labels(reason=reason)


class AIServerError(Exception):
    """
    AI 서버(FastAPI) 호출 실패
    - 서버가 꺼져 있음, 시간 초과, 서버 내부 에러 등
    - reason : timeout · connection · http (로그 · 지표에 같은 값으로 남김)
    """

    def __init__(self, message, reason="unknown"):
        super().__init__(message)
        self.reason = reason


class AIResponseError(AIServerError):
    """
    AI 서버는 응답했지만 응답 내용이 잘못됨
    - 형식이 다름, 모델 · 설정이 맞지 않음, 검출 값이 올바르지 않음 등
    """


def ai_value_is_finite(value):
    """유한한 숫자인지 확인한다."""
    return (
        type(value) in (int, float)
        and math.isfinite(value)
    )


def ai_response_validate(data):
    """AI 서버 응답의 구조와 값의 유효성을 검증한다."""
    if not isinstance(data, dict):
        raise AIResponseError("AI 응답은 딕셔너리여야 합니다.")

    # 모델 정보 검증
    model = data.get("model")

    if not isinstance(model, dict):
        raise AIResponseError(
            "AI 모델 정보가 올바르지 않습니다. AI 서버를 최신 코드로 재시작하세요."
        )

    if data.get("model_name") != settings.AI_MODEL_KEY:
        raise AIResponseError("AI 응답 모델 식별자가 일치하지 않습니다.")

    model_key = f"{model.get('name')}-{model.get('version')}"

    if model_key != settings.AI_MODEL_KEY:
        raise AIResponseError("AI 응답 모델 이름 또는 버전이 일치하지 않습니다.")

    if (
        type(model.get("imgsz")) is not int
        or model["imgsz"] != settings.AI_MODEL_IMGSZ
    ):
        raise AIResponseError("AI 응답 모델 입력 크기가 일치하지 않습니다.")

    conf_threshold = model.get("conf_threshold")

    if (
        not ai_value_is_finite(conf_threshold)
        or conf_threshold != settings.AI_MODEL_CONF
    ):
        raise AIResponseError("AI 응답 모델 신뢰도 설정이 일치하지 않습니다.")

    weights_path = model.get("weights_path")

    if not isinstance(weights_path, str) or not weights_path.strip():
        raise AIResponseError("AI 모델 가중치 경로가 올바르지 않습니다.")

    # 추론 시간 검증
    inference_ms = data.get("inference_ms")

    if not ai_value_is_finite(inference_ms) or inference_ms < 0:
        raise AIResponseError("AI 추론 시간이 올바르지 않습니다.")

    # 검출 결과 목록 검증
    detections = data.get("detections")

    if not isinstance(detections, list):
        raise AIResponseError("AI 검출 결과는 리스트여야 합니다.")

    for detection in detections:
        if not isinstance(detection, dict):
            raise AIResponseError("개별 검출 결과의 형식이 올바르지 않습니다.")

        # 검출 클래스 검증
        label = detection.get("label")

        if not isinstance(label, str) or label not in settings.AI_VALID_CLASSES:
            raise AIResponseError(f"허용되지 않은 검출 클래스입니다: {label}")

        class_id = detection.get("class_id")

        if type(class_id) is not int or class_id < 0:
            raise AIResponseError("검출 클래스 ID가 올바르지 않습니다.")

        # 신뢰도 검증
        confidence = detection.get("confidence")

        if (
            not ai_value_is_finite(confidence)
            or not 0 <= confidence <= 1
        ):
            raise AIResponseError("검출 신뢰도가 올바르지 않습니다.")

        # Bounding Box 검증
        bbox = detection.get("bbox")

        if not isinstance(bbox, list) or len(bbox) != 4:
            raise AIResponseError("Bounding Box는 좌표 4개여야 합니다.")

        if not all(ai_value_is_finite(value) for value in bbox):
            raise AIResponseError("Bounding Box 좌표가 올바르지 않습니다.")

        x1, y1, x2, y2 = bbox

        if not (0 <= x1 < x2 and 0 <= y1 < y2):
            raise AIResponseError("Bounding Box 좌표 범위가 올바르지 않습니다.")


def mock_predict():
    """테스트 및 CI용 가짜 AI 추론 응답을 생성한다."""
    name, version = settings.AI_MOCK_MODEL_KEY.rsplit("-", 1)

    return {
        "model_name": settings.AI_MOCK_MODEL_KEY,
        "model": {
            "name": name,
            "version": version,
            "weights_path": "mock://no-weights",
            "imgsz": settings.AI_MODEL_IMGSZ,
            "conf_threshold": settings.AI_MODEL_CONF,
        },
        "inference_ms": 0.0,
        "detections": [
            {
                "class_id": 3,
                "label": "insect",
                "confidence": 0.93,
                "bbox": [10.0, 10.0, 30.0, 30.0],
            },
        ],
    }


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

    # 1. Mock 또는 실제 AI 추론
    if settings.AI_USE_MOCK:
        data = mock_predict()

    else:
        # 원본 바이트를 그대로 전송
        image_file.seek(0)

        try:
            response = requests.post(
                f"{settings.AI_SERVER_URL}/predict",
                files={"image": ("image", image_file)},
                headers={"X-Job-Id": str(job_id)} if job_id else {},
                timeout=settings.AI_SERVER_TIMEOUT,
            )
            response.raise_for_status()

        except requests.RequestException as error:
            # 연결 시간 초과(ConnectTimeout)는 Timeout 이면서 ConnectionError 라서 timeout 을 먼저 봄
            if isinstance(error, requests.Timeout):
                reason = "timeout"
            elif isinstance(error, requests.ConnectionError):
                reason = "connection"
            else:
                reason = "http"   # 4xx · 5xx 응답
            AI_CALL_ERRORS.labels(reason=reason).inc()
            raise AIServerError(str(error), reason) from error

        try:
            data = response.json()

        except ValueError as error:
            raise AIResponseError(
                f"AI 서버 응답 형식이 다릅니다 ({error}). "
                "AI 서버를 최신 코드로 재시작하세요."
            ) from error

    # 2. 공통 응답 검증 및 OK/NG 판정
    try:
        ai_response_validate(data)

        defects = [
            d for d in data["detections"]
            if d["label"] not in settings.NOT_DEFECT_CLASSES
        ]

        return {
            "is_defect": len(defects) > 0,
            "detections": data["detections"],
            "confidence": max(
                (d["confidence"] for d in defects),
                default=0.0,
            ),
            "model_name": data["model_name"],
            "model": data["model"],
            "inference_ms": data["inference_ms"],
        }

    except (ValueError, KeyError, TypeError) as error:
        raise AIResponseError(
            f"AI 서버 응답 형식이 다릅니다 ({error}). "
            "AI 서버를 최신 코드로 재시작하세요."
        ) from error
