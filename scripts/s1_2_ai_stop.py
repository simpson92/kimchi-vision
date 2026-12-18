"""
[S1-2 실험] 병목 중에 AI 서버가 멈춤 (12-4 모니터링 시나리오 기획서 v3)
- S1-1 과 같이 1초에 1장씩 보내다가, 10초쯤 FastAPI 를 30초 멈췄다가 다시 켬
- 실패가 어떻게 쌓이고, 다시 정상(큐 0)이 되기까지 얼마나 걸리는지 Grafana 로 봄

실행 (레포 루트에서) :
  python3 scripts/s1_2_ai_stop.py --images ~/kimchi_photos
"""
import argparse
import subprocess
import threading
import time

from s1_1_load import REPO_ROOT, images_load, kimchi_login, run


def fastapi(action):
    """docker compose stop · start fastapi"""
    print(f"  {time.strftime('%H:%M:%S')} docker compose {action} fastapi")
    subprocess.run(["docker", "compose", action, "fastapi"], cwd=REPO_ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description="S1-2 : 보내는 중에 AI 서버 멈춤")
    parser.add_argument("--images", required=True, help="레포 밖 김치 사진 폴더")
    parser.add_argument("--count", type=int, default=30, help="보낼 장수 (기본 30)")
    parser.add_argument("--stop-at", type=int, default=10, help="몇 초에 멈출지 (기본 10)")
    parser.add_argument("--stop-for", type=int, default=30, help="몇 초 동안 멈출지 (기본 30)")
    args = parser.parse_args()

    images = images_load(args.images, args.count)
    token = kimchi_login()

    threading.Timer(args.stop_at, fastapi, ["stop"]).start()
    threading.Timer(args.stop_at + args.stop_for, fastapi, ["start"]).start()
    run("S1-2", token, [(i, image) for i, image in enumerate(images)])


if __name__ == "__main__":
    main()
