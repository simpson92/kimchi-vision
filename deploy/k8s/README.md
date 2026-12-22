# deploy/k8s — Kubernetes (Minikube) 배포 설정

13회차 Kubernetes 실습용 YAML 12개입니다. 기존 Docker Compose 설정과 Python 코드는 바꾸지 않고, 이미 만든 Docker 이미지를 Minikube 에서 그대로 씁니다.

## 먼저 준비할 것 (처음 한 번)

YAML 이 쓰는 이미지는 모두 `imagePullPolicy: Never` 라서, **아래 이름의 이미지가 Minikube 안에 있어야** Pod 가 뜹니다. 없으면 `ErrImageNeverPull` 로 멈춥니다.

| 이미지 | 쓰는 파일 | 만드는 방법 |
| --- | --- | --- |
| `kimchi-backend:1.0` | 06-migrate · 07-django · 08-worker | Docker Compose 때 만든 이미지 그대로 |
| `kimchi-ai:k8s` | 05-fastapi | Docker Compose 로 **지금 실행 중인 fastapi 컨테이너의 이미지**에 이름표를 하나 더 붙임 (아래 명령) |

`kimchi-ai:k8s` 를 따로 붙이는 이유: `kimchi-ai:1.0` 이름표는 다시 빌드하면 새 이미지로 옮겨 가므로, 실제로 검증한 이미지를 고정해서 쓰기 위함입니다.

1. 실행 중인 fastapi 컨테이너의 이미지에 `kimchi-ai:k8s` 이름표 붙이기

```
docker tag "$(docker inspect --format '{{.Config.Image}}' "$(docker compose ps -q fastapi)")" kimchi-ai:k8s
```

`{{.Image}}`(이미지 ID)로 하면 Docker Desktop(containerd 이미지 저장소)에서 `No such image: sha256:…` 가 날 수 있어 이미지 **이름**(`kimchi-ai:1.0`)으로 붙입니다. 붙인 뒤 `docker images kimchi-ai` 에서 `1.0` 과 `k8s` 의 IMAGE ID 가 같은지 확인합니다.

2. Minikube 시작 (프로필 `kimchi-k8s`)

```
minikube start -p kimchi-k8s --driver=docker --container-runtime=containerd --cpus=4 --memory=8192
```

3. 이미지 넣기

```
minikube -p kimchi-k8s image load kimchi-backend:1.0
```
```
minikube -p kimchi-k8s image load kimchi-ai:k8s
```

4. 모델 파일 넣기 (05-fastapi 의 hostPath `/data/kimchi-models`, 레포에 없는 `.pt` 파일)

```
minikube -p kimchi-k8s ssh -- sudo mkdir -p /data/kimchi-models
```
```
minikube -p kimchi-k8s cp <모델 경로>/bundle02_B_best.pt kimchi-k8s:/data/kimchi-models/bundle02_B_best.pt
```

모델을 바꾸면 새 파일을 같은 방법으로 넣고 `01-config.yaml` 의 `AI_MODEL_PATH` · `AI_MODEL_KEY` 를 고친 뒤 다시 적용하고 fastapi · django · worker 를 재시작합니다.

## 적용 순서

`00` → `01` → `02` → `03` · `04` → `05` → `06`(마이그레이션 Job 이 끝날 때까지 기다림) → `07` · `08` → `09` · `10`. `11-hpa.yaml` 은 자동 확장 실습 때만 적용합니다.

- 네임스페이스: `kimchi`
- 서비스 이름은 Docker Compose 와 같습니다 (`django` · `fastapi` · `worker` · `postgres` · `redis` · `prometheus` · `grafana`).
- DB 는 새 저장공간(PVC)을 씁니다. Docker 의 기존 데이터는 옮기지 않으므로 관리자 계정(`createsuperuser`)을 새로 만들어야 합니다.
- `01-config.yaml` 의 비밀번호는 로컬 실습용 값입니다. 실제 비밀번호 · Discord 웹훅 주소는 넣지 않습니다.

## 매일 켜고 끄기

처음 한 번 위 순서로 적용한 뒤에는 YAML 을 다시 적용할 필요가 없습니다.

아래 `k` 는 새 터미널마다 한 번 정의하는 짧은 이름입니다.

```
k() { minikube -p kimchi-k8s kubectl -- --context=kimchi-k8s "$@"; }
```

```
./deploy/start_k8s.sh
```

클러스터 시작 → 7개 Pod Ready 대기 → 포트포워딩 4개(아래 표) → 응답 확인까지 한 번에 합니다. 포트포워딩 로그는 `/tmp/kimchi-k8s-logs/`.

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
- 로그를 라벨로 볼 때(`k -n kimchi logs -l app=fastapi`)는 Pod 당 마지막 10줄만 나오므로 `--tail=-1` 을 붙입니다.

## 자동 확장(HPA) 실습 때만

```
minikube -p kimchi-k8s addons enable metrics-server
```
```
k apply -f deploy/k8s/11-hpa.yaml
```

metrics-server 가 없으면 HPA `TARGETS` 가 `<unknown>` 이라 늘어나지 않습니다. 실습이 끝나면 `k -n kimchi delete hpa fastapi` 로 지웁니다(HPA 가 있으면 `k scale` 로 바꾼 개수를 다시 바꿈).

실행 결과와 실험(자동 복구 · 확장 · HPA · 알림)은 [docs/10 서비스배포및운영보고서 4 · 5장](../../docs/10_서비스배포및운영보고서.md).
