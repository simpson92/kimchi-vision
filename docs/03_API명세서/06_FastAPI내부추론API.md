# 6. FastAPI 내부 추론 API (AI 서버)

> 03 API명세서 · 6 / 6 · [목차로](README.md)

브라우저가 아니라 **Django 서버(`ai_gateway`)만 호출하는 내부 API** 입니다. 브라우저 → DRF 업무 API(I1 검사 접수)는 2장 그대로이고, I1 이 접수한 검사를 Celery Worker 가 실행하면서 이 API 를 부릅니다 (10회차 비동기).

| 항목 | 내용 |
| --- | --- |
| 서버 | `ai_service/app` (FastAPI · Uvicorn), `http://127.0.0.1:8001` (127.0.0.1 에만 열어 외부 접속 없음). Docker 실행 때는 `fastapi` 컨테이너 `http://fastapi:8001` (PC 에는 `127.0.0.1:8001` 로만 엶, 11회차). 주소 · 입출력은 같음 |
| 호출 주체 | `backend/ai_gateway/services.py` 의 `ai_server_predict()` → 설정 `AI_SERVER_URL`(환경변수, 기본 `http://127.0.0.1:8001`, Docker `http://fastapi:8001`) · `AI_SERVER_TIMEOUT`(15초). 10회차부터 Django 웹 요청이 아니라 **Celery Worker** 가 부름 (`backend/config/settings.py`) |
| 기능 ID | F-04&nbsp;~&nbsp;F-08&nbsp;AI&nbsp;검사&nbsp;(파일&nbsp;불러오기&nbsp;~&nbsp;원본&nbsp;이미지&nbsp;보관) |
| API ID | I1&nbsp;검사&nbsp;접수 (`POST /inspections/api/jobs/`) |
| 인증 | 없음 (로컬 내부 호출로 제한. 사용자 인증 · 권한은 Django 가 I1 에서 확인) |
| 하는 일 | 모델 로딩 · 이미지 검증 · YOLO11 추론(ONNX Runtime) · 검출 결과 반환 |
| 하지 않는 일 | DB 저장 · 회원 · JWT · 화면 · 최종 업무 판정(OK/NG 는 Django `inspection_decide()`) |

## 모델 · 추론 설정

| 항목 | 값 | 위치 |
| --- | --- | --- |
| 모델 파일 | `AI/detection-model/models/bundle/bundle02_B_best.onnx` (Git 제외, `.pt` 를 `scripts/export_onnx.py` 로 변환) | `ai_service/app/config.py` `MODEL_PATH` (환경변수 `AI_MODEL_PATH`, 옛 이름 `MODEL_PATH` 도 읽음) |
| 모델 이름 · 버전 | `kimchi-yolo11` · `bundle02_B_onnx` | `MODEL_BASE_NAME` · `MODEL_VERSION` (환경변수 `AI_MODEL_KEY`, Django 와 값이 같아야 함) |
| 입력 크기 | `imgsz = 1280` (사진을 줄이지 않고 1280 창으로 나눠 추론한 뒤 겹친 박스를 합침) | `IMGSZ` (환경변수 `AI_MODEL_IMGSZ`) |
| 신뢰도 기준 | `conf = 0.25` (팀 평가 기준) | `CONF` (환경변수 `AI_MODEL_CONF`) |
| 로딩 시점 | 서버 시작 때 1번 (`lifespan` → `ai_model_get()`, `lru_cache`) | `ai_service/app/main.py` · `model.py` |
| 클래스 | 0 `leaf_paper` · 1 `plastic_stone_metal` · 2 `branch` · 3 `insect` · 4 `rubber_glove_unused`(미사용) · 5 `disease_browning` · 6 `green_onion_pepper` | 모델의 `names` (교과 8 `configs/dataset.yaml`) |

confidence 0.25 는 **검출 결과를 고르는 기준**이고, OK/NG 는 Django 의 업무 판정(규칙 v1: 이물 1개 이상이면 NG)입니다. 둘을 같은 뜻으로 쓰지 않습니다.

## AI-01. 상태 확인

`GET /health`

```json
// 200
{"status": "ok", "model_name": "kimchi-yolo11-bundle02_B_onnx", "model_file": "bundle02_B_best.onnx"}
```

- 모델 파일이 없으면 서버가 시작되지 않습니다(`FileNotFoundError`). 그래서 `/health` 200 = 서버 켜짐 + 모델 로딩 완료입니다.

## AI-02. 이물 검출

`POST /predict` · `multipart/form-data` · `image` (이미지 파일 1장, 10MB 이하)

```json
// 200 (이물 있음)
{
  "file_name": "image.jpg", "width": 4848, "height": 2704,
  "detections": [
    {"class_id": 2, "label": "branch", "confidence": 0.9632, "bbox": [1851.0, 1309.9, 2051.0, 1666.1]}
  ],
  "model_name": "kimchi-yolo11-bundle02_B_onnx",
  "model": {"name": "kimchi-yolo11", "version": "bundle02_B_onnx", "weights_path": "AI/detection-model/models/bundle/bundle02_B_best.onnx", "imgsz": 1280, "conf_threshold": 0.25},
  "inference_ms": 969.25
}
```

| 응답 필드 | 뜻 · 추출 기준 | Django 저장 위치 |
| --- | --- | --- |
| `detections[].class_id` | ONNX 출력에서 점수가 가장 높은 클래스 번호 | `DetectionResult.class_id` |
| `detections[].label` | 모델 `names[class_id]` | `DetectionResult.class_name` |
| `detections[].confidence` | 그 클래스의 점수 (0 ~ 1, 소수 넷째 자리) | `DetectionResult.confidence` |
| `detections[].bbox` | ONNX 출력 박스를 겹친 박스 제거(NMS) 뒤 원본 좌표로 되돌린 값, **원본 이미지 기준 픽셀** `[x1, y1, x2, y2]` | `DetectionResult.x1 · y1 · x2 · y2` |
| `model` | 실제로 쓴 모델 정보 | `AIModel` (name + version 으로 자동 등록) |
| `inference_ms` | 추론 시간 | I1 응답 · 화면 표시 |
| `file_name` · `width` · `height` | 받은 파일 기준 | 쓰지 않음 (Django 가 원본 기준으로 채움) |

FastAPI 응답에는 OK / NG 값이 없습니다. Django 의 `ai_server_predict()` 가 응답을 검증한 뒤 아래 두 값을 계산해 붙입니다.

| Django 가 붙이는 값 | 계산 | Django 저장 위치 |
| --- | --- | --- |
| `is_defect` | 이물 클래스 검출이 1개 이상 (`backend/config/settings.py` 의 `NOT_DEFECT_CLASSES` 제외, 지금은 비어 있음) | `inspection_decide()` → `InferenceEvent.decision` |
| `confidence` | 이물 중 가장 높은 확신도, 없으면 0.0 | `InferenceEvent.confidence` (없으면 NULL) |

- **검출 없음**은 정상 응답입니다: `200`, `detections: []`. Django 는 `is_defect: false` 로 계산해 OK 로 판정합니다.

| 상태 코드 | 경우 | 응답 |
| --- | --- | --- |
| 200 | 추론 성공 (검출 없음 포함) | 위 JSON |
| 400 | 이미지가 아니거나 깨진 파일 | `{"detail": "이미지 파일이 아닙니다."}` |
| 413 | 10MB 초과 | `{"detail": "이미지는 10MB 이하만 올릴 수 있습니다."}` |
| 422 | `image` 필드 없음 (FastAPI 기본 검사) | FastAPI 기본 오류 |
| 500 | 추론 중 예외 | FastAPI 기본 오류 |

## Django 쪽 오류 처리 (I1 응답)

FastAPI 는 Django 만 부르기 때문에, 사용자에게는 I1 의 응답으로 바뀌어 나갑니다.

| 상황 | Django 에서 잡히는 것 | DB 기록 | I1 응답 |
| --- | --- | --- | --- |
| AI 서버 꺼짐 | `requests.ConnectionError` → `AIServerError` | Job `FAILED`, `error_msg` "AI 서버 오류: …Connection refused" | 503 |
| 15초 안에 응답 없음 | `requests` 시간 초과 → `AIServerError` | Job `FAILED`, `error_msg` "…TimeoutError('timed out')" | 503 |
| FastAPI 가 400 · 413 · 500 | `raise_for_status()` → `AIServerError` | Job `FAILED`, `error_msg` 에 상태 코드 | 503 |
| 응답 JSON 모양이 다름 | `KeyError` 등 → `AIServerError` | Job `FAILED`, `error_msg` "AI 서버 응답 형식이 다릅니다 …" | 503 |

- 사용자에게는 503 하나로 안내하고, **원인은 `InspectionJob.error_msg` 로 구분**합니다. 어느 경우든 `InferenceEvent` 를 만들지 않으므로 OK/NG 로 저장되지 않습니다(05 실행검증및연결도 V5).
- 브라우저 쪽 이미지 · 10MB 검사는 Django(`InspectionRunInputSerializer`)가 먼저 하므로, 보통 FastAPI 400 · 413 까지 가지 않습니다.

---

[← 5. API별 인증 및 접근 권한](05_API별인증및접근권한.md) · [목차](README.md)
