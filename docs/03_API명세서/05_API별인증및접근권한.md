# 5. API별 인증 및 접근 권한

> 03 API명세서 · 5 / 6 · [목차로](README.md)

JWT 는 **인증(누구인지)** 만 바꿉니다. **권한(무엇을 해도 되는지)** 은 기존 그대로이므로 각 앱 `views.py` 의 권한 코드는 바꾸지 않습니다.

| API ID | 기능 | 적용 권한 | 추가 조건 | 위치 |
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
| S1 ~ S3 | 관리자 통계 | IsAdminUser | - | `dashboard/views.py` |
| L1 | 관절 프레임 받기 | IsAuthenticated | 지금은 재생 스크립트가 일반 로그인으로 보냄. 로그인한 누구나 라인을 멈출 수 있어서 나중에 장치 전용 인증으로 바꿈 | `safety/views.py` |
| L2 | 라인 상태 | IsAuthenticated | - | `safety/views.py` |
| L3 | 라인 재가동 | IsAdminUser | 이미 가동 중이면 409 | `safety/views.py` |

---

[← 4. 회원가입 · JWT 인증 API](04_회원가입JWT인증API.md) · [목차](README.md) · [6. FastAPI 내부 추론 API →](06_FastAPI내부추론API.md)
