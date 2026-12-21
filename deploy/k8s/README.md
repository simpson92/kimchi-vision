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
docker tag "$(docker inspect --format '{{.Image}}' "$(docker compose ps -q fastapi)")" kimchi-ai:k8s
```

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
