# 3. Redis · Celery 비동기 검증

> 05 실행검증및연결도 · 3 / 5 · [목차로](README.md)

| 항목 | 내용 |
| --- | --- |
| 목적 | AI 검사(F-003)를 비동기(Redis · Celery)로 바꾼 뒤, 버튼 한 번으로 **접수 → Redis 등록 → Worker 실행 → FastAPI 추론 → PostgreSQL 저장 → 화면 조회**가 이어지는지, 부품이 하나씩 멈췄을 때 어떻게 처리되는지 확인 |
| 실행 일시 | 2026-12-15 (KST) |
| 실행 환경 | WSL Ubuntu · Django 6.1 (runserver :8000) · Celery 5.7 Worker (prefork, concurrency 20) · Redis 8.0.5 (127.0.0.1:6379) · FastAPI (:8001) · PostgreSQL 18 |
| AI 모델 | `kimchi-yolo11 bundle02_B` (12/15 교체, 창 나눠 추론 + 박스 합치기) |
| 검사 사진 | `250424_153338308367.jpg` (4848 × 2704, 검출 5개) — 모든 측정에 같은 사진 |
| 실행 방법 | 터미널 4개: ① `uv run python manage.py runserver` ② `uv run celery -A config worker -l info` ③ FastAPI ④ Redis(`sudo service redis-server start`). 화면은 메인(SCR-01) 의 [AI 추론] 버튼 |
| 자동 테스트 | `python manage.py test` → **84개 OK** (I1 비동기 테스트 9개 포함, `.delay()` 를 바로 실행으로 바꿔 끼워 Redis · Worker 없이 실행) |

## 비동기 처리 흐름 (파일 · 함수)

```
[화면] main.js handleInferBtnClick
   │ POST /inspections/api/jobs/  (I1)
   ▼
[Django] views.job_create ──▶ services.inspection_queue
   │   ① upload_create (이미지 저장)  ② InspectionJob 생성 (PENDING)
   │   ③ tasks.inspection_run_task.delay(job_id, file_name) ──▶ Redis
   │ ◀── 202 {"job_id", "status": "PENDING"}
   ▼
[화면] pollJobStatus : 1초마다 GET /inspections/api/jobs/{job_id}/ (I3)
                                      ▲
[Worker] tasks.inspection_run_task    │ status 가 SUCCESS · FAILED 가 되면 결과 표시
   └▶ services.inspection_run_queued
        ① PENDING → RUNNING + started_at (조건부 UPDATE, 중복 실행 방지)
        ② 저장된 이미지 열기 + SHA-256
        ③ inspection_run_ai : ai_server_predict(FastAPI) → 트랜잭션 저장 → 마트 갱신 → SUCCESS
           (실패하면 job_mark_failed → FAILED)
```

| 파일 | 함수 | 역할 | 이번 회차 |
| --- | --- | --- | --- |
| `inspections/views.py` | `job_create` | 입력 검증 + 접수 + 202 응답 | 수정 (200 → 202) |
| `inspections/services.py` | `inspection_queue` | 이미지 저장 · Job(PENDING) · Redis 등록 | 추가 |
| `inspections/tasks.py` | `inspection_run_task` | Worker 가 실행하는 작업 (호출만) | 추가 |
| `inspections/services.py` | `inspection_run_queued` | RUNNING 기록 · 중복 방지 · 이미지 열기 | 추가 |
| `inspections/services.py` | `inspection_run_ai` | AI 호출 · 판정 · 저장 · 마트 | 기존 `inspection_run` 뒷부분을 떼어 냄 (재사용) |
| `config/celery.py` · `config/__init__.py` | `app` | Celery 앱 (Django 설정 읽기, tasks 자동 등록) | 추가 |
| `static/js/main.js` | `pollJobStatus` · `renderJobResult` | 상태 확인 · 결과 표시 | 추가 |

## 검증 결과

| 검증 ID | 검증 항목 | 방법 | 기대 결과 | 실제 결과 (job) | 판정 |
| --- | --- | --- | --- | --- | --- |
| V-ASYNC-01 | 정상 검사 | 버튼 → Network · Django · Worker · FastAPI 로그 → DBeaver → 화면 | 202 + job_id → Worker SUCCESS → 화면 결과 | 202 (29 ms), Worker SUCCESS 2036 ms, DBeaver status SUCCESS · started_at 기록, 화면 NG 5개 (job 22) [그림 1](../images/async/01_정상_화면결과_job22.png) · [그림 2](../images/async/02_정상_worker로그_job22.png) · [그림 3](../images/async/03_DBeaver_inspectionjob.png) | PASS |
| V-ASYNC-02 | 실제 비동기 실행 (Worker 중지) | Worker 끄고 요청 → 대기 → Worker 켜기 | 접수 202, PENDING 대기, Worker 켜면 처리 | 202 → `queue_wait_ms=39607` 뒤 SUCCESS, 화면 결과 (job 16) [그림 4](../images/async/04_worker꺼짐_재시작후처리_job16.png) | PASS |
| V-ASYNC-03 | 결과 대기 시간 초과 | Worker 를 1분 넘게 꺼 둠 | 화면이 무한 대기하지 않고 안내 | "검사가 오래 걸리고 있습니다…" (`poll_timeout` 61393 ms, job 15) [그림 5](../images/async/05_worker꺼짐_시간초과_job15.png) | PASS |
| V-ASYNC-04 | 큐 등록 실패 (Redis 중지) | `redis-server stop` 후 요청 | 503 + Job FAILED("작업 등록 실패"), 성공으로 처리 안 함 | 503 "검사 요청을 접수하지 못했습니다", 이력 ⚠ 실패 (job 17). Redis 재시작 시 Worker 자동 재연결 [그림 6](../images/async/06_redis꺼짐_화면503_job17.png) · [그림 7](../images/async/07_redis꺼짐_이력상세_job17.png) · [그림 8](../images/async/08_redis재시작_worker재연결.png) | PASS |
| V-ASYNC-05 | 추론 실패 (FastAPI 중지) | FastAPI 끄고 요청 | 접수 202 → FAILED, 가짜 OK/NG 없음 | Worker `ai_request_failed` (Connection refused) → FAILED, 결과 행 없음, 화면 "검사에 실패했습니다" (job 18) [그림 9](../images/async/09_fastapi꺼짐_화면실패_job18.png) · [그림 10](../images/async/10_fastapi꺼짐_worker로그_job18.png) · [그림 11](../images/async/11_fastapi꺼짐_이력상세_job18.png) | PASS |
| V-ASYNC-06 | 연속 접수 | Postman 으로 빠르게 3번 | 3건 모두 202, 각각 SUCCESS | 3건 202, Worker 가 동시에 처리, 3건 SUCCESS (job 19 · 20 · 21) [그림 12](../images/async/12_연속3건_postman202_job21.png) · [그림 13](../images/async/13_연속3건_worker_job19-21.png) · [그림 14](../images/async/14_연속3건_이력화면.png) | PASS |
| V-ASYNC-07 | 중복 실행 방지 | 이미 끝난 job_id 로 작업 다시 실행 | 건너뜀, AI 다시 안 부름 | `task_skipped reason=not_pending`, AI 호출 1번 (자동 테스트 `test_같은_작업이_두_번_와도_한_번만_실행`) | PASS |
| V-ASYNC-08 | 기존 기능 · 권한 | 자동 테스트 + 다른 일반 계정(sim) 토큰으로 `GET /inspections/api/jobs/22/` (admin_pg 의 기록) | 기존 기능 그대로 통과, 남의 기록은 404 | 84개 OK (기존 82 + 신규 2), sim 조회 404 "검사 기록을 찾을 수 없습니다." [그림 15](../images/async/15_권한_sim_job22_404.png) | PASS |

## 작업 ID 하나로 따라가기 (job 22)

| 위치 | 로그 | 시각 |
| --- | --- | --- |
| 화면 콘솔 | `[inspection] event=job_queued job_id=22 duration_ms=29` | |
| Worker | `event=task_started job_id=22 queue_wait_ms=5` | 15:34:51.499 |
| Worker | `event=ai_response job_id=22 duration_ms=2014 inference_ms=1836.57 detections=5` | 15:34:53.527 |
| Worker | `event=db_saved job_id=22 duration_ms=7 event_id=evt_8b140a5a7c44… detections=5` | 15:34:53.534 |
| Worker | `event=job_done job_id=22 status=SUCCESS duration_ms=2036` | 15:34:53.537 |
| 화면 콘솔 | `[inspection] event=result_rendered job_id=22 duration_ms=2102` | |

## 동기 vs 비동기 처리시간 비교

같은 사진 · 같은 모델(`bundle02_B`) · 같은 PC. 3회 측정, 1회는 워밍업이라 2 · 3회 평균 (ms). 비동기 화면 콘솔 [그림 16](../images/async/16_비동기3회_console.png). 동기 숫자는 비동기로 바꾸기 직전 같은 모델로 다시 잰 값 (job 11 ~ 13).

| 비교 항목 | 동기 (job 12 · 13) | 비동기 (job 23 · 24) | 해석 |
| --- | ---: | ---: | --- |
| 버튼 요청 → 최초 HTTP 응답 | 2166 | **28** | 접수만 하고 바로 응답 → 약 77배 빨라짐 |
| 접수 → 결과 DB 저장 완료 | 2166 | 2048 | 거의 같음 — AI 추론 시간은 그대로 |
| 큐 발행 → Task 실행 시작 | 해당 없음 | 5 | Worker 가 떠 있으면 바로 꺼냄 (중지 시 39607) |
| 실제 AI 모델 추론 | 2003 | 1860 | 같은 모델 · 같은 사진, 측정마다 조금 차이 |
| DB 결과 저장 | 6 | 6.5 | 같은 함수(`inspection_run_ai`) 라 같음 |
| 버튼 → 화면 결과 표시 | 약 2190 | 2078 | 1초 간격 polling 이라 최대 1초 늦을 수 있음 |

- 최초 응답은 크게 줄었지만 **전체 검사 완료 시간은 줄지 않았다.** 비동기는 AI 를 빠르게 하는 게 아니라, 웹 요청이 AI 를 기다리며 묶여 있지 않게 하는 것이다.
- 큐 대기가 길어지면(V-ASYNC-02 처럼) 작업 적체를 의심한다. 과부하 · 병목 분석은 12회차 모니터링에서 한다.

## 코드 리뷰 후 정리 (5-3)

| 확인 | 결과 |
| --- | --- |
| 중복 코드 | Task 에 추론 · 판정 · 저장을 복사하지 않음. 기존 `inspection_run` 뒷부분을 `inspection_run_ai` 로 떼어 Worker 가 호출 |
| 역할 분리 | View = 접수 · 조회, Task = 호출만, Service = 상태 관리 · AI 검사 업무 |
| 불필요한 코드 | 연습용 주소 `…/jobs/queue/`, 테스트 작업 `job_check_task`, 안 쓰게 된 동기 함수 `inspection_run` 삭제 |
| 로그 | 모든 줄에 `job_id`. 이미지 내용 · 토큰 · 비밀번호는 로그에 안 남김 |
| 재검증 | 정리 후 자동 테스트 84개 OK, V-ASYNC-01 다시 실행 PASS (job 22) |

## 증거 이미지

`docs/images/async/` 의 그림 1 ~ 16 (위 표에 연결). 이름은 공통개발규약 NM-50 (`NN_내용.png`).

> 데이터 정리: STEP 5 의 Worker 연결 테스트 기록(job 6)은 상태를 바꾸지 않는 테스트 작업이라 PENDING 으로 남아 있었음 → 2026-12-15 FAILED("STEP 5 Worker 연결 테스트 기록 (검사 안 함)") 로 정리 (02장 V-DB-06 유지).

---

[← 2. 실제 실행 검증](02_실제실행검증.md) · [목차](README.md) · [4. Docker 실행 검증 →](04_Docker실행검증.md)
