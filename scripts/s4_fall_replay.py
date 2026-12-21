"""
[S4 실험] 관절 좌표 JSON 을 "카메라인 척" Django 로 보냄
- fall_extract.py 가 만든 JSON 1개를 영상 속도 그대로 재생 (기본 초당 10프레임, 30fps 영상이면 3장마다 1장)
- 프레임마다 POST /safety/api/pose/ → 응답의 점수 · 쓰러짐 · 라인 상태를 보여 줌
- 쓰러짐이 확정돼도 끝까지 보냄 (진짜 카메라처럼) → 이미 정지면 기록은 더 안 생김
- 표준 라이브러리만 사용 · 로그인은 S1 스크립트 함수를 그대로 씀

실행 (레포 루트에서) :
  python3 scripts/s4_fall_replay.py --json ~/ai_vision/fall_skeletons/fall-01-cam0-rgb.json
"""
import argparse
import json
import time
from pathlib import Path

from s1_1_load import api_request, kimchi_login


def main():
    parser = argparse.ArgumentParser(description="S4 : 관절 좌표 재생 (카메라 흉내)")
    parser.add_argument("--json", required=True, help="fall_extract.py 결과 JSON (레포 밖)")
    parser.add_argument("--device", default="cam-line1", help="카메라 이름 (기본 cam-line1)")
    parser.add_argument("--fps", type=int, default=10, help="초당 보낼 프레임 수 (기본 10)")
    args = parser.parse_args()

    data = json.loads(Path(args.json).expanduser().read_text())
    step = max(1, round(data["fps"] / args.fps))
    frames = data["frames"][::step]
    token = kimchi_login()

    print(f"[S4] 시작 {time.strftime('%H:%M:%S')} · {data['source']} · {len(frames)}프레임 · 초당 {args.fps}")
    start = time.monotonic()
    sent, best, line = 0, 0.0, None
    for frame in frames:
        time.sleep(max(0, start + frame["t"] - time.monotonic()))
        body = json.dumps({"device": args.device, "frame": frame}).encode()
        result = api_request("/safety/api/pose/", token, body)
        sent += 1
        best = max(best, result["score"] or 0)

        if result["fall"]:
            print(f"  ★ 쓰러짐 확정 · 프레임 {frame['i']} ({frame['t']}초) · 기록 {result['fall_event_id']} · 라인 {result['line']}")
        elif result["line"] != line:
            print(f"  라인 {result['line']} · 프레임 {frame['i']} ({frame['t']}초)")
        line = result["line"]

    print(
        f"[S4] 끝 {time.strftime('%H:%M:%S')} · 걸린 시간 {time.monotonic() - start:.1f}초\n"
        f"  보냄 {sent} · 가장 높은 점수 {best:.2f} · 마지막 라인 상태 {line}"
    )


if __name__ == "__main__":
    main()
