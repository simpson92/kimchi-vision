# 1. API 목록

> 03 API명세서 · 1 / 6 · [목차로](README.md)

| 항목 | 내용 |
| --- | --- |
| 구현 | `backend/accounts`, `backend/inspections`, `backend/dashboard`, `backend/safety` 의 `urls.py` · `views.py` |

| API ID | 기능 | Method | URL | 권한 | 상태 | 기능 ID | 화면 ID |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A1 | 회원가입 | POST | `/accounts/api/signup/` | 누구나 | ✅ 있음 | F-01&nbsp;회원가입 | SCR-01&nbsp;검사&nbsp;화면&nbsp;(공통&nbsp;상단) |
| A2 | 로그인 (세션) | POST | `/accounts/api/login/` | 누구나 | ✅ 있음 (Admin · 개발용) | F-02&nbsp;로그인&nbsp;/&nbsp;로그아웃 | - |
| A3 | 로그아웃 | POST | `/accounts/api/logout/` | 로그인 | ✅ 있음 (Refresh 블랙리스트) | F-02&nbsp;로그인&nbsp;/&nbsp;로그아웃<br>F-17&nbsp;JWT&nbsp;인증 | SCR-01&nbsp;검사&nbsp;화면<br>SCR-03&nbsp;대시보드 |
| A4 | 로그인 상태 확인 | GET | `/accounts/api/me/` | 누구나 | ✅ 있음 (`is_staff` 포함) | F-03&nbsp;로그인&nbsp;상태&nbsp;확인 | SCR-01&nbsp;검사&nbsp;화면<br>SCR-03&nbsp;대시보드 |
| A5 | 토큰 발급 (JWT 로그인) | POST | `/accounts/api/token/` | 누구나 | ✅ 있음 | F-02&nbsp;로그인&nbsp;/&nbsp;로그아웃<br>F-17&nbsp;JWT&nbsp;인증 | SCR-01&nbsp;검사&nbsp;화면&nbsp;(공통&nbsp;상단) |
| A6 | 토큰 갱신 | POST | `/accounts/api/token/refresh/` | 누구나 (Refresh 필요) | ✅ 있음 (`api.js` 자동) | F-03&nbsp;로그인&nbsp;상태&nbsp;확인<br>F-17&nbsp;JWT&nbsp;인증 | SCR-01&nbsp;검사&nbsp;화면<br>SCR-03&nbsp;대시보드 |
| I1 | 검사 접수 (비동기, 202) | POST | `/inspections/api/jobs/` | 로그인 | ✅ 있음 (10회차 비동기, 라인 정지 중 409) | F-04&nbsp;파일&nbsp;불러오기<br>F-05&nbsp;AI&nbsp;추론<br>F-06&nbsp;AI&nbsp;서버&nbsp;장애&nbsp;처리<br>F-07&nbsp;검사&nbsp;기록&nbsp;저장<br>F-08&nbsp;원본&nbsp;이미지&nbsp;보관 | SCR-01&nbsp;검사&nbsp;화면 |
| I2 | 검사 이력 목록 | GET | `/inspections/api/jobs/` | 로그인 (본인 것만) · `scope` · `user` 는 관리자 | ✅ 있음 | F-09&nbsp;과거&nbsp;검사&nbsp;기록&nbsp;조회<br>F-19&nbsp;전체&nbsp;검사&nbsp;이력 | SCR-02&nbsp;내&nbsp;검사&nbsp;이력<br>SCR-03&nbsp;대시보드 |
| I3 | 검사 상세 (+ 검출 박스) | GET | `/inspections/api/jobs/{job_id}/` | 본인 · 관리자 | ✅ 있음 | F-09&nbsp;과거&nbsp;검사&nbsp;기록&nbsp;조회<br>F-10&nbsp;검출&nbsp;박스&nbsp;표시<br>F-19&nbsp;전체&nbsp;검사&nbsp;이력 | SCR-02&nbsp;내&nbsp;검사&nbsp;이력<br>SCR-03&nbsp;대시보드 |
| I4 | 검사 이미지 | GET | `/inspections/api/jobs/{job_id}/image/` | 본인 · 관리자 | ✅ 있음 | F-09&nbsp;과거&nbsp;검사&nbsp;기록&nbsp;조회<br>F-19&nbsp;전체&nbsp;검사&nbsp;이력 | SCR-02&nbsp;내&nbsp;검사&nbsp;이력<br>SCR-03&nbsp;대시보드 |
| I5 | 검사 기록 **숨김** | DELETE | `/inspections/api/jobs/{job_id}/` | **본인만** | ✅ 있음 | F-18&nbsp;검사&nbsp;기록&nbsp;삭제 | SCR-02&nbsp;내&nbsp;검사&nbsp;이력 |
| S1 | 요약 숫자 카드 | GET | `/dashboard/api/summary/` | 관리자 | ✅ 있음 | F-14&nbsp;불량&nbsp;판정률&nbsp;·&nbsp;실패율 | SCR-03&nbsp;대시보드 |
| S2 | 일별 OK / NG | GET | `/dashboard/api/daily/` | 관리자 | ✅ 있음 | F-13&nbsp;일별&nbsp;검사&nbsp;현황 | SCR-03&nbsp;대시보드 |
| S3 | 클래스별 검출 수 | GET | `/dashboard/api/classes/` | 관리자 | ✅ 있음 | F-15&nbsp;이물&nbsp;종류&nbsp;·&nbsp;장치&nbsp;·&nbsp;모델별&nbsp;통계 | SCR-03&nbsp;대시보드 |
| L1 | 관절 프레임 받기 · 쓰러짐 판정 | POST | `/safety/api/pose/` | 로그인 (나중에 장치 인증) | ✅ 있음 (S4) | F-20&nbsp;작업자&nbsp;쓰러짐&nbsp;감지&nbsp;→&nbsp;라인&nbsp;정지 | - |
| L2 | 라인 상태 | GET | `/safety/api/line/` | 로그인 | ✅ 있음 (S4) | F-20&nbsp;작업자&nbsp;쓰러짐&nbsp;감지&nbsp;→&nbsp;라인&nbsp;정지 | - |
| L3 | 라인 재가동 | POST | `/safety/api/line/resume/` | 관리자 | ✅ 있음 (S4) | F-21&nbsp;라인&nbsp;재가동&nbsp;·&nbsp;알림 | SCR-04&nbsp;관리자&nbsp;화면 |
| AI-01 | AI 서버 상태 확인 | GET | `:8001/health` | 내부 (DRF 만 호출) | ✅ 있음 (6장) | F-06&nbsp;AI&nbsp;서버&nbsp;장애&nbsp;처리 | - |
| AI-02 | AI 이물 검출 | POST | `:8001/predict` | 내부 (DRF 만 호출) | ✅ 있음 · 실제 모델 연결 (6장) | F-05&nbsp;AI&nbsp;추론<br>F-10&nbsp;검출&nbsp;박스&nbsp;표시 | - |

서버 상태 확인 주소 `GET /health/` 는 화면 · 업무 기능이 쓰지 않으므로 API ID 를 붙이지 않습니다. 로그인 없이 `200 {"status": "ok"}` 를 주고 Kubernetes readiness 와 `deploy/start_k8s.sh` 가 씁니다. DB · Redis 상태는 확인하지 않습니다(Django 가 요청을 받을 수 있는지만 봄).

화면 주소 (화면 ID 는 04 화면설계서 1장에서 정의)

| 화면 ID | 화면 | Method | URL | 권한 | 상태 | 기능 ID |
| --- | --- | --- | --- | --- | --- | --- |
| SCR-01 | 검사 화면 | GET | `/` | 누구나 | ✅ 있음 | F-01&nbsp;회원가입<br>F-02&nbsp;로그인&nbsp;/&nbsp;로그아웃<br>F-03&nbsp;로그인&nbsp;상태&nbsp;확인<br>F-04&nbsp;파일&nbsp;불러오기<br>F-05&nbsp;AI&nbsp;추론<br>F-06&nbsp;AI&nbsp;서버&nbsp;장애&nbsp;처리<br>F-10&nbsp;검출&nbsp;박스&nbsp;표시 |
| SCR-02 | 내 검사 이력 | GET | `/history/` | 로그인 (아니면 `/` 로 이동) | ✅ 있음 | F-09&nbsp;과거&nbsp;검사&nbsp;기록&nbsp;조회<br>F-10&nbsp;검출&nbsp;박스&nbsp;표시<br>F-18&nbsp;검사&nbsp;기록&nbsp;삭제 |
| SCR-03 | 대시보드 | GET | `/dashboard/` | 관리자 (아니면 `/` 로 이동) | ✅ 있음 | F-13&nbsp;일별&nbsp;검사&nbsp;현황<br>F-14&nbsp;불량&nbsp;판정률&nbsp;·&nbsp;실패율<br>F-15&nbsp;이물&nbsp;종류&nbsp;·&nbsp;장치&nbsp;·&nbsp;모델별&nbsp;통계<br>F-19&nbsp;전체&nbsp;검사&nbsp;이력 |
| SCR-04 | 관리자 화면 | GET | `/admin/` | 관리자 | ✅ 있음 | F-11&nbsp;장치&nbsp;관리<br>F-12&nbsp;AI&nbsp;모델&nbsp;관리 |

- `jobs` = 검사 요청(InspectionJob). `{job_id}` 는 **요청 번호**입니다. 실패한 검사는 결과(InferenceEvent)가 없어서 결과 번호로는 찾을 수 없기 때문입니다.
- 공개 이미지 주소 `/media/...` 는 없앴습니다. 이미지는 I4 로만 받습니다. (NDA)
- I5 는 실제 삭제가 아니라 **숨김**(`is_hidden`)입니다. 자세한 규칙은 03 API명세서 I5.

## 구현 위치

| API ID | 위치 |
| --- | --- |
| A3 · A4 | `accounts/views.py` 의 `auth_logout_api` (Refresh 블랙리스트) · `auth_me_api` |
| A5 · A6 | `accounts/urls.py` (SimpleJWT `TokenObtainPairView` · `TokenRefreshView`), 설정은 `config/settings.py` 의 `SIMPLE_JWT` |
| 토큰 저장 · 자동 갱신 | `static/js/api.js` · `auth.js` |
| I1 ~ I5 | `inspections/views.py` (I1 · I2 는 `job_list_create_api` 하나) · `serializers.py` · `urls.py` (권한 공통 함수 `job_get_visible`) |
| I5 숨김 칸 | `inspections/models.py` 의 `InspectionJob.is_hidden` (Migration `0002`) |
| S1 ~ S3 | `dashboard/views.py` · `services.py` · `urls.py` (+ `config/urls.py` 에 `dashboard/` 연결) |
| L1 ~ L3 | `safety/views.py` (`pose_frame_api` · `line_status_api` · `line_resume_api`) · `serializers.py` · `services.py` · `urls.py` (+ `config/urls.py` 에 `safety/` 연결), 판정 규칙 `safety/fall_rules.py` |
| I1 라인 정지 확인 | `inspections/views.py` 의 `job_list_create_api` 맨 앞 (`safety/services.py` 의 `line_intake_blocked`) |
| `/health/` | `config/views.py` 의 `health_api` · `config/urls.py` |
| 공개 `/media/` 제거 | `config/urls.py` (`static(MEDIA_URL…)` 삭제) |
| AI-01 · AI-02 | `ai_service/app/main.py` (`health_api` · `predict_api`) · `model.py` (`ai_model_get` · `ai_model_predict`) · `config.py`, 호출은 `backend/ai_gateway/services.py` 의 `ai_server_predict` |
| 테스트 | 각 앱 `tests.py` — 권한(본인 · 남 · 관리자 · 비로그인) × API 별 상태 코드 |

| 남은 일 | 위치 |
| --- | --- |
| SCR-02 내 검사 이력 화면 | `templates/inspections/history.html`, `static/js/history.js` |

---

[목차](README.md) · [2. 업무 API 상세 명세 →](02_업무API상세명세.md)
