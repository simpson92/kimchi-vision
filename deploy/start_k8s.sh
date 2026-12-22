#!/usr/bin/env bash
# 김치 이물 검사 웹 — Kubernetes(Minikube) 전체 실행 + 포트포워딩 자동 연결
# 사용법: 레포 루트에서 ./deploy/start_k8s.sh
# 종료: minikube stop -p kimchi-k8s (minikube delete 는 데이터가 지워지므로 쓰지 않음)

set -e

PROFILE=kimchi-k8s
NS=kimchi
LOG_DIR=/tmp/kimchi-k8s-logs

k() {
    minikube -p "$PROFILE" kubectl -- --context="$PROFILE" "$@"
}

# 1. 기존 클러스터 시작 (YAML·PVC 데이터는 그대로 유지)
minikube start -p "$PROFILE"

# 2. 7개 Deployment 가 준비될 때까지 대기
for deploy in postgres redis fastapi django worker prometheus grafana
do
    k -n "$NS" rollout status deployment/"$deploy" --timeout=900s
done

# 2-1. Pod 가 실제로 Ready 가 될 때까지 대기
#      (minikube stop 뒤 다시 켜면 rollout status 는 예전 상태를 보고 바로 끝나므로 Pod 를 직접 확인)
k -n "$NS" wait pod \
    -l 'app in (postgres,redis,fastapi,django,worker,prometheus,grafana)' \
    --for=condition=Ready --timeout=900s

# 3. 포트가 이미 사용 중이면 중단 (이전 포트포워딩이 남아 있는 경우)
for port in 18000 18001 19090 13000
do
    if [ -n "$(ss -H -ltn "sport = :$port")" ]; then
        echo "포트 $port 사용 중. 기존 포트포워딩을 먼저 종료하세요: pkill -f 'port-forward svc/'"
        exit 1
    fi
done

# 4. 포트포워딩 4개를 백그라운드로 실행 (로그는 $LOG_DIR)
mkdir -p "$LOG_DIR"

forward() {
    nohup minikube -p "$PROFILE" kubectl -- --context="$PROFILE" \
        -n "$NS" port-forward svc/"$1" "$2" \
        > "$LOG_DIR/$1.log" 2>&1 < /dev/null &
}

forward django 18000:8000
forward fastapi 18001:8001
forward prometheus 19090:9090
forward grafana 13000:3000

# 5. 포트포워딩이 연결될 시간을 잠깐 기다린 뒤 전체 Pod 상태 확인
sleep 3

k -n "$NS" get pods

# 6. 각 서버 실제 응답 확인 (Django 는 /health/ 가 없어 첫 화면 상태 코드로 확인)
curl_check() {
    curl -fsS --retry 10 --retry-connrefused --retry-delay 1 --max-time 5 "$@"
    echo
}

curl_check -o /dev/null -w "django %{http_code}" http://localhost:18000/
curl_check http://localhost:18001/health
curl_check http://localhost:19090/-/ready
curl_check http://localhost:13000/api/health

echo "Kubernetes 전체 서비스 및 접속 연결 완료"
echo "Django     http://localhost:18000"
echo "FastAPI    http://localhost:18001/docs"
echo "Prometheus http://localhost:19090/targets"
echo "Grafana    http://localhost:13000"
