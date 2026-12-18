"""
[S1-3 실험] 카메라 끊김 후 사진이 몰림 (12-4 모니터링 시나리오 기획서 v3) · 스크립트로 흉내
- 1초에 1장씩 10장 보냄 → 30초 동안 전송 끊김(그동안 30장 쌓임) → 다시 붙는 순간 30장을 한꺼번에 보냄
- 끊긴 동안 서버는 오류 없이 접수만 0 → 다시 붙을 때 큐가 치솟는지 봄
- 카메라 상태(kimchi_camera_up)는 라즈베리파이 수업 뒤 edge/camera_client.py 에서 추가 (P1)

실행 (레포 루트에서) :
  python3 scripts/s1_3_camera_burst.py --images ~/kimchi_photos
"""
import argparse

from s1_1_load import images_load, kimchi_login, run


def main():
    parser = argparse.ArgumentParser(description="S1-3 : 전송 끊김 뒤 한꺼번에 보내기")
    parser.add_argument("--images", required=True, help="레포 밖 김치 사진 폴더")
    parser.add_argument("--normal", type=int, default=10, help="끊기기 전 1초에 1장씩 보낼 장수 (기본 10)")
    parser.add_argument("--gap", type=int, default=30, help="끊긴 시간(초) = 쌓이는 장수 (기본 30)")
    args = parser.parse_args()

    images = images_load(args.images, args.normal + args.gap)
    token = kimchi_login()

    reconnect_at = args.normal + args.gap
    schedule = [(i, image) for i, image in enumerate(images[:args.normal])]   # 평소 : 1초에 1장
    schedule += [(reconnect_at, image) for image in images[args.normal:]]     # 다시 붙는 순간 : 쌓인 사진 전부
    run("S1-3", token, schedule)


if __name__ == "__main__":
    main()
