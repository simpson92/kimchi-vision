# 1. API 목록

> 04 API명세서 · 1 / 6 · [목차로](README.md)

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
| I1 | 검사 실행 (추론 + 저장) | POST | `/inspections/api/jobs/` | 로그인 | `/` | ✅ 있음 |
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
| AI-01 | AI 서버 상태 확인 | GET | `:8001/health` | 내부 (DRF 만 호출) | - | ✅ 있음 (6장) |
| AI-02 | AI 이물 검출 | POST | `:8001/predict` | 내부 (DRF 만 호출) | - | ✅ 있음 · 실제 모델 연결 (6장) |

- `jobs` = 검사 요청(InspectionJob). `{job_id}` 는 **요청 번호**입니다. 실패한 검사는 결과(InferenceEvent)가 없어서 결과 번호로는 찾을 수 없기 때문입니다.
- 공개 이미지 주소 `/media/...` 는 없앴습니다. 이미지는 I4 로만 받습니다. (NDA)
- I5 는 실제 삭제가 아니라 **숨김**(`is_hidden`)입니다. 자세한 규칙은 04 API명세서 I5.

## 구현 위치

| API | 위치 |
| --- | --- |
| A3 · A4 | `accounts/views.py` 의 `auth_logout_api` (Refresh 블랙리스트) · `auth_me_api` |
| A5 · A6 | `accounts/urls.py` (SimpleJWT `TokenObtainPairView` · `TokenRefreshView`), 설정은 `config/settings.py` 의 `SIMPLE_JWT` |
| 토큰 저장 · 자동 갱신 | `static/js/api.js` · `auth.js` |
| I2 ~ I5 | `inspections/views.py` · `serializers.py` · `urls.py` (권한 공통 함수 `job_get_visible`) |
| I5 숨김 칸 | `inspections/models.py` 의 `InspectionJob.is_hidden` (Migration `0002`) |
| S1 ~ S3 | `dashboard/views.py` · `services.py` · `urls.py` (+ `config/urls.py` 에 `dashboard/` 연결) |
| 공개 `/media/` 제거 | `config/urls.py` (`static(MEDIA_URL…)` 삭제) |
| AI-01 · AI-02 | `AI/app/main.py` (`health` · `predict_api`) · `model.py` (`ai_model_get` · `predict`) · `config.py`, 호출은 `DRF/ai_gateway/services.py` 의 `ai_server_predict` |
| 테스트 | 각 앱 `tests.py` — 권한(본인 · 남 · 관리자 · 비로그인) × API 별 상태 코드 |

| 남은 일 | 위치 |
| --- | --- |
| P2 · P3 화면 | `templates/inspections/history.html`, `templates/dashboard/main.html`, `static/js/history.js` · `dashboard.js` (Chart.js) |

---

[목차](README.md) · [2. 업무 API 상세 명세 →](02_업무API상세명세.md)
