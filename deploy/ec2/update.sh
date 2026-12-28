#!/usr/bin/env bash
# [EC2] 새 이미지를 등록하고 FastAPI 컨테이너를 교체한 뒤 추론 검사를 한다. 실패하면 이전 컨테이너로 되돌린다.
# 교안 STEP 5-3 수동 배포 명령을 옮긴 것. send.sh 가 EC2 로 보내서 실행한다.
# 우리 프로젝트 차이 : 이미지 kimchi-ai, 모델 폴더 연결(-v ~/vision14/models:/models:ro), 성공 뒤 안 쓰는 옛 이미지 정리.

# 명령어 실행 중 오류가 발생하면 중단
set -euo pipefail

# 전달받은 이미지 태그
TAG="${1:?배포할 TAG를 입력하세요}"
[[ "$TAG" =~ ^[0-9a-f]{40}-[0-9]+-[0-9]+$ ]]

IMAGE="kimchi-ai:$TAG"

# EC2 배포 폴더로 이동
cd "$HOME/vision14"

# 동시에 여러 배포가 실행되지 않도록 잠금
exec 9>update.lock
flock -n 9 || { echo "다른 배포가 진행 중입니다."; exit 1; }

# 이번 버전 폴더로 이동해서 필수 파일 확인
cd "$TAG"
test "$(cat tag.txt)" = "$TAG"
test -s ai.env
test -s probe.py

# EC2 에만 두는 운영 설정이 있으면 CI 설정(공개 모델) 대신 사용 → 배포해도 김치 모델이 유지됨
if [[ -s "$HOME/vision14/ai.prod.env" ]]; then
  cp "$HOME/vision14/ai.prod.env" ai.env
fi

# 설정에 적힌 모델 파일이 있는지 확인 (AI_MODEL_PATH=/models/파일이름)
test -f "$HOME/vision14/models/$(sed -n 's#^AI_MODEL_PATH=/models/##p' ai.env)" ||
  { echo "ai.env 의 모델 파일이 ~/vision14/models 에 없습니다."; exit 1; }

# 새 이미지 등록 (압축을 푸느라 시간이 걸림)
sudo -n docker load -i image.tar.gz
sudo -n docker image inspect "$IMAGE" >/dev/null

# 지금 실행 중인 컨테이너
OLD_ID=$(sudo -n docker inspect -f '{{.Id}}' vision14-ai)

# 지난 배포의 백업 컨테이너가 있으면 정리 (실행 중인 백업은 지우지 않음 → 오류로 멈춤)
if sudo -n docker inspect vision14-previous >/dev/null 2>&1; then
  sudo -n docker rm vision14-previous
fi

# 지금 컨테이너를 백업 이름으로 바꾸기
sudo -n docker rename "$OLD_ID" vision14-previous

# 기존 컨테이너 중지 → 새 컨테이너 실행 → 추론 검사
# (메모리 1GiB 라 두 컨테이너를 동시에 켜지 않고, 먼저 끄고 새로 켠다)
if sudo -n docker stop "$OLD_ID" &&
   sudo -n docker run -d \
     --name vision14-ai \
     --restart unless-stopped \
     --env-file ai.env \
     -v "$HOME/vision14/models:/models:ro" \
     --log-opt max-size=5m \
     --log-opt max-file=2 \
     -p 127.0.0.1:8001:8001 \
     "$IMAGE" &&
   python3 probe.py 8001
then
  # 성공한 버전 기록
  echo "$TAG" > "$HOME/vision14/current"
  # 등록이 끝난 압축 파일 정리
  rm image.tar.gz
  # 어떤 컨테이너도 쓰지 않는 옛 이미지 정리 (지금 · 백업 이미지는 남음, 디스크 절약)
  sudo -n docker image prune -af >/dev/null
  echo "배포 성공: $TAG"
else
  echo "배포 실패: 이전 컨테이너 복구"
  sudo -n docker logs --tail 30 vision14-ai || true
  # 실패한 새 컨테이너 제거 후 이전 컨테이너 되살리기
  sudo -n docker rm -f vision14-ai || true
  sudo -n docker rename "$OLD_ID" vision14-ai
  sudo -n docker start "$OLD_ID"
  exit 1
fi
