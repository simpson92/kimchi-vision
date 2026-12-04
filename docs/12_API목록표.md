# 12. API 목록표

| 항목 | 내용 |
| --- | --- |
| 버전 | v1.0 |
| 작성일 | 2026-12-04 |
| 단계 | 교과 API 설계 05 — API 목록 및 엔드포인트 정의 |
| 기준 화면 | 02 화면설계서 v2.2 (`/`, `/history/`, `/dashboard/`) |
| 구현 | `DRF/accounts`, `DRF/inspections`, `DRF/dashboard` 의 `urls.py` · `views.py` |

---

## 0. 공통 규칙

| 항목 | 규칙 |
| --- | --- |
| 주소 규칙 | `/{그 기능을 맡은 앱}/api/{자원}/` — 지금 쓰는 규칙 그대로 (`/accounts/api/login/`, `/inspections/api/inference/`). `/api/v1/` 로 옮기지 않음 |
| 인증 | 세션 로그인. 로그인하면 `sessionid` 쿠키. JWT 는 나중(F-17) |
| CSRF | POST · DELETE 는 `X-CSRFToken` 헤더 필수 (메인 화면이 `csrftoken` 쿠키를 심어 줌, `static/js/api.js` 가 자동으로 붙임) |
| 요청 · 응답 형식 | JSON. 검사 실행만 `multipart/form-data` (이미지 파일) |
| 시간 | 응답은 한국시간 ISO 8601 (`2026-12-04T11:02:31+09:00`). DB 저장은 UTC |
| 날짜 필터 | `YYYY-MM-DD`, **한국 날짜 기준**, 시작 · 끝 날짜 모두 포함. 안 주면 **최근 7일** (오늘 포함) |
| 페이지 | 목록은 **20개씩**. 응답 `{count, next, previous, results}` (DRF PageNumberPagination), `?page=2` |
| 비율 | 소수 둘째 자리. **분모가 0이면 `null`** (화면에는 "N/A") |
| 에러 응답 | `{"detail": "사람이 읽을 수 있는 이유"}` (입력값 오류는 `{"필드명": ["이유"]}`) |

권한 표기

| 표기 | 뜻 | 아니면 |
| --- | --- | --- |
| 누구나 | 로그인 안 해도 됨 | - |
| 로그인 | 로그인한 사용자 | 403 |
| 본인 | 그 기록을 만든 사용자 | 404 (남의 기록이 있는지조차 알려주지 않음) |
| 관리자 | `is_staff = True` | 403 |

---

## 1. API 목록

| ID | 기능 | Method | URL | 권한 | 화면 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| A1 | 회원가입 | POST | `/accounts/api/signup/` | 누구나 | 공통 상단 | ✅ 있음 |
| A2 | 로그인 | POST | `/accounts/api/login/` | 누구나 | 공통 상단 | ✅ 있음 |
| A3 | 로그아웃 | POST | `/accounts/api/logout/` | 로그인 | 공통 상단 | ✅ 있음 |
| A4 | 로그인 상태 확인 | GET | `/accounts/api/me/` | 누구나 | 공통 상단 | 🔧 `is_staff` 추가 |
| I1 | 검사 실행 (추론 + 저장) | POST | `/inspections/api/inference/` | 로그인 | `/` | ✅ 있음 |
| I2 | 검사 이력 목록 | GET | `/inspections/api/jobs/` | 로그인 (본인 것만) · `scope` · `user` 는 관리자 | `/history/`, `/dashboard/` | 📋 새로 |
| I3 | 검사 상세 (+ 검출 박스) | GET | `/inspections/api/jobs/{job_id}/` | 본인 · 관리자 | `/history/`, `/dashboard/` | 📋 새로 |
| I4 | 검사 이미지 | GET | `/inspections/api/jobs/{job_id}/image/` | 본인 · 관리자 | `/history/`, `/dashboard/` | 📋 새로 |
| I5 | 검사 기록 삭제 | DELETE | `/inspections/api/jobs/{job_id}/` | **본인만** | `/history/` | 📋 새로 |
| S1 | 요약 숫자 카드 | GET | `/dashboard/api/summary/` | 관리자 | `/dashboard/` | 📋 새로 |
| S2 | 일별 OK / NG | GET | `/dashboard/api/daily/` | 관리자 | `/dashboard/` | 📋 새로 |
| S3 | 클래스별 검출 수 | GET | `/dashboard/api/classes/` | 관리자 | `/dashboard/` | 📋 새로 |
| P1 | 검사 화면 | GET | `/` | 누구나 | - | ✅ 있음 |
| P2 | 내 검사 이력 화면 | GET | `/history/` | 로그인 (아니면 `/` 로 이동) | - | 📋 새로 |
| P3 | 대시보드 화면 | GET | `/dashboard/` | 관리자 (아니면 `/` 로 이동) | - | 📋 새로 |
| - | 관리자 화면 | GET | `/admin/` | 관리자 | - | ✅ 있음 |
| - | AI 서버 상태 · 검출 | GET · POST | `:8001/health` · `:8001/predict` | 내부 (DRF 만 호출) | - | ✅ 있음 |

- `jobs` = 검사 요청(InspectionJob). `{job_id}` 는 **요청 번호**입니다. 실패한 검사는 결과(InferenceEvent)가 없어서 결과 번호로는 찾을 수 없기 때문입니다.
- 공개 이미지 주소 `/media/...` 는 없앱니다. 이미지는 I4 로만 받습니다. (NDA)

---

## 2. 회원 (accounts)

### A1 · A2 · A3 — 지금과 같음

| ID | 요청 | 성공 응답 | 실패 |
| --- | --- | --- | --- |
| A1 | `{"username": "kimchi01", "password": "pw1234"}` | 201 `{"id": 3, "username": "kimchi01", "message": "회원가입이 완료되었습니다."}` | 400 아이디 중복 · 비밀번호 4자 미만 |
| A2 | `{"username": "kimchi01", "password": "pw1234"}` | 200 `{"id": 3, "username": "kimchi01", "message": "로그인 되었습니다."}` + `sessionid` 쿠키 | 400 아이디 · 비밀번호 불일치 |
| A3 | (없음) | 200 `{"message": "로그아웃 되었습니다."}` | 403 로그인 안 함 |

### A4. 로그인 상태 확인 — `is_staff` 추가

```json
// 로그인 상태
{"is_authenticated": true, "id": 3, "username": "kimchi01", "is_staff": false}
// 로그인 안 함
{"is_authenticated": false}
```
- 화면이 `is_staff` 를 보고 [대시보드] 메뉴를 보여줄지 정합니다. (보안은 서버의 권한 검사가 담당, 메뉴 숨김은 편의용)

---

## 3. 검사 (inspections)

### I1. 검사 실행 — 지금과 같음

`POST /inspections/api/inference/` · `multipart/form-data` · `image` (이미지, 10MB 이하)

```json
// 200
{
  "file_name": "김치 사진 1.jpg", "width": 1920, "height": 1080,
  "is_defect": true,
  "detections": [{"class_id": 3, "label": "insect", "confidence": 0.91, "bbox": [120.0, 80.0, 180.0, 140.0]}],
  "confidence": 0.91,
  "model_name": "kimchi-yolo11-exp001",
  "model": {"name": "kimchi-yolo11", "version": "exp001", "weights_path": "...", "imgsz": 1280, "conf_threshold": 0.25},
  "inference_ms": 85.3,
  "job_id": 12, "event_id": "evt_3f2a…", "decision": "NG"
}
```

| 상태 코드 | 경우 | 응답 |
| --- | --- | --- |
| 400 | 이미지가 아님 · 10MB 초과 (아무것도 저장 안 함) | `{"image": ["..."]}` |
| 403 | 로그인 안 함 | `{"detail": "..."}` |
| 500 | 결과 저장 실패 (요청은 FAILED 로 남음) | `{"detail": "검사 결과를 저장하지 못했습니다.", "job_id": 12}` |
| 503 | AI 서버 연결 실패 · 오류 (요청은 FAILED 로 남음) | `{"detail": "AI 서버에 연결할 수 없습니다. ...", "job_id": 12}` |

### I2. 검사 이력 목록

`GET /inspections/api/jobs/`

| 쿼리 | 값 | 기본 | 권한 | 설명 |
| --- | --- | --- | --- | --- |
| `date_from` · `date_to` | `YYYY-MM-DD` | 최근 7일 | 로그인 | **요청 시각**(`requested_at`)의 한국 날짜 |
| `status` | `PENDING` · `SUCCESS` · `FAILED` | 전체 | 로그인 | 작업 상태 |
| `decision` | `OK` · `NG` · `UNKNOWN` | 전체 | 로그인 | 판정 (주면 실패 · 진행 중 기록은 빠짐) |
| `page` | 1, 2, … | 1 | 로그인 | 20개씩 |
| `scope` | `all` | (없음 = 내 것) | **관리자** | 모든 사용자 기록 |
| `user` | 회원 ID (username) | (없음) | **관리자** | 특정 회원 기록 (`scope` 없이도 됨) |

```json
// 200 — 최신순
{
  "count": 42,
  "next": "http://127.0.0.1:8000/inspections/api/jobs/?page=2",
  "previous": null,
  "results": [
    {
      "job_id": 12,
      "username": "kimchi01",
      "requested_at": "2026-12-04T11:02:31+09:00",
      "status": "SUCCESS",
      "file_name": "김치 사진 1.jpg",
      "decision": "NG",
      "detection_count": 2,
      "confidence": 0.91,
      "duration_ms": 845
    },
    {
      "job_id": 10,
      "username": "kimchi01",
      "requested_at": "2026-12-04T10:55:02+09:00",
      "status": "FAILED",
      "file_name": null,
      "decision": null,
      "detection_count": null,
      "confidence": null,
      "duration_ms": 30012
    }
  ]
}
```
- 실패 · 진행 중 기록은 결과가 없어서 `file_name` · `decision` · `detection_count` · `confidence` 가 `null` 입니다.

| 상태 코드 | 경우 |
| --- | --- |
| 400 | 날짜 형식 오류, `date_from` > `date_to`, 기간 366일 초과, 허용 안 되는 `status` · `decision` · `scope` 값 |
| 403 | 로그인 안 함 · **일반 사용자가 `scope` 나 `user` 를 보냄** (조용히 무시하지 않음) |

### I3. 검사 상세

`GET /inspections/api/jobs/{job_id}/`

```json
// 200 (성공한 검사)
{
  "job_id": 12,
  "username": "kimchi01",
  "requested_at": "2026-12-04T11:02:31+09:00",
  "status": "SUCCESS",
  "duration_ms": 845,
  "error_msg": null,
  "image_url": "/inspections/api/jobs/12/image/",
  "result": {
    "event_id": "evt_3f2a…",
    "decision": "NG",
    "file_name": "김치 사진 1.jpg",
    "detection_count": 2,
    "confidence": 0.91,
    "rule_version": "v1",
    "recorded_at": "2026-12-04T11:02:32+09:00",
    "ai_model": {"name": "kimchi-yolo11", "version": "exp001"},
    "device": "web-upload",
    "detections": [
      {"class_id": 3, "class_name": "insect", "confidence": 0.91, "bbox": [120.0, 80.0, 180.0, 140.0]},
      {"class_id": 0, "class_name": "leaf_paper", "confidence": 0.55, "bbox": [300.0, 210.0, 340.0, 260.0]}
    ]
  }
}
// 실패한 검사 : "status": "FAILED", "error_msg": "AI 서버 오류: ...", "result": null
```
- 박스 좌표는 원본 이미지 기준 픽셀입니다. 화면은 `<img>` 의 실제 표시 크기와 원본 크기의 비율로 바꿔서 그립니다. (원본 크기는 이미지를 불러온 뒤 `naturalWidth` · `naturalHeight`)

| 상태 코드 | 경우 |
| --- | --- |
| 403 | 로그인 안 함 |
| 404 | 없는 번호, **또는 남의 기록 (관리자 제외)** |

### I4. 검사 이미지

`GET /inspections/api/jobs/{job_id}/image/` → 200, 이미지 파일 그대로 (`Content-Type: image/jpeg` 등)

| 상태 코드 | 경우 |
| --- | --- |
| 403 | 로그인 안 함 |
| 404 | 없는 번호, 남의 기록 (관리자 제외), 이미지 파일이 없음 |

### I5. 검사 기록 삭제

`DELETE /inspections/api/jobs/{job_id}/` → **204 (본문 없음)**

삭제할 때 함께 일어나는 일 (정책 A: 본인 기록만 실제 삭제)
1. 검사 요청을 지우면 결과 · 검출 상세 · 원본 기록이 **함께 삭제** (CASCADE)
2. `media/` 의 **이미지 파일도 삭제** (NDA)
3. 결과가 있던 날의 **마트를 다시 계산** → 대시보드 숫자가 실제 기록과 맞음

| 상태 코드 | 경우 |
| --- | --- |
| 403 | 로그인 안 함 · **관리자가 남의 기록을 지우려 함** (관리자는 볼 수는 있지만 삭제는 본인만) |
| 404 | 없는 번호, 일반 사용자가 남의 기록을 지우려 함 |
| 409 | 진행 중(`PENDING`)인 검사 — `{"detail": "진행 중인 검사는 삭제할 수 없습니다."}` |

---

## 4. 통계 (dashboard) — 관리자만

세 API 모두 쿼리 `date_from` · `date_to` (기본 최근 7일), 응답에 실제 적용한 기간을 함께 돌려줍니다.
에러: 403 (로그인 안 함 · 일반 사용자), 400 (날짜 형식 오류, `date_from` > `date_to`, 366일 초과)

### S1. 요약 숫자 카드

`GET /dashboard/api/summary/`

```json
{
  "date_from": "2026-11-28",
  "date_to": "2026-12-04",
  "job_count": 128,
  "success_count": 125,
  "failed_count": 3,
  "ok_count": 96,
  "ng_count": 29,
  "unknown_count": 0,
  "defect_rate": 23.2,
  "failure_rate": 2.34,
  "detection_count": 47,
  "avg_duration_ms": 812.4
}
```

| 값 | 계산 (05 KPI정의서) | 원본 |
| --- | --- | --- |
| job_count · success_count · failed_count | 기간 안의 요청 수 (요청 시각 기준) | InspectionJob |
| ok_count · ng_count · unknown_count | 마트 합계 (결과 시각 기준) | InspectionMart |
| defect_rate | NG ÷ (OK + NG) × 100, 분모 0이면 `null` | InspectionMart |
| failure_rate | FAILED ÷ (SUCCESS + FAILED) × 100, 분모 0이면 `null` | InspectionJob |
| detection_count | 검출 상세 행 수 (**이물 수**) | DetectionResult |
| avg_duration_ms | 성공한 요청의 `duration_ms` 평균, 없으면 `null` | InspectionJob |

### S2. 일별 OK / NG

`GET /dashboard/api/daily/`

```json
{
  "date_from": "2026-11-28",
  "date_to": "2026-12-04",
  "days": [
    {"date": "2026-11-28", "ok_count": 0, "ng_count": 0, "unknown_count": 0, "total_count": 0},
    {"date": "2026-11-29", "ok_count": 14, "ng_count": 5, "unknown_count": 0, "total_count": 19},
    "…",
    {"date": "2026-12-04", "ok_count": 1, "ng_count": 1, "unknown_count": 0, "total_count": 2}
  ]
}
```
- 원본: InspectionMart. **검사가 없는 날도 0으로 채워서** 날짜 순서대로 돌려줍니다. (그래프 막대가 빠지지 않게)

### S3. 클래스별 검출 수

`GET /dashboard/api/classes/`

```json
{
  "date_from": "2026-11-28",
  "date_to": "2026-12-04",
  "classes": [
    {"class_id": 3, "class_name": "insect", "detection_count": 18, "inspection_count": 12},
    {"class_id": 0, "class_name": "leaf_paper", "detection_count": 11, "inspection_count": 9},
    {"class_id": 1, "class_name": "plastic_stone_metal", "detection_count": 7, "inspection_count": 7}
  ]
}
```
- 원본: DetectionResult (기간은 결과의 `recorded_at` 기준). 검출 수가 많은 순서.
- `detection_count` = 이물 개수, `inspection_count` = 그 이물이 1개 이상 나온 **검사 수**. 사진 1장에 벌레 3마리면 detection 3 · inspection 1 입니다.
- 한 번도 검출되지 않은 클래스는 목록에 나오지 않습니다.

---

## 5. 구현 메모 (다음 단계)

| 할 일 | 위치 |
| --- | --- |
| I2 ~ I5 : 목록 · 상세 · 이미지 · 삭제 view, 권한 검사, 페이지네이션 | `inspections/views.py` · `serializers.py` · `urls.py` |
| I5 의 파일 삭제 · 마트 재계산 | `inspections/services.py` (`delete_inspection()`), `dashboard/services.py` (`refresh_mart_for()`) |
| S1 ~ S3 | `dashboard/views.py` · `urls.py` (+ `config/urls.py` 에 `dashboard/` 연결) |
| A4 `is_staff` | `accounts/views.py` 의 `me_api` |
| 공개 `/media/` 제거 | `config/urls.py` 의 `static(MEDIA_URL…)` 삭제 |
| P2 · P3 화면 | `templates/inspections/history.html`, `templates/dashboard/main.html`, `static/js/history.js` · `dashboard.js` (Chart.js) |
| 테스트 | 권한(본인 · 남 · 관리자 · 비로그인) × API 별 상태 코드 |
