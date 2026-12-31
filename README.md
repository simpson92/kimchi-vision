# kimchi-vision · Vision AI 김치 이물 검사 웹 시스템

김치 사진을 올리면 AI(YOLO11)가 이물(나뭇잎 · 플라스틱 · 벌레 등)을 찾아 **정상(OK) / 불량(NG)** 을 판정하고, 검사 기록을 저장해 관리자가 통계로 확인하는 웹 서비스입니다.

---

## 1. 프로젝트 소개 및 해결하려는 문제

- **문제**: 김치 생산 라인에서 이물 검사를 사람이 눈으로 하면 놓치는 경우가 생기고, 검사 결과가 기록으로 남지 않습니다.
- **목적**: 이전 교과에서 학습한 김치 이물 검출 모델을 웹 서비스로 연결해, 누구나 사진 한 장으로 검사하고 그 결과를 DB 에 남겨 통계로 볼 수 있게 합니다.
- **범위**: 웹 업로드 검사 · 회원 · 검사 이력 · 관리자 통계. 나중에 컨베이어 카메라 이미지를 받는 라이브 검사로 확장합니다.

---

## 2. 주요 기능 및 시연 영상

| 기능 | 설명 | 상태 |
| --- | --- | --- |
| 회원가입 · 로그인 | ID · PW 회원가입, JWT 토큰 로그인 (Access 30분 · Refresh 1일, 만료 시 자동 갱신, 로그아웃 시 Refresh 폐기) | ✅ |
| AI 검사 | 이미지 업로드 → 바로 접수(202) → Celery Worker 가 FastAPI 실제 모델로 추론 → 화면이 상태를 확인해 판정 · 확신도 · 검출 목록 표시 (비동기, 2026-12-15) | ✅ |
| 검사 기록 저장 | 요청 · 결과 · 검출 상세 · 원본을 한 번에 저장, 실패도 기록, 일별 마트 자동 갱신 | ✅ |
| 검사 이력 API | 내 기록 목록 · 상세 · 이미지 · 숨김, 관리자는 전체 이력 | ✅ API · ✅ 내 이력 화면 `/history/` · 📋 관리자 전체 이력 화면 |
| 관리자 통계 | 요약 숫자 · 일별 OK/NG · 이물 종류별 검출 수 | ✅ API · ✅ 화면 `/dashboard/` |
| 검출 박스 표시 | 이미지 위에 이물 위치 그리기 | ✅ 이력 상세 · 📋 검사 화면 |
| 작업자 쓰러짐 감지 | 관절 좌표로 쓰러짐 판정 → 라인 정지 · 검사 접수 막기 · Discord 알림, 관리자 재가동 (S4) | ✅ API |

전체 기능 목록(F-01 ~ F-21)은 [01_기능정의서](docs/01_기능정의서.md) 2장에 있습니다.

### 실제 구현 화면

검사 화면 설계 (Figma)

![검사 화면 Figma](docs/images/screen_desktop1_figma.png)

검사 결과 (실제 모델 추론, 2026-12-08)

![검사 결과 화면](docs/images/ai-serving/03_화면_추론결과.png)

> 실행 화면 캡처는 `docs/images/` 에 추가합니다. (로그인 · 이력 · 대시보드)

### 시연 영상

> 작성 예정 — 주요 기능과 실제 장비 동작 시연 영상을 추가합니다.

---

## 3. 기술 스택 및 전체 시스템 아키텍처

### 기술 스택

| 구분 | 기술 |
| --- | --- |
| 웹 서버 | Python 3.12, Django 6, Django REST Framework, SimpleJWT |
| AI 서버 | FastAPI, Uvicorn, ONNX Runtime (YOLO11 모델) — 2026-12-28 PyTorch 에서 전환 |
| 화면 | Django Template, HTML · CSS · JavaScript, axios |
| DB | PostgreSQL 18 (드라이버 psycopg 3) — 2026-12-10 SQLite 에서 전환 |
| 비동기 처리 | Redis 8 (작업 대기열) · Celery 5.7 (Worker) — 2026-12-15 |
| 실행 환경 (컨테이너) | Docker · Docker Compose — 5개 컨테이너(django · worker · fastapi · postgres · redis), 이미지 `kimchi-backend` · `kimchi-ai` · `postgres:18` · `redis:8` — 2026-12-15 |
| 모니터링 · 알림 | Prometheus · Grafana, Grafana 알림 → Discord — 2026-12-18 |
| 배포 (로컬) | Kubernetes (Minikube) — YAML 12개, 7개 서비스 — 2026-12-22 |
| 배포 (클라우드) · CI/CD | AWS EC2 (AI 서버만) · GitHub Actions (빌드 · 추론 검사) · `watch.sh` 자동 배포 — 2026-12-28 |
| 패키지 관리 | uv (Docker 이미지도 `uv.lock` 그대로 설치) |
| 개발 환경 | Windows + WSL2 (Ubuntu), VSCode, Git · GitHub |

### 시스템 아키텍처

```mermaid
flowchart LR
    U["브라우저<br/>HTML · JS (api.js)"] -->|"JWT Bearer<br/>:8000"| D["Django · DRF<br/>accounts · inspections · dashboard · safety"]
    D -->|"작업 등록<br/>job_id"| R[("Redis<br/>작업 대기열 (:6379)")]
    R -->|"작업 꺼냄"| W["Celery Worker<br/>inspection_run_task"]
    W -->|"ai_gateway<br/>POST /predict"| A["FastAPI · AI 서버<br/>YOLO11 (:8001)"]
    A -->|"검출 결과 JSON"| W
    D -->|"ORM"| DB[("PostgreSQL<br/>운영 테이블 · 원본 · 마트")]
    W -->|"ORM 결과 저장"| DB
    D -->|"이미지 파일"| M["media/uploads/"]
    P["Prometheus<br/>(:9090)"] -->|"5초마다 /metrics 수집"| D
    P --> W
    P --> A
    G["Grafana<br/>(:3000)"] -->|"조회"| P
    G -->|"알림"| X["Discord"]
```

- Django(웹 요청은 Django, 검사 실행은 같은 코드를 쓰는 Celery Worker)만 DB 에 저장하고 판정(OK / NG)을 내립니다. FastAPI 는 추론만 합니다.
- 검사 버튼을 누르면 Django 는 접수만 하고 바로 202 를 돌려줍니다. 화면은 1초마다 상태(I3)를 확인합니다. ([05 실행검증및연결도 3장](docs/05_실행검증및연결도/03_Redis_Celery비동기검증.md))
- FastAPI 는 `127.0.0.1` 로만 열어 Django 만 호출합니다.
- Docker 로 실행하면 위 5개(Django · Worker · FastAPI · PostgreSQL · Redis)가 각각 컨테이너가 되고, 서로 서비스 이름(`postgres` · `redis` · `fastapi`)으로 부릅니다. 컨테이너 구성 · 주소 · 볼륨은 [10 서비스배포및운영보고서 1장](docs/10_서비스배포및운영보고서.md).
- AI 서버만 AWS EC2 에서 실행할 수도 있습니다. Worker 가 SSH 터널로 사진 한 장을 보내고 결과를 JSON 으로 받습니다. ([10 서비스배포및운영보고서 2-2](docs/10_서비스배포및운영보고서.md))
- 데이터는 원본(Bronze) → 운영 테이블(Silver) → 일별 마트(Gold) 로 쌓입니다. ([02 DB설계서 6장](docs/02_DB설계서/06_Lakehouse데이터명세.md))

### 디렉토리 구조

```
kimchi-vision/
├── README.md
├── compose.yaml                  Docker 5개 서비스 구성 (django · worker · fastapi · postgres · redis)
├── compose.override.yaml         모니터링 2개 추가 (prometheus · grafana, 자동으로 합쳐짐)
├── .env.example                  Docker 실행용 환경변수 양식 (복사해서 .env, Git 제외)
├── docs/                         설계 · 결과 문서 (아래 7장)
│   ├── 01_기능정의서.md
│   ├── 02_DB설계서/              ERD · 테이블 명세 · Lakehouse · Mart · KPI · 매핑
│   ├── 03_API명세서/
│   ├── 04_화면설계서/
│   ├── 05_실행검증및연결도/
│   ├── 06_AI모델개발계획및설계서.md      (작성 예정)
│   ├── 07_AI실험및성능개선보고서.md      (작성 예정)
│   ├── 08_시스템모니터링및최적화보고서.md (12회차 모니터링 · 실험 · 알림)
│   ├── 09_EdgeAI및장비연동보고서.md      (작성 예정)
│   ├── 10_서비스배포및운영보고서.md      (Docker · EC2 · CI/CD · Kubernetes 배포 · 확장 · 장애 복구)
│   ├── images/                   실행 및 실험 증명 자료 (ERD · 화면 · 검증 캡처)
│   ├── reference/                개발 과정 참고 문서 (공통개발규약.md)
│   └── daily_csv/                팀 일일 작업 기록
├── .github/workflows/ai-ci.yml   AI 서버 CI (이미지 빌드 · 추론 검사)
├── ci/                           CI 용 환경변수 양식 · 추론 검사 코드 (probe.py)
├── deploy/                       Kubernetes(Minikube) · EC2 배포
│   ├── ec2/                      EC2 자동 배포 (watch.sh · send.sh · update.sh)
│   ├── k8s/                      YAML 12개 (00-namespace ~ 11-hpa) · README.md (준비 · 적용 순서)
│   └── start_k8s.sh              클러스터 시작 · 포트포워딩 4개 한 번에
├── monitoring/                   prometheus.yml (수집 대상) · grafana/ (대시보드 JSON 2개)
├── scripts/                      모니터링 실험 S1 ~ S4 스크립트 · ONNX 변환 · 비교
├── backend/                      Django 웹 서버 (:8000)
│   ├── Dockerfile · .dockerignore  Backend 이미지 (django · worker 같이 씀)
│   ├── config/                   settings.py · urls.py · celery.py (Celery 앱)
│   ├── accounts/                 회원가입 · 로그인 · JWT
│   ├── inspections/              검사 화면 · 검사 API · 검사 기록 (services.py 에 검사 흐름, tasks.py 에 Celery 작업)
│   ├── ai_gateway/               FastAPI 호출 통로
│   ├── dashboard/                원본 · 마트 · 관리자 통계
│   ├── safety/                   작업자 쓰러짐 판정 · 라인 정지 · 재가동 (S4)
│   ├── templates/                base.html · inspections/main.html · history.html · dashboard/dashboard.html
│   └── static/                   css/style.css · js/api.js · auth.js · main.js · history.js · dashboard.js
├── ai_service/                   FastAPI AI 서버 (:8001)
│   ├── Dockerfile · .dockerignore  AI 이미지
│   └── app/                      main.py · model.py · config.py
└── AI/                           이전 교과 결과 (모델 학습 · 평가 · 라벨링 도구)
    └── detection-model/          학습 코드 · 결과 · 모델 (가중치 *.pt · *.onnx 는 Git 제외)
```

02 ~ 05 는 길어서 폴더 하나에 장별 파일로 나눴습니다. 폴더의 `README.md` 에 목차와 읽는 법이 있고, **장 번호 = 파일 앞 번호**입니다.

---

## 4. 핵심 성능 및 개선 결과

| 구분 | 지금까지 결과 | 자세히 |
| --- | --- | --- |
| 웹 · API 검증 | 자동 테스트 161개 통과 (AI 서버 · Redis 없이, PostgreSQL, 2026-12-31) | [05 실행검증및연결도 2장](docs/05_실행검증및연결도/02_실제실행검증.md) |
| AI 서빙 | 실제 모델 추론 연결 (2026-12-08 exp001 → 지금은 `bundle02_B`), AI 서버 장애 시 503 안내 + 검사 실패(`FAILED`) 기록 | [05 실행검증및연결도 2장](docs/05_실행검증및연결도/02_실제실행검증.md) |
| Docker 실행 | 코드 한 줄(`AI_SERVER_URL`)만 고치고 5개 컨테이너로 실행, 기존 DB 복원(24 = 24건) · 실제 검사 · 자동 테스트 (당시 84개) · 컨테이너 다시 만들어도 데이터 유지 (V-DOCKER-01 ~ 12) | [05 실행검증및연결도 4장](docs/05_실행검증및연결도/04_Docker실행검증.md) |
| 작업자 쓰러짐 (S4) | 관절 좌표만 받아 규칙으로 쓰러짐 판정 → 약 0.8초 안에 라인 정지 · 검사 접수 409 · Discord 알림, 관리자 재가동까지 멈춘 시간 지표 (V-SAFETY-01 ~ 12) | [05 실행검증및연결도 5장](docs/05_실행검증및연결도/05_S4작업자쓰러짐검증.md) |
| 비동기 처리 | 버튼 → 첫 응답 **2166 ms → 28 ms** (접수만 하고 응답). 전체 완료 시간은 약 2.1초로 같음 (AI 추론 시간은 그대로). Worker · Redis · FastAPI 가 멈춰도 실패 기록 · 안내 (V-ASYNC-01 ~ 08) | [05 실행검증및연결도 3장](docs/05_실행검증및연결도/03_Redis_Celery비동기검증.md) |
| AI 모델 성능 | Final Test 70장 (이물 369개 · 1회 평가): 이전 `exp001` → 지금 `bundle02_B` 로 재현율 **81.8% → 90.0%**, 정밀도 78.2% → 83.6%, mAP50 0.701 → 0.782, 놓침 67 → 37개. 장당 278 → 391 ms. 갈변은 19개 중 7개로 아직 약함 | [07 AI실험및성능개선보고서 6 · 7 · 10장](docs/07_AI실험및성능개선보고서.md) |
| 시스템 모니터링 · 최적화 | 병목은 AI 추론 (약 2초 · 한 번에 1건): 1장 2.1초 → 1초 간격 30장이면 평균 약 13초. Worker 2 → 8 은 같은 조건 재측정에서 개선 없음. Grafana → Discord 알림 3개: 완료시간 5초 초과 · AI 서버 꺼짐 · 실패율 20% 초과 (AI 서버를 멈추면 6초 · 9초 만에 Firing, Resolved 까지 확인) | [08 시스템모니터링및최적화보고서](docs/08_시스템모니터링및최적화보고서.md) |
| Kubernetes 배포 · 확장 | Minikube 에 7개 서비스 배포. Worker · AI Pod 를 1 → 2개로 늘리면 수집 대상이 5 → 7개로 자동으로 늘고 검사 4건 모두 성공. AI Pod 만 2개로 늘리면 30장 평균 완료시간 **43.4초 → 26.6초** (38.7% 감소, 같은 PC 반복 측정 36.8%). AI Pod 를 지우면 6.6초 만에 새 Pod 가 준비되고 다시 검사됨 (1회 측정). CPU 부하가 커지면 AI Pod 가 자동으로 1 → 2개, 끝나면 다시 1개 (HPA). 시나리오 S1 ~ S4 를 Kubernetes 로 연결: 검사 중 AI Pod 가 죽어도 2개면 실패 0건, 쓰러짐으로 멈춘 라인은 Django · DB Pod 가 바뀌어도 정지 유지 | [10 서비스배포및운영보고서 5장](docs/10_서비스배포및운영보고서.md) |
| EC2 배포 · CI/CD | AI 서버를 ONNX 로 바꿔 이미지 **4.37 GB → 1.24 GB**, AWS EC2 `t3.micro`(메모리 1 GB)에서 실행. 코드를 머지하면 추론 검사를 통과한 이미지만 EC2 에 자동 배포 (2번 확인). 웹에서 보낸 실제 사진도 EC2 가 검사해 이물 5개 검출, 전체 8.8초 (1회 측정) | [10 서비스배포및운영보고서 2-2 · 3장](docs/10_서비스배포및운영보고서.md) |

---

## 5. 팀원별 역할 및 개인 기여도

| 팀원 | 담당 | 직접 구현한 내용 · 문제 해결 |
| --- | --- | --- |
| 심준형 | 관리자 대시보드(`dashboard` 앱, S1 ~ S3 · `/dashboard/`), 검사 이력 목록 API(I2), 작업자 쓰러짐 S4(`safety` 앱), Kubernetes 배포(`deploy/`), EC2 배포 · 자동 배포 검증 | 작성 예정 |
| 김하민 | 검사 이력(`inspections` I3 ~ I5 · `/history/`), Kubernetes 자동 확장(HPA) 실험 | 작성 예정 |
| 박건 | 모니터링(지표 · Grafana 대시보드 · Discord 알림 · 실험 S1 ~ S3), AI 추론 잠금 · 판정 Django 이동, Kubernetes 알림 실험, FastAPI CI · ONNX 전환 · EC2 자동 배포 스크립트 | 작성 예정 |

---

## 6. 프로젝트 실행 방법

검사를 하려면 **PostgreSQL · Redis 와 세 프로그램(FastAPI · Django · Celery Worker)을 모두** 켜야 합니다. 방법은 두 가지입니다.

- **A. Docker 로 실행 (권장, 11회차~)** — 명령 몇 개로 5개를 한 번에 켭니다. 바로 아래 "Docker 로 실행".
- **B. PC 에서 직접 실행** — 터미널을 3개 열어 FastAPI · Django · Worker 를 각각 실행합니다. 그 아래 "준비"부터.
- **C. Kubernetes (Minikube) 로 실행 (13회차)** — 같은 이미지로 7개 서비스를 Minikube 에 배포합니다. 아래 "Kubernetes 로 실행".

### Docker 로 실행

준비: Docker Desktop(WSL 연동) 또는 Docker Engine + Compose v2, 모델 `AI/detection-model/models/bundle/bundle02_B_best.onnx` (Git 제외, 팀원에게 받기). 레포 루트에서 실행합니다.

1. 환경변수 파일 만들기 → `.env` 를 열어 `DJANGO_SECRET_KEY`(아래 두 번째 명령으로 만든 값) · `DB_PASSWORD` · `POSTGRES_PASSWORD` 세 개를 적기 (`GRAFANA_ADMIN_PASSWORD` 는 선택, 없으면 `admin`) (`.env` 는 Git 에 안 올라감)

```bash
cp .env.example .env
```
```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"
```

`DJANGO_SECRET_KEY` 가 없으면 Django 가 켜지지 않습니다. 12월 23일 이전에 만든 `.env` 를 쓰고 있으면 이 줄을 추가합니다. 값을 바꾸면 이미 로그인한 사람은 다시 로그인해야 합니다.

2. 이미지 빌드 (처음엔 AI 이미지 때문에 몇 분)

```bash
docker compose build
```

3. DB · Redis 먼저 켜기 → `docker compose ps` 에서 둘 다 `healthy` 확인

```bash
docker compose up -d postgres redis
```

4. **처음 한 번만** 업무용 계정 · DB 만들기 (비밀번호는 `.env` 의 `DB_PASSWORD`)

```bash
docker compose exec postgres createuser -U postgres -P --createdb kimchi_app
```
```bash
docker compose exec postgres createdb -U postgres -O kimchi_app kimchi_vision
```

5. **처음 한 번만** 테이블 준비 — 둘 중 하나

새로 시작 (빈 DB, 관리자 계정은 `createsuperuser` 로 따로)
```bash
docker compose run --rm django python manage.py migrate
```

기존 PC DB 를 옮겨 올 때 (PC 에서 `pg_dump -h 127.0.0.1 -U kimchi_app -d kimchi_vision -Fc -f ~/backup.dump` 로 먼저 백업, 레포 밖에 둠)
```bash
docker compose exec -T postgres pg_restore -U postgres -d kimchi_vision --no-owner --role=kimchi_app < ~/backup.dump
```

6. 전체 켜기 → 브라우저 http://127.0.0.1:8000

```bash
docker compose up -d
```

| 할 일 | 명령 |
| --- | --- |
| 상태 보기 (7개 Up, 3개 healthy) | `docker compose ps` |
| 로그 보기 | `docker compose logs -f django worker fastapi` |
| 테스트 (161개) | `docker compose run --rm django python manage.py test` |
| 끄기 (데이터 유지) | `docker compose down` |
| 코드 고친 뒤 다시 | `docker compose up -d --build` |

- **`docker compose down -v` 는 쓰지 마세요** — DB 볼륨까지 지워집니다 (공통개발규약 DK-09).
- PC 에 여는 포트: 8000(Django) · 8001(FastAPI) · 5434(DBeaver 로 컨테이너 DB 보기, PC 원래 DB 5432 와 구분) · 9090(Prometheus) · 3000(Grafana). 다른 프로그램이 8000 · 8001 을 쓰고 있으면 먼저 끕니다.
- 검사 사진은 PC 의 `backend/media/`, 모델은 PC 의 `AI/detection-model/models/bundle/` 를 컨테이너가 그대로 씁니다 (이미지에 안 들어감).
- 모니터링 (12회차): `compose.override.yaml` 이 자동으로 합쳐져 Prometheus(http://127.0.0.1:9090) · Grafana(http://127.0.0.1:3000, `admin` / `.env` 의 `GRAFANA_ADMIN_PASSWORD`, 없으면 `admin`)도 같이 켜집니다. 수집 대상은 `monitoring/prometheus.yml`. 이 파일을 고친 뒤에는 `docker compose up -d --force-recreate prometheus`.
- 대시보드: Grafana → Dashboards → New → **Import** → `monitoring/grafana/kimchi-pipeline.json` 올리기 → 데이터 소스 `prometheus` 선택 (규칙은 [공통개발규약 14장](docs/reference/공통개발규약.md))
- 모니터링 실험 S1 ~ S3 (레포 밖 사진 폴더, 아이디 · 비밀번호는 실행 중에 입력): `python3 scripts/s1_load.py --images ~/사진폴더` (S1 Worker 늘리기 · `.env` 의 `WORKER_CONCURRENCY=8` 후 `docker compose up -d worker`) · `scripts/s2_ai_stop.py` (AI 서버 30초 멈춤) · `scripts/s3_camera_burst.py` (30초 끊긴 뒤 몰림)
- 모니터링 실험 S4 작업자 쓰러짐 (영상 · 관절 JSON 은 레포 밖): ① 공개 데이터셋 UR Fall Detection 의 cam0 **RGB** zip 을 `~/ai_vision/fall_videos/` 에 풀기 ② 영상 폴더에서 `uv run ~/ai_vision/kimchi-vision/scripts/fall_extract.py --src . --out ../fall_skeletons` (필요한 패키지는 uv 가 임시 환경에 설치) ③ 서버 없이 규칙 확인 `python3 scripts/s4_rules_check.py ~/ai_vision/fall_skeletons` ④ 카메라 흉내 `python3 scripts/s4_fall_replay.py --json ~/ai_vision/fall_skeletons/fall-01-cam0-rgb.json` → 라인 정지 ⑤ 관리자로 `POST /safety/api/line/resume/` 재가동. 대시보드는 `monitoring/grafana/kimchi-safety.json` Import. Discord 알림은 `.env` 의 `DISCORD_WEBHOOK_URL` (비우면 알림만 건너뜀, 주소는 깃에 올리지 않음)
- 검증 결과: [05 실행검증및연결도 4장](docs/05_실행검증및연결도/04_Docker실행검증.md) · S4 는 [5장](docs/05_실행검증및연결도/05_S4작업자쓰러짐검증.md)

### Kubernetes 로 실행

처음 한 번: 이미지 이름표 · Minikube 시작 · 이미지 · 모델 넣기 · YAML 12개 적용 · 관리자 계정 만들기 — [deploy/k8s/README.md](deploy/k8s/README.md) 순서대로.

그다음부터는 한 줄로 켭니다 (클러스터 시작 → 7개 Ready 대기 → 포트포워딩 4개 → 응답 확인).

```bash
./deploy/start_k8s.sh
```

| 서비스 | 주소 |
| --- | --- |
| Django | http://localhost:18000 |
| FastAPI | http://localhost:18001/docs |
| Prometheus | http://localhost:19090/targets |
| Grafana | http://localhost:13000 |

- 끄기: `pkill -f 'port-forward svc/'` → `minikube stop -p kimchi-k8s` (데이터 유지). **`minikube delete` 는 쓰지 마세요** — DB 저장공간까지 지워집니다.
- Docker 의 DB 는 옮기지 않고 새로 시작합니다 (관리자 계정 `admin_k8s` 따로).
- 배포 결과 · 자동 복구 · 확장 · HPA · 알림 실험: [10 서비스배포및운영보고서 4 · 5장](docs/10_서비스배포및운영보고서.md), 규칙은 [공통개발규약 15장](docs/reference/공통개발규약.md).

아래부터는 **B. PC 에서 직접 실행** 방법입니다.

### 준비

- Python 3.12 이상, [uv](https://docs.astral.sh/uv/), PostgreSQL 18 (WSL Ubuntu 기준 아래 "DB 준비"), Redis (아래 "Redis 준비")
- 모델 가중치 `bundle02_B_best.onnx` 를 아래 위치에 넣기 (Docker 와 같은 파일) (NDA 라 Git 에 없음 · `.pt` 만 있으면 `uv run scripts/export_onnx.py <.pt 경로>` 로 변환)

```
AI/detection-model/models/bundle/bundle02_B_best.onnx
```

| 모델 항목 | 내용 |
| --- | --- |
| 모델 | `kimchi-yolo11-bundle02_B_onnx` (YOLO11, 사진을 1280 창으로 나눠 추론 · conf 0.25) |
| 받는 곳 | 팀원에게 직접 받기 |
| 맞는 파일인지 확인 | AI 서버를 켠 뒤 http://127.0.0.1:8001/health 의 `model_file` 이 `bundle02_B_best.onnx` |
| 다른 위치에 둘 때 | 환경변수 `AI_MODEL_PATH` 로 경로 지정 (옛 이름 `MODEL_PATH` 도 읽음). 다른 모델로 바꾸면 `AI_MODEL_KEY` 도 AI 서버 · Django 양쪽에 같은 값으로 |
| 모델 없이 테스트할 때 | `backend/.env` 에 `AI_USE_MOCK=true` → AI 서버 없이 가짜 결과(insect 1개)로 검사 흐름 확인. 테스트 · CI 전용, 실제 운영에서는 `false` |
| AI 서버 환경 | Python 3.12 · onnxruntime 1.32.0 (CPU, PyTorch 없음) · fastapi 0.165.0 (`ai_service/uv.lock` 고정) |

### DB 준비 (PostgreSQL, 처음 한 번)

DB 이름 `kimchi_vision`, 앱 전용 계정 `kimchi_app` 을 씁니다 (공통개발규약 11장). 비밀번호는 각자 정해서 `.env` 에만 적습니다.

```bash
sudo apt update
```
```bash
sudo apt install -y postgresql
```
```bash
sudo service postgresql start
```
```bash
sudo -u postgres createuser --createdb --pwprompt kimchi_app
```
```bash
sudo -u postgres createdb --owner=kimchi_app kimchi_vision
```

- `--createdb` 는 `manage.py test` 가 테스트용 DB 를 만들고 지우는 데 필요합니다. 슈퍼유저 권한은 주지 않습니다.
- WSL 을 다시 켜면 서버가 꺼져 있을 수 있습니다. 그때는 `sudo service postgresql start` 만 다시 합니다. 켜져 있는지는 `pg_lsclusters` 의 `online` 으로 확인합니다.

접속 정보 파일을 만듭니다. `backend/.env.example` 을 복사한 뒤 `backend/.env` 의 `DB_PASSWORD` 에 위에서 정한 비밀번호를, `DJANGO_SECRET_KEY` 에 `python3 -c "import secrets; print(secrets.token_urlsafe(50))"` 로 만든 값을 넣습니다. `.env` 는 Git 에 올라가지 않습니다.

```bash
cd backend
```
```bash
cp .env.example .env
```

| 변수 | 예시값 | 뜻 |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | (각자) | 로그인 · JWT 서명용 비밀 키 (없으면 Django 가 안 켜짐) |
| `DJANGO_DEBUG` | `true` | 개발 모드. `runserver` 로 실행할 때 `false` 면 CSS · JS 가 안 보일 수 있음 |
| `DB_NAME` | `kimchi_vision` | DB 이름 |
| `DB_USER` | `kimchi_app` | 앱 전용 계정 |
| `DB_PASSWORD` | (각자) | 계정 비밀번호 |
| `DB_HOST` | `127.0.0.1` | DB 서버 주소 |
| `DB_PORT` | `5432` | DB 서버 포트 |
| `CELERY_BROKER_URL` | `redis://127.0.0.1:6379/0` | 작업 대기열(Redis) 주소 |

데이터: 2026-12-10 전환 때 SQLite 기록은 옮기지 않고 **새로 시작**했습니다 (개발용 테스트 데이터, 05 실행검증및연결도 2장). 전환 전 SQLite DB · `media/` 는 레포 밖 백업과 Git 태그 `before-postgresql` 로 보관합니다. 새 DB 에서는 관리자 계정(`createsuperuser`)과 일반 계정(화면 회원가입)을 다시 만듭니다.

### Redis 준비 (작업 대기열, 처음 한 번)

```bash
sudo apt install -y redis-server
```
```bash
sudo service redis-server start
```
```bash
redis-cli ping
```

- `PONG` 이 나오면 켜진 것입니다. `127.0.0.1` 에만 열립니다(기본 설정 `bind 127.0.0.1 ::1`).
- WSL 을 다시 켜면 PostgreSQL 처럼 `sudo service redis-server start` 를 다시 합니다. Redis 가 꺼져 있으면 검사 버튼에 503 "검사 요청을 접수하지 못했습니다" 가 나오고 실패로 기록됩니다.

### AI 서버 (FastAPI, 8001)

```bash
cd ai_service
```
```bash
uv sync
```
```bash
uv run uvicorn app.main:app --reload --port 8001
```

확인: http://127.0.0.1:8001/health (`"status": "ok"` 면 모델 로딩 완료) · Swagger: http://127.0.0.1:8001/docs

- `127.0.0.1` 에만 열립니다(외부에서 접속 불가, 브라우저는 FastAPI 를 직접 부르지 않음).
- AI 서버를 켜지 않고 검사하면 503 "AI 서버에 연결할 수 없습니다" 가 나오고 검사는 실패로 기록됩니다.

### 웹 서버 (Django, 8000)

```bash
cd backend
```
```bash
uv sync
```
```bash
uv run python manage.py migrate
```

`migrate` 는 PostgreSQL 에 빈 테이블을 만듭니다(데이터는 옮기지 않음). Django 가 PostgreSQL 에 붙었는지는 아래로 확인합니다 (`postgresql kimchi_vision kimchi_app` 이면 성공).

```bash
uv run python manage.py shell -c "from django.db import connection; s = connection.settings_dict; print(connection.vendor, s['NAME'], s['USER'])"
```
```bash
uv run python manage.py runserver
```

접속: http://127.0.0.1:8000

관리자 통계 API 와 Admin(`/admin/`)은 관리자 계정이 필요합니다.

```bash
uv run python manage.py createsuperuser
```

### Celery Worker (검사 실행, 새 터미널)

```bash
cd backend
```
```bash
uv run celery -A config worker -l info --concurrency 2
```

- `celery@… ready.` 가 나오고 `[tasks]` 에 `inspections.tasks.inspection_run_task` 가 보이면 준비 완료입니다.
- Worker 가 꺼져 있으면 검사는 "대기 중"으로 남았다가 Worker 를 켜면 처리됩니다. `tasks.py` · `services.py` 를 고쳤으면 Worker 를 껐다 켭니다 (`Ctrl+C` 후 다시 실행).

### 테스트

```bash
uv run python manage.py test
```

- AI 서버 · Redis · Worker 없이 161개가 통과해야 합니다 (2026-12-31 기준, PostgreSQL). PostgreSQL 은 켜져 있어야 합니다. 모델을 고쳤으면 `uv run python manage.py makemigrations --check --dry-run` 도 실행합니다.
- `uv` 없이 `pip install -r requirements.txt` 로 설치해도 됩니다 (새 가상환경에서 확인, 05 실행검증및연결도 V-DB-13).

---

## 7. 상세 산출물 링크

**Ⅰ. 소프트웨어 설계 및 개발**

| 문서 | 내용 |
| --- | --- |
| [01_기능정의서](docs/01_기능정의서.md) | 무엇을 개발하는가? 서비스 범위 · 기능 ID · 판정 기준 |
| [02_DB설계서](docs/02_DB설계서/README.md) | 데이터를 어떻게 연결 · 저장 · 계산하는가? ERD · 테이블 · Lakehouse · Mart · KPI · 매핑 |
| [03_API명세서](docs/03_API명세서/README.md) | 어떤 데이터를 주고받는가? API 목록 · 요청 · 응답 · 인증 · 권한 |
| [04_화면설계서](docs/04_화면설계서/README.md) | 화면에서 어떻게 동작하는가? 화면 요소 · 버튼 동작 · 상태별 처리 |
| [05_실행검증및연결도](docs/05_실행검증및연결도/README.md) | 실제 코드가 어떻게 실행되는가? 기능별 파이프라인 · 실행 검증 |

**Ⅱ. AI 모델 개발**

| 문서 | 내용 |
| --- | --- |
| [06_AI모델개발계획및설계서](docs/06_AI모델개발계획및설계서.md) | (작성 예정) 어떤 목표와 기준으로 AI 모델을 개발하는가? |
| [07_AI실험및성능개선보고서](docs/07_AI실험및성능개선보고서.md) | (작성 예정) 무엇을 왜 바꿨고 어떤 결과를 얻었는가? |

**Ⅲ. 모니터링 · 장비 연동 · 배포**

| 문서 | 내용 |
| --- | --- |
| [08_시스템모니터링및최적화보고서](docs/08_시스템모니터링및최적화보고서.md) | 시스템 문제를 어떻게 발견하고 개선했는가? 지표 M01 ~ M06 · 실험 A ~ D · Worker 8 비교 · Grafana 알림 |
| [09_EdgeAI및장비연동보고서](docs/09_EdgeAI및장비연동보고서.md) | (작성 예정) AI 서비스를 실제 장비와 어떻게 연결했는가? |
| [10_서비스배포및운영보고서](docs/10_서비스배포및운영보고서.md) | 서비스를 어떻게 배포하고 운영했는가? 배포 아키텍처 · Docker · EC2 · CI/CD · Kubernetes (실험 K8S-C · E · F · H · 시나리오 S1 ~ S4, 운영 기록) |

**참고 문서**

| 문서 | 내용 |
| --- | --- |
| [공통개발규약](docs/reference/공통개발규약.md) | 어떤 규칙으로 개발하는가? |
