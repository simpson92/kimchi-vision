"""
웹의 "카메라 촬영" 버튼을 기다렸다가 사진을 찍어 보내는 프로그램
(강사 16-3 STEP 6)

1. 로그인
2. 1초마다 Django에 촬영 요청이 있는지 확인
3. 요청이 있으면 촬영 영역(ROI)만 1장 촬영, 원본은 photos 폴더에 보관
4. 사진을 Django로 전송 → 그다음은 웹이 검사 진행

실행
    python camera_agent.py             : 줄인 사진(sent.jpg) 전송
    python camera_agent.py --original  : 원본 사진 전송
종료는 Ctrl+C

win_camera_roi.py와 같은 폴더에 두어야 한다.
"""

import argparse
import getpass
import time

from datetime import datetime

import requests

from win_camera_roi import HOME, devices, prepare


# 배추 종이 위치에 맞춘 촬영 영역 (X, Y, W, H)
ROI = [1280, 1216, 3008, 2048]

# 배추 색이 잘 보이게 맞춘 노출 시간(us). USB를 뽑으면 카메라 값이 처음으로 돌아갈 수 있어 매번 맞춘다.
EXPOSURE_US = 15000.0


def prepare_camera(exposure):
    """카메라가 있는지 확인하고 노출 시간을 맞춘다."""

    gx, manager, found = devices()

    if not found:
        raise SystemExit("카메라를 찾지 못했습니다. USB를 확인하세요.")

    cam = manager.open_device_by_sn(found[0]["sn"])

    try:
        cam.ExposureAuto.set(gx.GxAutoEntry.OFF)
        cam.ExposureTime.set(exposure)
        print("카메라", found[0].get("model_name"), "노출", cam.ExposureTime.get(), "us")
    finally:
        cam.close_device()


class Web:
    """로그인을 유지하면서 Django에 요청을 보낸다."""

    def __init__(self, url):
        self.url = url
        self.client = requests.Session()
        self.client.trust_env = False
        self.refresh = None

    def set_tokens(self, data):
        self.client.headers["Authorization"] = "Bearer " + data["access"]
        self.refresh = data.get("refresh", self.refresh)

    def login(self, username, password):
        r = self.client.post(
            self.url + "/accounts/api/token/",
            json={"username": username, "password": password},
            timeout=10
        )
        if r.status_code == 401:
            raise SystemExit("로그인 실패. 아이디와 비밀번호를 확인하세요.")
        r.raise_for_status()
        self.set_tokens(r.json())

    def post(self, path, timeout=10, **kwargs):
        """access 토큰이 끝났으면(30분) 한 번 갱신하고 다시 보낸다."""

        r = self.client.post(self.url + path, timeout=timeout, **kwargs)

        if r.status_code == 401:
            # 만료된 토큰이 같이 가면 갱신도 거절되므로 헤더 없이 보냄
            new = self.client.post(
                self.url + "/accounts/api/token/refresh/",
                json={"refresh": self.refresh},
                headers={"Authorization": None},
                timeout=10
            )
            if new.status_code == 401:
                raise SystemExit("로그인이 끝났습니다. 프로그램을 다시 실행하세요.")
            new.raise_for_status()
            self.set_tokens(new.json())
            r = self.client.post(self.url + path, timeout=timeout, **kwargs)

        return r


def handle(web, shot_id, args):
    """요청 1개를 찍어서 보낸다."""

    # 폴더 이름: 시각_요청번호
    name = f"{datetime.now():%Y%m%d_%H%M%S}_shot{shot_id}"
    print(f"\n촬영 요청 {shot_id}번", flush=True)

    try:
        _, photo = prepare(
            argparse.Namespace(usb="auto", sample=None, roi=args.roi),
            name
        )
        (HOME / "test-id.txt").write_text(name, encoding="ascii")

        if args.original:
            photo = (HOME / "photos" / name / "original.jpg").read_bytes()

    except Exception as exc:
        print("촬영 실패", repr(exc), flush=True)
        web.post(f"/camera/api/shots/{shot_id}/fail/")
        return

    r = web.post(
        f"/camera/api/shots/{shot_id}/photo/",
        files={"image": (f"camera_{name}.jpg", photo, "image/jpeg")},
        timeout=30
    )

    if r.status_code == 202:
        print("Django 접수 완료 검사 번호", r.json()["job_id"], flush=True)
    else:
        print("Django 접수 실패", r.status_code, r.text[:200], flush=True)


def main():

    p = argparse.ArgumentParser()
    p.add_argument("--original", action="store_true", help="원본 사진 전송")
    p.add_argument("--roi", type=int, nargs=4, default=ROI, metavar=("X", "Y", "W", "H"))
    p.add_argument("--exposure", type=float, default=EXPOSURE_US, help="노출 시간(us)")
    p.add_argument("--url", default="http://127.0.0.1:18000", help="Django 주소")
    args = p.parse_args()

    prepare_camera(args.exposure)
    print("촬영 영역", args.roi)

    web = Web(args.url)

    try:
        web.login(input("아이디: ").strip(), getpass.getpass("비밀번호: "))
    except requests.RequestException as exc:
        raise SystemExit(f"웹에 연결할 수 없습니다. {exc}")

    print("연결 완료 · 웹에서 카메라 촬영 버튼을 누르세요 (종료 Ctrl+C)", flush=True)

    while True:

        try:
            r = web.post("/camera/api/shots/claim/")

            if r.status_code == 200:
                handle(web, r.json()["shot_id"], args)
                continue

            if r.status_code == 404:
                raise SystemExit("웹에 카메라 기능이 없습니다. 새 이미지(1.3)로 바꿨는지 확인하세요.")

            r.raise_for_status()
            time.sleep(1)

        except requests.RequestException as exc:
            print("통신 확인", exc, flush=True)
            time.sleep(3)


if __name__ == "__main__":

    try:
        main()

    except KeyboardInterrupt:
        print("촬영 대기 종료")
