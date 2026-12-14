# 4. 회원가입 · JWT 인증 API

> 04 API명세서 · 4 / 6 · [목차로](README.md)

## 공통 규칙

| 항목 | 규칙 |
| --- | --- |
| 인증 헤더 | `Authorization: Bearer <access>` |
| 인증 방식 순서 | `JWTAuthentication` → `SessionAuthentication` |
| 비로그인 응답 | **401** (로그인 필요). 로그인했지만 권한이 없으면 403 |
| 토큰 유효 시간 | Access 30분, Refresh 1일 |
| 라이브러리 | `djangorestframework-simplejwt` (+ `token_blacklist` 앱) |

## API 목록

| API ID | 기능 | Method | URL | 요청 | 성공 | 실패 |
| --- | --- | --- | --- | --- | --- | --- |
| A1 | 회원가입 | POST | `/accounts/api/signup/` | `username`, `password` | 201 `{id, username, message}` | 400 중복 아이디 · 4자 미만 |
| A2 | 로그인 (세션) | POST | `/accounts/api/login/` | `username`, `password` | 200 `{id, username, message}` + `sessionid` 쿠키 | 400 아이디 · 비밀번호 틀림 |
| A3 | 로그아웃 **(변경)** | POST | `/accounts/api/logout/` | `refresh` (선택) | 200 `{message}`. 세션 삭제 + refresh 블랙리스트 | 401 로그인 안 됨 |
| A4 | 로그인 상태 확인 | GET | `/accounts/api/me/` | 헤더 Access 또는 세션 | 200 `{is_authenticated, id, username, is_staff}` | 로그인 안 됨도 200 `{is_authenticated: false}` |
| **A5** | 토큰 발급 **(새로)** | POST | `/accounts/api/token/` | `username`, `password` | 200 `{access, refresh}` | 401 아이디 · 비밀번호 틀림 |
| **A6** | 토큰 갱신 **(새로)** | POST | `/accounts/api/token/refresh/` | `refresh` | 200 `{access}` | 401 만료 · 블랙리스트된 refresh |

> 로그인 실패 상태 코드는 A2 = 400 (기존 코드), A5 = 401 (SimpleJWT 기본값) 으로 다르게 둡니다.

## A1 · A2 · A3

| API ID | 요청 | 성공 응답 | 실패 |
| --- | --- | --- | --- |
| A1 | `{"username": "kimchi01", "password": "pw1234"}` | 201 `{"id": 3, "username": "kimchi01", "message": "회원가입이 완료되었습니다."}` | 400 아이디 중복 · 비밀번호 4자 미만 |
| A2 | `{"username": "kimchi01", "password": "pw1234"}` | 200 `{"id": 3, "username": "kimchi01", "message": "로그인 되었습니다."}` + `sessionid` 쿠키 | 400 아이디 · 비밀번호 불일치 |
| A3 | `{"refresh": "eyJ..."}` (선택) | 200 `{"message": "로그아웃 되었습니다."}`. 세션 삭제 + `refresh` 가 오면 블랙리스트 (잘못된 값이어도 200) | 401 로그인 안 함 |

- A2 는 세션 로그인(Admin · 개발용)입니다. 화면은 A5 로 로그인합니다.

## A4. 로그인 상태 확인 — `is_staff` 추가

```json
// 로그인 상태
{"is_authenticated": true, "id": 3, "username": "kimchi01", "is_staff": false}
// 로그인 안 함
{"is_authenticated": false}
```
- 화면이 `is_staff` 를 보고 [대시보드] 메뉴를 보여줄지 정합니다. (보안은 서버의 권한 검사가 담당, 메뉴 숨김은 편의용)
- 잘못되거나 만료된 Access 를 보내면 "로그인 안 함"(200)이 아니라 **401** 입니다. 화면(`api.js`)이 이 401 을 받아 A6 으로 갱신합니다.

## A5 · A6. JWT 토큰 발급 · 갱신 (SimpleJWT)

| API ID | 요청 | 성공 응답 | 실패 |
| --- | --- | --- | --- |
| A5 | `{"username": "kimchi01", "password": "pw1234"}` | 200 `{"access": "eyJ...", "refresh": "eyJ..."}` | 401 아이디 · 비밀번호 불일치 |
| A6 | `{"refresh": "eyJ..."}` | 200 `{"access": "eyJ..."}` | 401 만료 · 잘못됨 · 블랙리스트된 Refresh |

- 로그인 실패 코드는 A2 = 400 (기존 코드), A5 = 401 (SimpleJWT 기본값) 으로 다릅니다.

---

[← 3. 관리자 통계 API](03_관리자통계API.md) · [목차](README.md) · [5. API별 인증 및 접근 권한 →](05_API별인증및접근권한.md)
