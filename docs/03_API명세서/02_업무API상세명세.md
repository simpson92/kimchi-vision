# 2. 업무 API 상세 명세

> 03 API명세서 · 2 / 6 · [목차로](README.md)

## 공통 규칙

| 항목 | 규칙 |
| --- | --- |
| 주소 규칙 | `/{그 기능을 맡은 앱}/api/{자원}/` — 지금 쓰는 규칙 그대로 (`/accounts/api/login/`, `/inspections/api/jobs/`). `/api/v1/` 로 옮기지 않음 |
| 인증 | 화면은 JWT: 헤더 `Authorization: Bearer <access>` (Access 30분 · Refresh 1일). 세션(`sessionid` 쿠키)은 Admin · 개발용으로 함께 유지. 인증 순서 JWT → 세션. 자세한 내용은 03 API명세서 4장 |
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

## I1. 검사 접수 (비동기)

`POST /inspections/api/jobs/` · `multipart/form-data` · `image` (이미지, 10MB 이하)

검사를 기다리지 않고 **접수 번호만 바로** 돌려줍니다. 실제 검사(FastAPI 추론 + 저장)는 Celery Worker 가 따로 하고, 결과는 I3 로 확인합니다. (2026-12-15 10회차, 이전에는 200 + 결과를 한 번에 돌려줌)

```json
// 202 Accepted
{"job_id": 22, "status": "PENDING"}
```

| 상태 코드 | 경우 | 응답 |
| --- | --- | --- |
| 202 | 접수됨 (이미지 저장 + 요청 `PENDING` + Redis 등록까지 끝남) | `{"job_id": 22, "status": "PENDING"}` |
| 400 | 이미지가 아님 · 10MB 초과 (아무것도 저장 안 함) | `{"image": ["..."]}` |
| 401 | 로그인 안 함 | `{"detail": "..."}` |
| 409 | 라인 정지 중 (S4 쓰러짐 감지 → 관리자 재가동 전, 아무것도 저장 안 함) | `{"detail": "라인이 정지되어 검사를 접수하지 않습니다. 관리자 재가동 후 다시 시도하세요."}` |
| 503 | 작업 대기열(Redis)에 등록 실패 (요청은 FAILED 로 남음, `error_msg` "작업 등록 실패: …") | `{"detail": "검사 요청을 접수하지 못했습니다. 잠시 후 다시 시도해주세요.", "job_id": 17}` |

- AI 서버 꺼짐 · 결과 저장 실패는 **접수 뒤 Worker 에서** 일어나므로 I1 은 202 를 주고, 요청이 `FAILED` 로 바뀝니다. 화면은 I3 에서 `FAILED` 를 보고 실패 문구를 띄웁니다.
- 화면의 상태 확인: I1 202 → 1초마다 I3 → `status` 가 `SUCCESS` · `FAILED` 가 되면 멈춤. 최대 60번(약 1분), 넘으면 "검사 이력에서 확인" 안내.

## I2. 검사 이력 목록

`GET /inspections/api/jobs/`

| 쿼리 | 값 | 기본 | 권한 | 설명 |
| --- | --- | --- | --- | --- |
| `date_from` · `date_to` | `YYYY-MM-DD` | 최근 7일 | 로그인 | **요청 시각**(`requested_at`)의 한국 날짜 |
| `status` | `PENDING` · `RUNNING` · `SUCCESS` · `FAILED` | 전체 | 로그인 | 작업 상태 |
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

## I3. 검사 상세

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
    "ai_model": {"name": "kimchi-yolo11", "version": "bundle02_B_onnx"},
    "device": "web-upload",
    "detections": [
      {"class_id": 3, "class_name": "insect", "confidence": 0.91, "bbox": [120.0, 80.0, 180.0, 140.0]},
      {"class_id": 0, "class_name": "leaf_paper", "confidence": 0.55, "bbox": [300.0, 210.0, 340.0, 260.0]}
    ]
  }
}
// 실패한 검사 : "status": "FAILED", "error_msg": "AI 서버 오류: ...", "result": null
// 접수 · 실행 중 : "status": "PENDING" 또는 "RUNNING", "duration_ms": null, "result": null  (I1 뒤 화면이 1초마다 이 주소로 상태 확인)
```
- 박스 좌표는 원본 이미지 기준 픽셀입니다. 화면은 `<img>` 의 실제 표시 크기와 원본 크기의 비율로 바꿔서 그립니다. (원본 크기는 이미지를 불러온 뒤 `naturalWidth` · `naturalHeight`)

| 상태 코드 | 경우 |
| --- | --- |
| 401 | 로그인 안 함 |
| 404 | 없는 번호, **또는 남의 기록 · 숨긴 기록 (관리자 제외)** |

## I4. 검사 이미지

`GET /inspections/api/jobs/{job_id}/image/` → 200, 이미지 파일 그대로 (`Content-Type: image/jpeg` 등)

| 상태 코드 | 경우 |
| --- | --- |
| 401 | 로그인 안 함 |
| 404 | 없는 번호, 남의 기록 (관리자 제외), 이미지 파일이 없음 |

## I5. 검사 기록 숨김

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
| 409 | 진행 중(`PENDING` · `RUNNING`)인 검사 — `{"detail": "진행 중인 검사는 삭제할 수 없습니다."}` |

## L1. 관절 프레임 받기 · 쓰러짐 판정

`POST /safety/api/pose/` · JSON

카메라 쪽(지금은 `scripts/s4_fall_replay.py`, 나중에 젯슨)이 미리 뽑은 관절 좌표를 **프레임 1장씩** 보냅니다. 서버는 좌표를 저장하지 않고 규칙으로 판정만 합니다 (01 기능정의서 4장 쓰러짐 판정 기준). 쓰러짐이 확정되면 쓰러짐 기록 1건 + 라인 `STOPPED` + Discord 알림.

```json
// 요청 — 좌표는 0~1, box 는 [x1, y1, x2, y2], kpts 는 COCO 관절 17개 × [x, y, 확신도]
{
  "device": "cam-line1",
  "frame": {
    "i": 147,
    "t": 4.9,
    "person": {"box": [0.31, 0.52, 0.78, 0.91], "conf": 0.88, "kpts": [[0.52, 0.55, 0.97], "... 17개"]}
  }
}
```

```json
// 200 OK — 쓰러짐 확정된 프레임
{"score": 1.0, "fall": true, "fall_event_id": 1, "line": "STOPPED"}
```

| 응답 필드 | 뜻 |
| --- | --- |
| score | 이 프레임 점수 (규칙 3개 중 맞은 비율 0~1). 관절이 안 보이면 `null` |
| fall | 이 프레임에서 쓰러짐이 확정됐는지 |
| fall_event_id | 새로 만든 쓰러짐 기록 번호. 확정이 아니거나 이미 정지 중이면 `null` |
| line | 응답 시점 라인 상태 `RUNNING` / `STOPPED` |

| 상태 코드 | 경우 |
| --- | --- |
| 200 | 받음 (판정 결과와 상관없이) |
| 400 | 형식 오류 (`device` 없음, `kpts` 가 17개가 아님, `box` 가 4개가 아님 등). 사람을 못 찾은 프레임은 `"person": null` 로 보내면 200 |
| 401 | 로그인 안 함 |

- 카메라(`device`)가 처음이면 `inspections_device` 에 `camera` 종류로 자동 등록합니다.
- 판정 상태는 카메라별로 Django 메모리에 둡니다. 서버를 다시 켜면 처음부터 봅니다.

## L2. 라인 상태

`GET /safety/api/line/`

```json
// 200 OK — 정지 중
{"name": "line-1", "status": "STOPPED", "stopped_at": "2026-12-21T11:25:09+09:00", "stop_reason": "fall:cam-line1"}
```

| 상태 코드 | 경우 |
| --- | --- |
| 200 | 라인 상태 (처음 부르면 `RUNNING` 으로 만들어 둠). 가동 중이면 `stopped_at` 은 `null`, `stop_reason` 은 `""` |
| 401 | 로그인 안 함 |

- 나중에 젯슨 · 라즈베리파이가 이 값을 보고 카메라 · 컨베이어를 멈춥니다.

## L3. 라인 재가동

`POST /safety/api/line/resume/` · 본문 없음

관리자가 현장을 확인한 뒤 라인을 다시 켭니다. 아직 재가동이 안 된 마지막 쓰러짐 기록에 재가동 시각 · 관리자를 남기고, 멈춰 있던 시간을 지표로 기록하고, Discord 로 알립니다.

```json
// 200 OK
{"name": "line-1", "status": "RUNNING", "stopped_at": null, "stop_reason": "", "downtime_ms": 452550}
```

| 상태 코드 | 경우 |
| --- | --- |
| 200 | 재가동됨. `downtime_ms` = 정지 → 재가동까지 걸린 시간 |
| 401 | 로그인 안 함 |
| 403 | 관리자가 아님 |
| 409 | 이미 가동 중 — `{"detail": "라인이 이미 가동 중입니다."}` |

---

[← 1. API 목록](01_API목록.md) · [목차](README.md) · [3. 관리자 통계 API →](03_관리자통계API.md)
