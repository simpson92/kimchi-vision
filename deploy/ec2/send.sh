#!/usr/bin/env bash
# [내 PC · WSL] 내려받은 Artifact 를 EC2 로 보내고, EC2 에서 update.sh 를 실행한다.
# 교안 STEP 5-2 수동 전송 명령을 옮긴 것. 사용법 : bash deploy/ec2/send.sh <TAG>
# 우리 프로젝트 차이 : 공개 모델 파일(ci/model/yolo11n.pt)도 EC2 의 ~/vision14/models 로 보낸다.

# 명령어 실행 중 오류가 발생하면 중단
set -euo pipefail

# 프로젝트 최상위 폴더로 이동 (이 파일은 deploy/ec2/ 에 있으므로 두 단계 위)
cd "$(dirname "$0")/../.."

# EC2 접속 정보 불러오기 (KEY · EC2_IP, 레포 밖 파일)
# shellcheck source=/dev/null
source "$HOME/.config/vision14/target"

# GitHub CI 에서 만든 이미지 태그 (커밋SHA-실행ID-시도번호)
TAG="${1:?배포할 TAG를 입력하세요}"
[[ "$TAG" =~ ^[0-9a-f]{40}-[0-9]+-[0-9]+$ ]]

# 내려받은 Artifact 위치와 버전 확인
D="$HOME/vision14-releases/$TAG"
test "$(cat "$D/tag.txt")" = "$TAG"

# 공개 테스트 모델이 없으면 내려받기 (NDA 모델 아님)
MODEL=ci/model/yolo11n.pt
if [[ ! -s "$MODEL" ]]; then
  mkdir -p ci/model
  curl -fsSL -o "$MODEL" https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
fi

# SSH 접속 옵션 : 처음 보는 서버는 거부, 비밀번호 질문 없이, 10초 안에 연결
SSH_OPTIONS=(
  -o StrictHostKeyChecking=yes
  -o BatchMode=yes
  -o ConnectTimeout=10
  -i "$KEY"
)

# EC2 에 이번 버전 폴더와 모델 폴더 만들기
ssh "${SSH_OPTIONS[@]}" ubuntu@"$EC2_IP" "mkdir -p ~/vision14/$TAG ~/vision14/models"

# 이미지 · 설정 · 테스트 · 배포 스크립트 전송
scp "${SSH_OPTIONS[@]}" \
  "$D/image.tar.gz" \
  "$D/ai.env" \
  "$D/tag.txt" \
  ci/probe.py \
  deploy/ec2/update.sh \
  "ubuntu@$EC2_IP:vision14/$TAG/"

# 공개 모델 전송 (이미 있어도 덮어씀, 5MB)
scp "${SSH_OPTIONS[@]}" "$MODEL" "ubuntu@$EC2_IP:vision14/models/"

# EC2 에서 컨테이너 교체 + 추론 검사
ssh "${SSH_OPTIONS[@]}" ubuntu@"$EC2_IP" "bash ~/vision14/$TAG/update.sh $TAG"
