# 4. Docker 실행 검증

> 05 실행검증및연결도 · 4 / 6 · [목차로](README.md)

> 실행한 날의 기록이라 폴더 · 모델 이름은 당시 그대로입니다. 2026-12-16 부터 `DRF/` → `backend/`, FastAPI 의 `AI/` → `ai_service/`, `kimchi/` → `AI/` 로 바뀌었습니다.

| 항목 | 내용 |
| --- | --- |
| 목적 | 10회차까지 완성한 서비스(Django · Celery Worker · FastAPI · PostgreSQL · Redis)를 **코드는 그대로 두고 실행 환경만 Docker Compose 로 바꿨을 때**, 5개 컨테이너가 뜨고 기존 데이터 · 비동기 AI 검사가 그대로 동작하는지 확인 |
| 실행 일시 | 2026-12-15 (KST) |
| 실행 환경 | Windows + WSL2 Ubuntu 26.04 · Docker Desktop 4.97.0 (Engine 29.9.2, WSL 연동) · Compose v5.6.1 · linux/amd64 · CPU 추론 |
| 이미지 | 직접 빌드 2개(`kimchi-backend:1.0` 483 MB · `kimchi-ai:1.0` 4.37 GB) + 공식 2개(`postgres:18` · `redis:8`) |
| 실행 방법 | 레포 루트에서 `docker compose build` → `docker compose up -d` (README 7장) |
| DB | 기존 PC PostgreSQL 을 `pg_dump` 로 백업 → 컨테이너 PostgreSQL 에 `pg_restore` (계정 · 데이터 유지). PC DB 는 지우지 않음 |
| AI 모델 | `kimchi-yolo11 bundle02_B` — 이미지에 넣지 않고 볼륨으로 연결 (`/models`, 읽기 전용) |

## Dockerfile 2개 → 이미지 4개 → 컨테이너 5개

```
DRF/Dockerfile ──build──▶ kimchi-backend:1.0 ──┬──▶ django  (runserver 0.0.0.0:8000)   PC 127.0.0.1:8000
                                              └──▶ worker  (celery -A config worker)  포트 없음
AI/Dockerfile  ──build──▶ kimchi-ai:1.0 ─────────▶ fastapi (uvicorn app.main:app :8001) PC 127.0.0.1:8001
postgres:18 (공식) ──────────────────────────────▶ postgres                             PC 127.0.0.1:5434 (DBeaver)
redis:8 (공식) ──────────────────────────────────▶ redis                                PC 공개 안 함
```

| 연결 | PC 실행 때 주소 | 컨테이너 주소 | 바꾼 곳 |
| --- | --- | --- | --- |
| Django · Worker → PostgreSQL | `127.0.0.1:5432` | `postgres:5432` | 루트 `.env` `DB_HOST` (코드 그대로) |
| Django · Worker → Redis | `redis://127.0.0.1:6379/0` | `redis://redis:6379/0` | 루트 `.env` `CELERY_BROKER_URL` (코드 그대로) |
| Worker → FastAPI | `http://127.0.0.1:8001` (settings 에 고정) | `http://fastapi:8001` | `settings.AI_SERVER_URL` 을 환경변수로 (기본값은 예전 주소) |
| 검사 사진 | `DRF/media/` | `/app/media` (django · worker 같은 폴더) | compose `volumes` |
| 모델 | `kimchi/detection-model/models/bundle/` | `/models` (읽기 전용) | compose `volumes` + `MODEL_PATH` |
| DB 데이터 | PC PostgreSQL | named volume `postgres_data` → `/var/lib/postgresql` | compose `volumes` |

## 검증 결과

| 검증 ID | 검증 항목 | 방법 | 기대 결과 | 실제 결과 | 판정 |
| --- | --- | --- | --- | --- | --- |
| V-DOCKER-01 | 이미지 생성 | `docker compose build`, `docker images` | Backend · AI · PostgreSQL · Redis 이미지 | 4개 확인 [그림 1](../images/docker/01_이미지목록.png) | PASS |
| V-DOCKER-02 | 컨테이너 실행 | `docker compose up -d`, `docker compose ps` | 5개 Up, postgres · redis · fastapi healthy | 5개 Up, 3개 healthy [그림 2](../images/docker/02_compose_ps_5개.png) | PASS |
| V-DOCKER-03 | 기존 DB 복원 | `pg_restore` 후 PC DB 와 `inspectionjob` 건수 비교, `showmigrations` | 건수 같음, migration 전부 적용 | 24 = 24, 전부 `[X]` [그림 3](../images/docker/03_복원_건수비교.png) · [그림 4](../images/docker/04_showmigrations.png) | PASS |
| V-DOCKER-04 | PostgreSQL 연결 | DBeaver 새 연결 `127.0.0.1:5434` | 기존 테이블 · 데이터 조회 | `inspections_inspectionjob` 25행 [그림 5](../images/docker/05_DBeaver_5434.png) | PASS |
| V-DOCKER-05 | Redis 연결 | `docker compose exec redis redis-cli ping` | `PONG` | `PONG` [그림 6](../images/docker/06_redis_ping.png) | PASS |
| V-DOCKER-06 | FastAPI · 모델 로딩 | `docker compose logs fastapi` | 모델 로딩 후 startup complete, `/health` 200 | `Application startup complete`, healthcheck `/health` 200 반복 [그림 7](../images/docker/07_fastapi_로그.png) | PASS |
| V-DOCKER-07 | Worker 준비 | `docker compose logs worker` | 서비스 이름 주소로 Redis 연결, Task 등록 | `Connected to redis://…@redis:6379/0`, `[tasks] inspections.tasks.inspection_run_task`, `ready.` [그림 8](../images/docker/08_worker_로그.png) | PASS |
| V-DOCKER-08 | Django 실행 | `docker compose logs django`, 브라우저 `http://127.0.0.1:8000` | 0.0.0.0:8000 실행, 기존 화면 | system check 0 issues, 로그인(admin_pg) · 화면 정상 [그림 9](../images/docker/09_django_로그.png) | PASS |
| V-DOCKER-09 | 실제 AI 검사 (끝까지) | 메인 화면 [AI 추론] → 이력 · 대시보드 → DB | 202 → Worker → FastAPI → DB SUCCESS → 화면 | job 25 SUCCESS 5498 ms (컨테이너 첫 추론, 워밍업 포함), NG 5개, 이력 23건(admin_pg 것) · 대시보드 25건(전체) [그림 10](../images/docker/10_이력_job25.png) · [그림 11](../images/docker/11_대시보드_25건.png) · [그림 12](../images/docker/12_DB_job25.png) | PASS |
| V-DOCKER-10 | 검사 사진 볼륨 | `ls -lt DRF/media/uploads/2026/12/15` | 컨테이너가 저장한 사진이 PC 폴더에 | `65386f2b….jpg` 17:16 (job 25 `img_path` 와 같음) [그림 13](../images/docker/13_media_job25.png) | PASS |
| V-DOCKER-11 | DB 데이터 보존 | `docker compose down` → `up -d` → 건수 | 컨테이너를 지웠다 다시 만들어도 25건 유지 | 5개 Removed → 다시 Created, 25건 그대로 [그림 14](../images/docker/14_down_up_25건유지.png) | PASS |
| V-DOCKER-12 | 자동 테스트 | `docker compose run --rm django python manage.py test` | 84개 OK | 84개 OK, 24.9초 (컨테이너 안 PostgreSQL 에 테스트 DB 생성 · 삭제) [그림 15](../images/docker/15_컨테이너_test.png) | PASS |

## 작업 ID 하나로 따라가기 (job 26)

`docker compose down` 하면 컨테이너 로그도 지워져서(job 25 로그 없음), 다시 켠 뒤 같은 사진으로 검사한 job 26 으로 추적. `docker compose logs django worker fastapi | grep "job_id=26"` [그림 16](../images/docker/16_job26_로그추적.png)

| 컨테이너 | 로그 | 시각 |
| --- | --- | --- |
| django | `event=job_created job_id=26 img_path=uploads/2026/12/15/053effebf…jpg` | 17:34:39.616 |
| django | `event=task_queued job_id=26 duration_ms=323` | 17:34:39.927 |
| django | `event=response_sent job_id=26 status=202 duration_ms=452` | 17:34:39.927 |
| worker | `event=task_started job_id=26 queue_wait_ms=317` | 17:34:39.946 |
| worker | `event=ai_request_start job_id=26` | 17:34:39.950 |
| fastapi | `event=predict_received job_id=26` → `event=predict_done job_id=26 duration_ms=4989 inference_ms=4868.25 detections=5` | |
| worker | `event=ai_response job_id=26 duration_ms=5155 inference_ms=4868.25 detections=5` | 17:34:45.106 |
| worker | `event=db_saved job_id=26 duration_ms=8 event_id=evt_a10e8219… detections=5` | 17:34:45.115 |
| worker | `event=job_done job_id=26 status=SUCCESS duration_ms=5194` | 17:34:45.120 |

- 컨테이너 3개가 서로 다른 프로세스인데도 `job_id` 하나로 접수 → 큐 → 추론 → 저장까지 이어진다(10회차 로그 규칙 그대로).
- 추론 시간이 PC 실행(약 1860 ms, 05 3장)보다 길다(4868 ms). 다시 켠 직후 첫 검사라 워밍업이 포함됐고, 컨테이너 CPU 조건도 다르다 → 정확한 비교 · 원인 분석은 12회차 모니터링에서.

## 정리

- 코드 변경은 `settings.AI_SERVER_URL` 한 줄뿐. 나머지 주소 · 비밀번호는 이미 환경변수로 읽고 있어서 루트 `.env` 값만 바꿨다.
- 컨테이너가 5개 떠 있는 것과 검사가 되는 것은 다르다 → V-DOCKER-09 처럼 실제 검사로 끝까지 확인.
- 남은 개선(이번 범위 아님): 컨테이너가 root 로 실행(Worker 경고, media 파일 소유자 root), SECRET_KEY · DEBUG 환경변수화, runserver 대신 운영 서버(gunicorn) — 10 서비스배포 보고서 · 다음 회차.

---

[← 3. Redis · Celery 비동기 검증](03_Redis_Celery비동기검증.md) · [목차](README.md) · [5. S4 작업자 쓰러짐 검증 →](05_S4작업자쓰러짐검증.md)
