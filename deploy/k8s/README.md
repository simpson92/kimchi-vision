# deploy/k8s — Kubernetes (Minikube) 배포 설정

13회차 Kubernetes 실습용 YAML 13개입니다. Docker Compose 에서 만든 Docker 이미지를 Minikube 에서 그대로 씁니다.

## 먼저 준비할 것 (처음 한 번)

직접 만든 이미지 2개는 `imagePullPolicy: Never` 라서, **아래 이름의 이미지가 Minikube 안에 있어야** Pod 가 뜹니다. 없으면 `ErrImageNeverPull` 로 멈춥니다. 공식 이미지 4개(`postgres:18` · `redis:8` · `prom/prometheus:v3.13.5` · `grafana/grafana:13.3.0`)는 없으면 인터넷에서 자동으로 받습니다.

| 이미지 | 쓰는 파일 | 만드는 방법 |
| --- | --- | --- |
| `kimchi-backend:1.5` | 06-migrate · 07-django · 08-worker · 12-beat | `docker compose build django` 로 만든 이미지 그대로 |
| `kimchi-ai:k8s-onnx` | 05-fastapi | Docker Compose 로 **지금 실행 중인 fastapi 컨테이너의 이미지**에 이름표를 하나 더 붙임 (아래 명령) |

`kimchi-ai:k8s-onnx` 를 따로 붙이는 이유: `kimchi-ai:1.0` 이름표는 다시 빌드하면 새 이미지로 옮겨 가므로, 실제로 검증한 이미지를 고정해서 쓰기 위함입니다.

1. 실행 중인 fastapi 컨테이너의 이미지에 `kimchi-ai:k8s-onnx` 이름표 붙이기

```
docker tag "$(docker inspect --format '{{.Config.Image}}' "$(docker compose ps -q fastapi)")" kimchi-ai:k8s-onnx
```

`{{.Image}}`(이미지 ID)로 하면 Docker Desktop(containerd 이미지 저장소)에서 `No such image: sha256:…` 가 날 수 있어 이미지 **이름**(`kimchi-ai:1.0`)으로 붙입니다. 붙인 뒤 `docker images kimchi-ai` 에서 `1.0` 과 `k8s-onnx` 의 IMAGE ID 가 같은지 확인합니다. 컨테이너를 켠 뒤에 이미지를 다시 빌드했다면 `kimchi-ai:1.0` 이 새 이미지로 옮겨 가 있으므로, 먼저 `docker compose up -d --force-recreate fastapi` 로 컨테이너를 새로 만들고 검사 1건을 확인한 뒤에 붙입니다. 이미 `kimchi-ai:k8s-onnx` 가 있으면 이 명령을 다시 하지 않습니다.

2. Minikube 시작 (프로필 `kimchi-k8s`)

```
minikube start -p kimchi-k8s --driver=docker --container-runtime=containerd --cpus=4 --memory=8192
```

3. 이미지 넣기

```
minikube -p kimchi-k8s image load kimchi-backend:1.5
```
```
minikube -p kimchi-k8s image load kimchi-ai:k8s-onnx
```

4. 모델 파일 넣기 (05-fastapi 의 hostPath `/data/kimchi-models`, 레포에 없는 `.onnx` 파일)

```
minikube -p kimchi-k8s ssh -- sudo mkdir -p /data/kimchi-models
```
```
minikube -p kimchi-k8s cp <모델 경로>/bundle02_B_best.onnx kimchi-k8s:/data/kimchi-models/bundle02_B_best.onnx
```

모델을 바꾸면 새 파일을 같은 방법으로 넣고 `01-config.yaml` 의 `AI_MODEL_PATH` · `AI_MODEL_KEY` 를 고친 뒤 다시 적용하고 fastapi · django · worker 를 재시작합니다.

## 적용 순서

`00` → `01` → `02` → `03` · `04` → `05` → `06`(마이그레이션 Job 이 끝날 때까지 기다림) → `07` · `08` · `12` → `09` · `10`. `11-hpa.yaml` 은 자동 확장 실습 때만 적용합니다. 명령은 레포 루트에서 실행합니다.

1. 짧은 이름 `k` 만들기 (새 터미널마다 한 번)

```
k() { minikube -p kimchi-k8s kubectl -- --context=kimchi-k8s "$@"; }
```

2. 네임스페이스 · 설정 · 저장공간

```
k apply -f deploy/k8s/00-namespace.yaml -f deploy/k8s/01-config.yaml -f deploy/k8s/02-storage.yaml
```

3. DB · Redis · AI 서버를 띄우고 준비될 때까지 기다리기

```
k apply -f deploy/k8s/03-postgres.yaml -f deploy/k8s/04-redis.yaml -f deploy/k8s/05-fastapi.yaml
```
```
k -n kimchi wait pod -l 'app in (postgres,redis,fastapi)' --for=condition=Ready --timeout=900s
```

4. DB 테이블 만들기 (Job 이 끝날 때까지 기다림)

```
k apply -f deploy/k8s/06-migrate.yaml
```
```
k -n kimchi wait job/migrate --for=condition=Complete --timeout=300s
```

5. Django · Worker · Beat · Prometheus · Grafana

```
k apply -f deploy/k8s/07-django.yaml -f deploy/k8s/08-worker.yaml -f deploy/k8s/12-beat.yaml -f deploy/k8s/09-prometheus.yaml -f deploy/k8s/10-grafana.yaml
```

6. 전체 Ready 대기 · 포트포워딩 · 응답 확인

```
./deploy/start_k8s.sh
```

7. 관리자 계정 만들기 (이름은 팀 규칙 `admin_k8s`)

```
k -n kimchi exec -it deployment/django -- python manage.py createsuperuser
```

8. Grafana 첫 설정 (http://localhost:13000, 화면에서 한 번만)

- Connections → Data sources → Add data source → Prometheus → URL `http://prometheus:9090` → Save & test
- Dashboards → New → Import → `monitoring/grafana/kimchi-pipeline.json` 올리기 → 데이터 소스 선택 (S4 는 `kimchi-safety.json`)
- 알림 규칙은 [08 시스템모니터링및최적화보고서 4장](../../docs/08_시스템모니터링및최적화보고서.md) 값대로 만듭니다.

참고

- 네임스페이스: `kimchi`
- 서비스 이름은 Docker Compose 와 같습니다 (`django` · `fastapi` · `worker` · `postgres` · `redis` · `prometheus` · `grafana`). `beat` 는 접속할 일이 없어 Service 가 없습니다.
- 레이크하우스 파일(Bronze · Silver · Gold)은 PVC `lakehouse-data` 에 남습니다. Docker Compose 의 `backend/lakehouse/` 와는 별개입니다.
- DB 는 새 저장공간(PVC)을 씁니다. Docker 의 기존 데이터는 옮기지 않으므로 관리자 계정(`createsuperuser`)을 새로 만들어야 합니다.
- `01-config.yaml` 의 비밀번호 · `DJANGO_SECRET_KEY` 는 로컬 실습용 값입니다. 실제 비밀번호 · Discord 웹훅 주소는 넣지 않습니다.

## 매일 켜고 끄기

처음 한 번 위 순서로 적용한 뒤에는 YAML 을 다시 적용할 필요가 없습니다.

```
./deploy/start_k8s.sh
```

클러스터 시작 → 8개 Pod Ready 대기 → 포트포워딩 4개(아래 표) → 응답 확인까지 한 번에 합니다. 포트포워딩 로그는 `/tmp/kimchi-k8s-logs/`.

| 서비스 | 주소 | 계정 |
| --- | --- | --- |
| Django | http://localhost:18000 | `createsuperuser` 로 만든 계정 (팀 규칙 `admin_k8s`) |
| FastAPI | http://localhost:18001/docs | 없음 |
| Prometheus | http://localhost:19090/targets | 없음 |
| Grafana | http://localhost:13000 | `admin` / `01-config.yaml` 의 `grafana-secret` 값 (`.env` 를 읽지 않음, Django 계정과 별개) |

끌 때 (데이터는 PVC 에 남음, **`minikube delete` 는 쓰지 않음**):

```
pkill -f 'port-forward svc/'
```
```
minikube stop -p kimchi-k8s
```

- "포트 사용 중" 으로 멈추면 이전 포트포워딩이 남은 것이므로 `pkill -f 'port-forward svc/'` 후 다시 실행합니다.
- Pod 가 바뀌면(삭제 · `scale` 축소) 그 Pod 에 붙어 있던 포트포워딩이 끊깁니다. 같은 방법으로 다시 켭니다.
- 부하 스크립트(`scripts/s1_load.py`)는 `127.0.0.1:8000` 으로 접속합니다. Docker Compose 를 멈춘 상태에서 `k -n kimchi port-forward svc/django 8000:8000` 을 하나 더 켜거나, `BASE_URL` 을 `http://127.0.0.1:18000` 으로 바꿔 실행합니다.
- 여러 장을 동시에 보내는 S3(`scripts/s3_camera_burst.py`)는 포트포워딩으로 보내면 접수가 `timed out` 됩니다. 새 터미널에서 `minikube -p kimchi-k8s service django -n kimchi --url` 을 켜 두고, 나온 주소를 `BASE_URL` 로 씁니다.
- 로그를 라벨로 볼 때(`k -n kimchi logs -l app=fastapi`)는 Pod 당 마지막 10줄만 나오므로 `--tail=-1` 을 붙입니다.

## S4 쓰러짐 Discord 알림 (선택)

웹훅 주소는 YAML 에 쓰지 않고, 루트 `.env` 의 `DISCORD_WEBHOOK_URL` 값을 클러스터 안 Secret `discord-secret` 으로만 넣습니다. 이 Secret 이 없어도 Django 는 정상으로 뜨고 S4 알림만 건너뜁니다. Grafana 알림(Contact point)과는 별개입니다.

```
k -n kimchi create secret generic discord-secret --from-literal=DISCORD_WEBHOOK_URL="$(grep '^DISCORD_WEBHOOK_URL=' .env | cut -d= -f2- | tr -d "\"'\r")"
```
```
k -n kimchi rollout restart deployment/django
```

Django Pod 가 바뀌므로 포트포워딩을 다시 켭니다.

## 이미 쓰던 클러스터를 ONNX 로 바꿀 때 (처음 한 번)

2026-12-28 부터 AI 서버는 `.onnx` 만 읽습니다. 옛 이미지(`kimchi-ai:k8s`)와 `.pt` 는 지우지 않아도 됩니다. 클러스터를 켠 상태에서, Docker Compose 로 ONNX 검사 1건을 확인한 뒤 위 "먼저 준비할 것"의 1번(이름표) · 3번(`kimchi-ai:k8s-onnx` 넣기) · 4번(모델 넣기)을 하고 아래를 실행합니다.

```
k apply -f deploy/k8s/01-config.yaml -f deploy/k8s/05-fastapi.yaml
```
```
k -n kimchi rollout status deployment/fastapi --timeout=900s
```
```
k -n kimchi rollout restart deployment/django deployment/worker
```

Django · Worker 는 설정(`AI_MODEL_KEY`)이 바뀌어도 스스로 다시 읽지 않아서 재시작합니다. 이 순서를 빠뜨리면 모델 이름이 달라 검사가 `FAILED` 가 됩니다. Pod 가 바뀌므로 포트포워딩도 다시 켭니다.

## Backend 이미지를 새 버전으로 바꿀 때

`compose.yaml` 과 `06` · `07` · `08` · `12` 의 이미지 버전을 같이 올린 뒤(예: `1.5` → `1.6`) 아래 순서로 합니다. 끝난 `migrate` Job 은 이미지를 바꿀 수 없어서 먼저 지웁니다(DB 데이터는 안 지워짐).

```
docker compose build django
```
```
minikube -p kimchi-k8s image load kimchi-backend:1.5
```
```
k -n kimchi delete job migrate
```
```
k apply -f deploy/k8s/01-config.yaml -f deploy/k8s/02-storage.yaml -f deploy/k8s/06-migrate.yaml
```
```
k -n kimchi wait job/migrate --for=condition=Complete --timeout=300s
```
```
k apply -f deploy/k8s/07-django.yaml -f deploy/k8s/08-worker.yaml -f deploy/k8s/12-beat.yaml
```
```
k -n kimchi rollout status deployment/django
```

Django Pod 가 바뀌므로 포트포워딩을 다시 켭니다.

## 자동 확장(HPA) 실습 때만

```
minikube -p kimchi-k8s addons enable metrics-server
```
```
k apply -f deploy/k8s/11-hpa.yaml
```

metrics-server 가 없으면 HPA `TARGETS` 가 `<unknown>` 이라 늘어나지 않습니다. 실습이 끝나면 `k -n kimchi delete hpa fastapi` 로 지웁니다(HPA 가 있으면 `k scale` 로 바꾼 개수를 다시 바꿈).

실행 결과와 실험(자동 복구 · 확장 · HPA · 알림)은 [docs/10 서비스배포및운영보고서 4 · 5장](../../docs/10_서비스배포및운영보고서.md).
