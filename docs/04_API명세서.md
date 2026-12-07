# 04. API 명세서

| 항목 | 내용 |
| --- | --- |
| 프로젝트 | Vision AI 김치 이물 검사 웹 시스템 |
| 버전 | v3.0 |
| 작성일 | 2026-12-07 (강사님 공통 산출물 기준으로 통합) |
| 합친 문서 | 12 API목록표 · 13 API명세서 · 14 인증설계서(인증 API · 접근 권한) |

---

## 1. API 목록

| 항목 | 내용 |
| --- | --- |
| 구현 | `DRF/accounts`, `DRF/inspections`, `DRF/dashboard` 의 `urls.py` · `views.py` |

| ID | 기능 | Method | URL | 권한 | 화면 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| A1 | 회원가입 | POST | `/accounts/api/signup/` | 누구나 | 공통 상단 | ✅ 있음 |
| A2 | 로그인 (세션) | POST | `/accounts/api/login/` | 누구나 | Admin · 개발용 | ✅ 있음 |
| A3 | 로그아웃 | POST | `/accounts/api/logout/` | 로그인 | 공통 상단 | ✅ 있음 (Refresh 블랙리스트) |
| A4 | 로그인 상태 확인 | GET | `/accounts/api/me/` | 누구나 | 공통 상단 | ✅ 있음 (`is_staff` 포함) |
| A5 | 토큰 발급 (JWT 로그인) | POST | `/accounts/api/token/` | 누구나 | 공통 상단 | ✅ 있음 |
| A6 | 토큰 갱신 | POST | `/accounts/api/token/refresh/` | 누구나 (Refresh 필요) | 공통 (`api.js` 자동) | ✅ 있음 |
| I1 | 검사 실행 (추론 + 저장) | POST | `/inspections/api/inference/` | 로그인 | `/` | ✅ 있음 |
| I2 | 검사 이력 목록 | GET | `/inspections/api/jobs/` | 로그인 (본인 것만) · `scope` · `user` 는 관리자 | `/history/`, `/dashboard/` | ✅ 있음 |
| I3 | 검사 상세 (+ 검출 박스) | GET | `/inspections/api/jobs/{job_id}/` | 본인 · 관리자 | `/history/`, `/dashboard/` | ✅ 있음 |
| I4 | 검사 이미지 | GET | `/inspections/api/jobs/{job_id}/image/` | 본인 · 관리자 | `/history/`, `/dashboard/` | ✅ 있음 |
| I5 | 검사 기록 **숨김** | DELETE | `/inspections/api/jobs/{job_id}/` | **본인만** | `/history/` | ✅ 있음 |
| S1 | 요약 숫자 카드 | GET | `/dashboard/api/summary/` | 관리자 | `/dashboard/` | ✅ 있음 |
| S2 | 일별 OK / NG | GET | `/dashboard/api/daily/` | 관리자 | `/dashboard/` | ✅ 있음 |
| S3 | 클래스별 검출 수 | GET | `/dashboard/api/classes/` | 관리자 | `/dashboard/` | ✅ 있음 |
| P1 | 검사 화면 | GET | `/` | 누구나 | - | ✅ 있음 |
| P2 | 내 검사 이력 화면 | GET | `/history/` | 로그인 (아니면 `/` 로 이동) | - | 📋 새로 |
| P3 | 대시보드 화면 | GET | `/dashboard/` | 관리자 (아니면 `/` 로 이동) | - | 📋 새로 |
| - | 관리자 화면 | GET | `/admin/` | 관리자 | - | ✅ 있음 |
| - | AI 서버 상태 · 검출 | GET · POST | `:8001/health` · `:8001/predict` | 내부 (DRF 만 호출) | - | ✅ 있음 |

- `jobs` = 검사 요청(InspectionJob). `{job_id}` 는 **요청 번호**입니다. 실패한 검사는 결과(InferenceEvent)가 없어서 결과 번호로는 찾을 수 없기 때문입니다.
- 공개 이미지 주소 `/media/...` 는 없앴습니다. 이미지는 I4 로만 받습니다. (NDA)
- I5 는 실제 삭제가 아니라 **숨김**(`is_hidden`)입니다. 자세한 규칙은 04 API명세서 I5.

### 구현 위치

| API | 위치 |
| --- | --- |
| A3 · A4 | `accounts/views.py` 의 `logout_api` (Refresh 블랙리스트) · `me_api` |
| A5 · A6 | `accounts/urls.py` (SimpleJWT `TokenObtainPairView` · `TokenRefreshView`), 설정은 `config/settings.py` 의 `SIMPLE_JWT` |
| 토큰 저장 · 자동 갱신 | `static/js/api.js` · `auth.js` |
| I2 ~ I5 | `inspections/views.py` · `serializers.py` · `urls.py` (권한 공통 함수 `get_visible_job`) |
| I5 숨김 칸 | `inspections/models.py` 의 `InspectionJob.is_hidden` (Migration `0002`) |
| S1 ~ S3 | `dashboard/views.py` · `services.py` · `urls.py` (+ `config/urls.py` 에 `dashboard/` 연결) |
| 공개 `/media/` 제거 | `config/urls.py` (`static(MEDIA_URL…)` 삭제) |
| 테스트 | 각 앱 `tests.py` — 권한(본인 · 남 · 관리자 · 비로그인) × API 별 상태 코드 |

| 남은 일 | 위치 |
| --- | --- |
| P2 · P3 화면 | `templates/inspections/history.html`, `templates/dashboard/main.html`, `static/js/history.js` · `dashboard.js` (Chart.js) |

---

## 2. 업무 API 상세 명세

### 공통 규칙

| 항목 | 규칙 |
| --- | --- |
| 주소 규칙 | `/{그 기능을 맡은 앱}/api/{자원}/` — 지금 쓰는 규칙 그대로 (`/accounts/api/login/`, `/inspections/api/inference/`). `/api/v1/` 로 옮기지 않음 |
| 인증 | 화면은 JWT: 헤더 `Authorization: Bearer <access>` (Access 30분 · Refresh 1일). 세션(`sessionid` 쿠키)은 Admin · 개발용으로 함께 유지. 인증 순서 JWT → 세션. 자세한 내용은 04 API명세서 4장 |
| CSRF | 세션으로 인증한 POST · DELETE 는 `X-CSRFToken` 헤더 필수 (메인 화면이 `csrftoken` 쿠키를 심어 줌, `static/js/api.js` 가 자동으로 붙임). JWT 로 인증한 요청은 CSRF 검사 없음 |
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
| 로그인 | 로그인한 사용자 | 401 |
| 본인 | 그 기록을 만든 사용자 | 404 (남의 기록이 있는지조차 알려주지 않음). 단, **I5 숨김은 관리자가 남의 기록에 하면 403** (관리자는 볼 수는 있지만 숨김은 본인만) |
| 관리자 | `is_staff = True` | 403 (로그인 안 했으면 401) |

- 401 = 로그인 필요 (토큰 없음 · 만료 · 잘못됨), 403 = 로그인했지만 권한 없음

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
| 401 | 로그인 안 함 | `{"detail": "..."}` |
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
- 숨긴 기록(I5)은 **내 목록에서 빠집니다.** 관리자가 `scope=all` · `user` 로 볼 때는 숨긴 기록도 나옵니다.

| 상태 코드 | 경우 |
| --- | --- |
| 400 | 날짜 형식 오류, `date_from` > `date_to`, 기간 366일 초과, 허용 안 되는 `status` · `decision` · `scope` 값 |
| 401 | 로그인 안 함 |
| 403 | **일반 사용자가 `scope` 나 `user` 를 보냄** (조용히 무시하지 않음) |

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
| 401 | 로그인 안 함 |
| 404 | 없는 번호, **또는 남의 기록 · 숨긴 기록 (관리자 제외)** |

### I4. 검사 이미지

`GET /inspections/api/jobs/{job_id}/image/` → 200, 이미지 파일 그대로 (`Content-Type: image/jpeg` 등)

| 상태 코드 | 경우 |
| --- | --- |
| 401 | 로그인 안 함 |
| 404 | 없는 번호, 남의 기록 (관리자 제외), 이미지 파일이 없음 |

### I5. 검사 기록 숨김

`DELETE /inspections/api/jobs/{job_id}/` → **204 (본문 없음)**

화면의 [삭제] 버튼이 부르는 API 입니다. 기록을 **실제로 지우지 않고 숨김 표시(`is_hidden = True`)만** 합니다.

| 숨긴 뒤 | 본인 | 관리자 |
| --- | --- | --- |
| I2 이력 목록 | 안 보임 | `scope=all` · `user` 로 보임 |
| I3 상세 · I4 이미지 | 404 | 200 |
| S1 ~ S3 통계 · 마트 | 포함 (숫자 그대로) | 포함 |
| DB 기록 · 이미지 파일 | 그대로 남음 | 그대로 남음 |

- 숨김을 고른 이유: 검사 기록은 품질 추적 자료라서 지우면 "그날 왜 NG 가 많았는지"를 되짚을 수 없고, 대시보드 숫자도 과거와 달라짐
- 그래서 파일 삭제 · 마트 재계산이 **필요 없음** (v1.0 의 "실제 삭제" 정책에서 변경)
- 되살리기(복구)는 아직 없음 — 필요하면 관리자 화면(`/admin/`)에서 `is_hidden` 체크 해제

| 상태 코드 | 경우 |
| --- | --- |
| 401 | 로그인 안 함 |
| 403 | **관리자가 남의 기록을 숨기려 함** (관리자는 볼 수는 있지만 숨김은 본인만) |
| 404 | 없는 번호, 일반 사용자가 남의 기록을 숨기려 함, **이미 숨긴 기록** |
| 409 | 진행 중(`PENDING`)인 검사 — `{"detail": "진행 중인 검사는 삭제할 수 없습니다."}` |

---

## 3. 관리자 통계 API

세 API 모두 쿼리 `date_from` · `date_to` (기본 최근 7일), 응답에 실제 적용한 기간을 함께 돌려줍니다.
에러: 401 (로그인 안 함), 403 (일반 사용자), 400 (날짜 형식 오류, `date_from` > `date_to`, 366일 초과)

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

| 값 | 계산 (03 테이블명세서 4장) | 원본 |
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

## 4. 회원가입 · JWT 인증 API

### 공통 규칙

| 항목 | 규칙 |
| --- | --- |
| 인증 헤더 | `Authorization: Bearer <access>` |
| 인증 방식 순서 | `JWTAuthentication` → `SessionAuthentication` |
| 비로그인 응답 | **401** (로그인 필요). 로그인했지만 권한이 없으면 403 |
| 토큰 유효 시간 | Access 30분, Refresh 1일 |
| 라이브러리 | `djangorestframework-simplejwt` (+ `token_blacklist` 앱) |

### API 목록

| ID | 기능 | Method | URL | 요청 | 성공 | 실패 |
| --- | --- | --- | --- | --- | --- | --- |
| A1 | 회원가입 | POST | `/accounts/api/signup/` | `username`, `password` | 201 `{id, username, message}` | 400 중복 아이디 · 4자 미만 |
| A2 | 로그인 (세션) | POST | `/accounts/api/login/` | `username`, `password` | 200 `{id, username, message}` + `sessionid` 쿠키 | 400 아이디 · 비밀번호 틀림 |
| A3 | 로그아웃 **(변경)** | POST | `/accounts/api/logout/` | `refresh` (선택) | 200 `{message}`. 세션 삭제 + refresh 블랙리스트 | 401 로그인 안 됨 |
| A4 | 로그인 상태 확인 | GET | `/accounts/api/me/` | 헤더 Access 또는 세션 | 200 `{is_authenticated, id, username, is_staff}` | 로그인 안 됨도 200 `{is_authenticated: false}` |
| **A5** | 토큰 발급 **(새로)** | POST | `/accounts/api/token/` | `username`, `password` | 200 `{access, refresh}` | 401 아이디 · 비밀번호 틀림 |
| **A6** | 토큰 갱신 **(새로)** | POST | `/accounts/api/token/refresh/` | `refresh` | 200 `{access}` | 401 만료 · 블랙리스트된 refresh |

> 로그인 실패 상태 코드는 A2 = 400 (기존 코드), A5 = 401 (SimpleJWT 기본값) 으로 다르게 둡니다.

### A1 · A2 · A3

| ID | 요청 | 성공 응답 | 실패 |
| --- | --- | --- | --- |
| A1 | `{"username": "kimchi01", "password": "pw1234"}` | 201 `{"id": 3, "username": "kimchi01", "message": "회원가입이 완료되었습니다."}` | 400 아이디 중복 · 비밀번호 4자 미만 |
| A2 | `{"username": "kimchi01", "password": "pw1234"}` | 200 `{"id": 3, "username": "kimchi01", "message": "로그인 되었습니다."}` + `sessionid` 쿠키 | 400 아이디 · 비밀번호 불일치 |
| A3 | `{"refresh": "eyJ..."}` (선택) | 200 `{"message": "로그아웃 되었습니다."}`. 세션 삭제 + `refresh` 가 오면 블랙리스트 (잘못된 값이어도 200) | 401 로그인 안 함 |

- A2 는 세션 로그인(Admin · 개발용)입니다. 화면은 A5 로 로그인합니다.

### A4. 로그인 상태 확인 — `is_staff` 추가

```json
// 로그인 상태
{"is_authenticated": true, "id": 3, "username": "kimchi01", "is_staff": false}
// 로그인 안 함
{"is_authenticated": false}
```
- 화면이 `is_staff` 를 보고 [대시보드] 메뉴를 보여줄지 정합니다. (보안은 서버의 권한 검사가 담당, 메뉴 숨김은 편의용)
- 잘못되거나 만료된 Access 를 보내면 "로그인 안 함"(200)이 아니라 **401** 입니다. 화면(`api.js`)이 이 401 을 받아 A6 으로 갱신합니다.

### A5 · A6. JWT 토큰 발급 · 갱신 (SimpleJWT)

| ID | 요청 | 성공 응답 | 실패 |
| --- | --- | --- | --- |
| A5 | `{"username": "kimchi01", "password": "pw1234"}` | 200 `{"access": "eyJ...", "refresh": "eyJ..."}` | 401 아이디 · 비밀번호 불일치 |
| A6 | `{"refresh": "eyJ..."}` | 200 `{"access": "eyJ..."}` | 401 만료 · 잘못됨 · 블랙리스트된 Refresh |

- 로그인 실패 코드는 A2 = 400 (기존 코드), A5 = 401 (SimpleJWT 기본값) 으로 다릅니다.

---

## 5. API별 인증 및 접근 권한

JWT 는 **인증(누구인지)** 만 바꿉니다. **권한(무엇을 해도 되는지)** 은 기존 그대로이므로 각 앱 `views.py` 의 권한 코드는 바꾸지 않습니다.

| ID | 기능 | 적용 권한 | 추가 조건 | 위치 |
| --- | --- | --- | --- | --- |
| A1 | 회원가입 | AllowAny | - | `accounts/views.py` |
| A2 | 로그인 (세션) | AllowAny | - | `accounts/views.py` |
| A3 | 로그아웃 | IsAuthenticated | - | `accounts/views.py` |
| A4 | 로그인 상태 확인 | AllowAny | 로그인 안 했으면 `is_authenticated: false` | `accounts/views.py` |
| A5 | 토큰 발급 | 누구나 | SimpleJWT `TokenObtainPairView` | `accounts/urls.py` |
| A6 | 토큰 갱신 | 누구나 | SimpleJWT `TokenRefreshView`, 유효한 refresh 필요 | `accounts/urls.py` |
| I1 | 검사 실행 | IsAuthenticated | - | `inspections/views.py` |
| I2 | 검사 이력 목록 | IsAuthenticated | 본인 것만. `scope` · `user` 는 관리자만 (아니면 403) | `inspections/views.py` |
| I3 | 검사 상세 | IsAuthenticated | 본인 또는 관리자. 남의 것 · 숨긴 것은 404 | `inspections/views.py` |
| I4 | 검사 이미지 | IsAuthenticated | I3 과 같음 | `inspections/views.py` |
| I5 | 검사 기록 숨김 | IsAuthenticated | 본인만 | `inspections/views.py` |
| S1 ~ S3 | 대시보드 | IsAdminUser | - | `dashboard/views.py` |
