#!/usr/bin/env bash
# [내 PC · WSL] 30초마다 main 의 FastAPI CI 결과를 확인하고, 새로 성공한 실행이 있으면 EC2 에 자동 배포한다.
# self-hosted runner 대신 쓰는 방식 (공개 저장소 · 팀 저장소 설정 변경 없이 가능, 교안 8-2).
# 사용법 : bash deploy/ec2/watch.sh   (종료 : Ctrl + C)
# 이 창이 켜져 있는 동안 main 에 FastAPI 변경이 머지되면 내 EC2 로 배포된다.

# 오류 발생 시 실행 중단
set -euo pipefail

# 프로젝트 최상위 폴더로 이동
cd "$(dirname "$0")/../.."

# 현재 GitHub 저장소 (simpson92/kimchi-vision)
REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)

# main 에 push(머지)로 실행된 가장 최근 CI 정보 : 실행ID 시도번호 커밋SHA 상태 결과
# (PR 에서 돈 CI 는 Artifact 가 없으므로 event=push 만 본다)
latest_ci() {
  gh api "repos/$REPO/actions/workflows/ai-ci.yml/runs?branch=main&event=push&per_page=1" \
    --jq '.workflow_runs[0] | [.id, .run_attempt, .head_sha, .status, (.conclusion // "-")] | @tsv'
}

# 시작할 때의 최신 실행은 "이미 본 것" 으로 기록 → 다음 실행부터 배포
read -r ID ATTEMPT SHA STATUS CONCLUSION <<< "$(latest_ci)"
SEEN="$ID-$ATTEMPT"

echo "================================"
echo "CI/CD 자동 배포 감시 시작"
echo "저장소: $REPO"
echo "다음 main CI 부터 자동 배포합니다."
echo "종료하려면 Ctrl+C"
echo "================================"

# 30초마다 확인
while sleep 30; do
  read -r ID ATTEMPT SHA STATUS CONCLUSION <<< "$(latest_ci)"

  # CI 가 아직 끝나지 않았으면 대기
  [[ "$STATUS" == "completed" ]] || continue
  # 이미 확인한 실행이면 건너뛰기
  [[ "$ID-$ATTEMPT" != "$SEEN" ]] || continue

  # CI 가 실패하면 배포하지 않음
  if [[ "$CONCLUSION" != "success" ]]; then
    echo "CI 실패: 자동 배포 중단 ($ID)"
    SEEN="$ID-$ATTEMPT"
    continue
  fi

  # 그 사이 main 이 더 바뀌었으면 옛 버전은 건너뛰기
  # (조회가 실패하면 감시를 끄지 않고 30초 뒤 다시 시도)
  LATEST_SHA=$(gh api "repos/$REPO/commits/main" --jq .sha) || {
    echo "main 조회 실패: 30초 뒤 다시 시도"
    continue
  }
  if [[ "$SHA" != "$LATEST_SHA" ]]; then
    echo "이전 버전 배포 생략 ($SHA)"
    SEEN="$ID-$ATTEMPT"
    continue
  fi

  # CI 와 같은 규칙으로 태그 만들기
  TAG="$SHA-$ID-$ATTEMPT"
  D="$HOME/vision14-releases/$TAG"
  mkdir -p "$D"

  echo "CI 성공: $TAG"
  echo "Artifact 다운로드 시작"
  # 받다가 끊기면 덜 받은 폴더를 지우고 30초 뒤 다시 시도
  gh run download "$ID" --repo "$REPO" --name "ai-$TAG" --dir "$D" || {
    echo "Artifact 다운로드 실패: 30초 뒤 다시 시도"
    rm -rf "${HOME:?}/vision14-releases/${TAG:?}"
    continue
  }
  # 다 받은 뒤에만 "이미 본 것" 으로 기록 (배포가 실패해도 같은 버전을 반복하지 않음)
  SEEN="$ID-$ATTEMPT"

  # EC2 로 보내고 교체 · 검사
  if bash deploy/ec2/send.sh "$TAG"; then
    echo "CD 자동 배포 완료: $TAG"
  else
    echo "CD 자동 배포 실패: $TAG (EC2 는 이전 버전으로 복구 시도)"
  fi
done
