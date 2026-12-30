"""
Windows 다흥카메라 ROI 촬영 및 이미지 전송 프로그램

1. 카메라 장치 확인
2. 카메라 센서 ROI 설정
3. 지정된 영역의 사진 한 장 촬영
4. 원본 및 전송용 이미지 저장
5. Django 요청 확인 및 사진 전송
"""

import argparse
import json
import importlib.util
import os
import sys
import time

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import requests
from PIL import Image


# ==================================================
# 0. 기본 환경 설정
# ==================================================

# 현재 Python 파일이 위치한 폴더
HOME = Path(__file__).resolve().parent

# Kubernetes Django의 카메라 연동 API 주소
API = "http://127.0.0.1:18000/api/camera/"

# 카메라 센서의 기본 촬영 영역(ROI)
# (왼쪽 시작점 X, 위쪽 시작점 Y, 가로 너비 W, 세로 높이 H)
# 단위: 픽셀
DEFAULT_ROI = (1216, 1536, 2944, 1728)


# ==================================================
# 1. 다흥카메라 SDK 및 연결 장치 확인
# ==================================================
def devices():
    """다흥카메라 SDK를 불러오고 연결된 카메라 목록을 반환한다."""

    # gxipy 설치 경로를 기록한 파일 확인
    config = HOME / "gxipy-path.txt"

    if config.is_file():
        sys.path.insert(
            0, config.read_text(encoding="utf-8").strip()
        )

    # gxipy를 찾지 못하면 Windows 설치 폴더에서 검색
    if importlib.util.find_spec("gxipy") is None:

        paths = set()

        for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):

            if os.getenv(key):

                root = Path(os.environ[key]) / "Daheng Imaging"

                if root.is_dir():
                    paths.update(
                        p.parent for p in root.rglob("gxipy/__init__.py")
                    )

        # SDK 설치 경로 확인
        if len(paths) != 1:
            raise RuntimeError(
                "gxipy 위치를 확인하세요. 교안의 gxipy 문제 해결 참고. 후보 "
                + str(sorted(map(str, paths)))
            )

        sys.path.insert(0, str(next(iter(paths)).parent))

    # 다흥카메라 공식 Python SDK 불러오기
    import gxipy as gx

    # 카메라 장치 관리자 생성
    manager = gx.DeviceManager()

    # Windows PC에 연결된 카메라 검색
    _, found = manager.update_device_list()

    return gx, manager, found


# ==================================================
# 2. 공통 보조 함수
# ==================================================

def now():
    """현재 시간을 UTC 기준으로 반환한다."""

    return datetime.now(timezone.utc).isoformat(
        timespec="milliseconds"
    )


def choose(feature, value):
    """카메라 설정값을 변경하고 정상적으로 적용됐는지 확인한다."""

    if feature.get()[0] != value:
        feature.set(value)

    if feature.get()[0] != value:
        raise RuntimeError("카메라 설정을 다시 확인하세요")


# ==================================================
# 3. 카메라 센서 ROI 설정
# ==================================================

def set_camera_roi(cam, roi):
    """카메라 센서에서 실제 촬영할 영역을 설정한다."""

    x, y, w, h = roi

    # 전체 센서 해상도(5328 × 4608) 범위를 벗어나는지 확인
    if (
        min(x, y) < 0
        or min(w, h) <= 0
        or x + w > 5328
        or y + h > 4608
    ):
        raise ValueError("ROI가 전체 센서 범위를 벗어났습니다.")

    # 기존 위치에서 이미지 크기를 늘리면 센서 범위를
    # 벗어날 수 있으므로 시작점을 먼저 0으로 초기화한다.
    for name, value in (
        ("OffsetX", 0),
        ("OffsetY", 0),
        ("Width", w),
        ("Height", h),
        ("OffsetX", x),
        ("OffsetY", y)
    ):

        # 카메라의 해당 설정 항목 가져오기
        feature = getattr(cam, name)

        # 현재 설정값과 원하는 설정값이 다르면 변경
        if int(feature.get()) != value:

            try:
                feature.set(value)

            except Exception as exc:
                raise RuntimeError(
                    f"{name}={value} 설정 실패. "
                    f"허용 범위와 간격을 확인하세요. {exc}"
                ) from exc

    # 카메라에 실제 적용된 ROI 설정값 확인
    actual = tuple(
        int(f.get())
        for f in (
            cam.OffsetX,
            cam.OffsetY,
            cam.Width,
            cam.Height
        )
    )

    # 요청한 ROI와 실제 설정된 ROI가 동일한지 검증
    if actual != tuple(roi):
        raise RuntimeError(
            f"ROI 불일치. 요청 {roi}, 카메라 {actual}"
        )

    print(
        "카메라 ROI (X, Y, W, H)",
        actual,
        flush=True
    )

    return actual


# ==================================================
# 4. ROI가 적용된 사진 한 장 촬영
# ==================================================

def shoot(sn, roi):
    """다흥카메라에 ROI를 적용하고 사진 한 장을 촬영한다."""

    gx, manager, found = devices()

    # 지정된 카메라 모델과 일련번호(SN) 검색
    matches = [
        d["sn"]
        for d in found
        if d.get("sn")
        and sn in ("auto", d["sn"])
        and "ME2S-2440-16U3C" in d.get("model_name", "")
    ]

    if len(matches) != 1:
        raise RuntimeError(
            "카메라 모델과 일련번호를 확인하세요. "
            "여러 대라면 --usb 뒤에 SN을 입력하세요."
        )

    # 카메라 연결
    sn = matches[0]
    cam = manager.open_device_by_sn(sn)

    active = False

    try:

        off, on = gx.GxSwitchEntry.OFF, gx.GxSwitchEntry.ON

        # 카메라 촬영 모드 설정
        choose(
            cam.AcquisitionMode,
            gx.GxAcquisitionModeEntry.CONTINUOUS
        )

        sel = gx.GxTriggerSelectorEntry

        burst = getattr(sel, "FRAME_BURST_START", None)
        if burst is not None and burst in cam.TriggerSelector.get_range().values():
            choose(cam.TriggerSelector, burst)
            choose(cam.TriggerMode, off)

        # 촬영을 시작하기 전에 카메라 설정 변경
        choose(cam.TriggerSelector, sel.FRAME_START)
        choose(cam.TriggerMode, off)

        # 노출 방식 설정
        choose(
            cam.ExposureMode,
            gx.GxExposureModeEntry.TIMED
        )

        # 이미지 센서의 픽셀 형식 설정
        choose(
            cam.PixelFormat,
            gx.GxPixelFormatEntry.BAYER_RG8
        )

        # ★ 핵심: 실제 촬영 전에 카메라 센서 ROI 적용
        roi = set_camera_roi(cam, roi)

        # 현재 ROI 시작점, 노출, Gain 정보 기록
        offset = [
            int(cam.OffsetX.get()),
            int(cam.OffsetY.get())
        ]

        exposure = float(cam.ExposureTime.get())
        gain = float(cam.Gain.get())

        # 소프트웨어 명령으로 촬영하도록 설정
        choose(cam.TriggerMode, on)

        choose(
            cam.TriggerSource,
            gx.GxTriggerSourceEntry.SOFTWARE
        )

        # 카메라 이미지 수신 시작
        cam.stream_on()
        active = True

        stream = cam.data_stream[0]

        time.sleep(0.1)

        # 기존 프레임 제거
        stream.flush_queue()

        # 촬영 요청 시간 기록
        stamp = now()

        # ★ 실제 카메라 촬영 명령: 사진 한 장
        cam.TriggerSoftware.send_command()

        # 최대 5초 동안 촬영 이미지 수신 대기
        raw = stream.get_image(timeout=5000)

        if (
            raw is None
            or raw.get_status() != gx.GxFrameStatusList.SUCCESS
        ):
            raise RuntimeError("사진이 없거나 프레임이 불완전합니다")

        # 이미지 수신 시간 기록
        received = now()

        # 카메라 데이터를 RGB 이미지로 변환
        rgb = raw.convert("RGB")

        pixels = None if rgb is None else rgb.get_numpy_array()

        if pixels is None:
            raise RuntimeError("RGB 변환 실패")

        # 실제 촬영 이미지의 가로·세로 크기가
        # 설정한 ROI 크기와 일치하는지 확인
        if (pixels.shape[1], pixels.shape[0]) != roi[2:]:
            raise RuntimeError(
                f"수신 영상 크기가 ROI와 다릅니다. {pixels.shape}"
            )

        # 촬영한 이미지 및 촬영 관련 정보 반환
        return Image.fromarray(pixels.copy()), dict(
            source="usb",
            trigger_at=stamp,
            frame_at=received,
            frame_id=int(raw.get_frame_id()),
            sn=sn,
            sensor_roi=roi,
            offset=offset,
            exposure_us=exposure,
            gain_db=gain
        )

    finally:

        # 촬영 완료 또는 오류 발생 시 카메라 연결 종료
        try:
            if active:
                cam.stream_off()

        finally:
            cam.close_device()


# ==================================================
# 5. 촬영 이미지 저장 및 전송용 JPEG 생성
# ==================================================

def prepare(args, jid):
    """검사 ID별 폴더에 촬영 사진과 촬영 정보를 저장한다."""

    # 검사 ID를 폴더 이름으로 사용
    folder = HOME / "photos" / str(jid)

    folder.mkdir(parents=True, exist_ok=False)

    # 실제 USB 카메라를 사용하는 경우
    if args.usb:

        # 별도 ROI가 지정되면 해당 값 사용
        # 지정하지 않으면 DEFAULT_ROI 사용
        im, meta = shoot(
            args.usb,
            args.roi or DEFAULT_ROI
        )

        # ROI 적용 후, 크기 조정 전 사진 저장
        im.save(folder / "original.jpg", quality=96)

    # 기존 테스트 이미지를 사용하는 경우
    else:

        path = HOME / (args.sample + ".jpg")

        original = path.read_bytes()

        with Image.open(BytesIO(original)) as src:
            im = src.convert("RGB")

        (folder / "original.jpg").write_bytes(original)

        meta = dict(
            source="mock",
            sample=args.sample,
            read_at=now()
        )

    # 검사 ID 및 크기 조정 전 이미지 크기 기록
    meta.update(
        job_id=str(jid),
        original_size=im.size
    )

    # 이미지의 가로세로 비율을 유지하면서
    # 전송용 이미지 크기를 최대 1920 × 1920으로 조정
    im.thumbnail(
        (1920, 1920),
        Image.Resampling.LANCZOS
    )

    # 작은 테스트 이미지는 재압축하지 않고 사용
    if (
        not args.usb
        and tuple(meta["original_size"]) == im.size
        and len(original) <= 2_000_000
    ):

        photo = original

    else:

        # JPEG 품질을 조절하여 전송 이미지 용량을 2MB 이하로 제한
        for quality in (92, 85, 75):

            buf = BytesIO()

            im.save(buf, "JPEG", quality=quality)

            photo = buf.getvalue()

            if len(photo) <= 2_000_000:
                break

        else:
            raise RuntimeError("전송용 사진 크기 초과")

    # 전송 이미지 크기 및 용량 기록
    meta.update(
        sent_size=im.size,
        bytes=len(photo)
    )

    # 서버 전송용 사진 저장
    (folder / "sent.jpg").write_bytes(photo)

    # 검사 ID, 촬영 시간, ROI 등의 정보를 JSON 파일로 저장
    (folder / "meta.json").write_text(
        json.dumps(meta, indent=2),
        encoding="utf-8"
    )

    print(
        "사진 준비 완료",
        jid,
        meta["source"],
        im.size,
        len(photo),
        "bytes",
        folder,
        flush=True
    )

    return meta["source"], photo


# ==================================================
# 6. 프로그램 실행 및 Django 연동
# ==================================================

def main():
    """
    실행 명령어에 따라 프로그램의 동작을 결정한다.

    --list       : 카메라 목록 확인
    --usb --once : ROI 사진 한 장 촬영 및 저장
    --usb        : Django의 촬영 요청을 기다림
    --roi        : 촬영 영역 직접 지정
    --sample     : 기존 테스트 이미지 사용
    """

    # 터미널 실행 옵션 설정
    p = argparse.ArgumentParser()

    group = p.add_mutually_exclusive_group(required=True)

    group.add_argument(
        "--sample",
        choices=["rocket", "astronaut"]
    )

    group.add_argument(
        "--usb",
        nargs="?",
        const="auto",
        metavar="SERIAL_NUMBER"
    )

    group.add_argument(
        "--list",
        action="store_true"
    )

    # ROI 좌표 및 크기를 직접 입력할 수 있도록 설정
    p.add_argument(
        "--roi",
        type=int,
        nargs=4,
        metavar=("X", "Y", "W", "H"),
        help="카메라 센서 ROI. 전체 촬영은 0 0 5328 4608"
    )

    p.add_argument(
        "--once",
        action="store_true"
    )

    args = p.parse_args()

    # ROI 옵션은 실제 USB 카메라에서만 사용
    if args.roi and not args.usb:
        p.error("--roi는 --usb와 함께 사용하세요.")

    # ----------------------------------------------
    # 6-1. 연결된 카메라 목록 확인
    # ----------------------------------------------

    if args.list:

        gx, manager, found = devices()

        print(
            "Windows Python",
            sys.executable,
            "gxipy",
            gx.__file__
        )

        print("카메라 수", len(found))

        for d in found:
            print(
                d.get("model_name"),
                "SN",
                d.get("sn")
            )

        return

    # ----------------------------------------------
    # 6-2. 사진 한 장 촬영하고 저장
    # STEP 2에서 사용하는 기능
    # ----------------------------------------------

    if args.once:

        marker = HOME / "test-id.txt"

        marker.unlink(missing_ok=True)

        # 단독 촬영 시험용 검사 ID 생성
        jid = uuid4()

        # ROI 사진 촬영 및 저장
        prepare(args, jid)

        # 마지막 촬영 검사 ID 기록
        marker.write_text(
            str(jid),
            encoding="ascii"
        )

        return

    # ----------------------------------------------
    # 6-3. Django 연결 준비
    # 이후 전체 시스템 연동에서 사용하는 기능
    # ----------------------------------------------

    client = requests.Session()

    client.trust_env = False

    # Django 카메라 API 인증 키 가져오기
    key = (HOME / "camera.key").read_text(
        encoding="ascii"
    ).strip()

    if not key:
        raise SystemExit("camera.key 파일을 확인하세요")

    client.headers["X-Camera-Key"] = key

    print(
        "입력",
        args.usb or args.sample,
        "· Django 연결 확인 중",
        flush=True
    )

    ready = False

    # ----------------------------------------------
    # 6-4. Django 촬영 요청 반복 확인
    # ----------------------------------------------

    while True:

        try:

            # Django에 새로운 촬영 요청이 있는지 확인
            r = client.post(
                API + "claim/",
                timeout=4
            )

            r.raise_for_status()

            if not ready:

                print("연결 완료 · 검사 대기", flush=True)

                ready = True

            # HTTP 204: 아직 촬영 요청이 없음
            if r.status_code == 204:

                time.sleep(1)
                continue

            # Django에서 발급한 검사 ID 받기
            jid = UUID(r.json()["job_id"])

            # --------------------------------------
            # 6-5. 새로운 ROI 사진 촬영
            # --------------------------------------

            try:

                source, photo = prepare(args, jid)

            except Exception as exc:

                print(
                    "촬영 실패",
                    jid,
                    repr(exc),
                    flush=True
                )

                source, photo = "error", b""

            # --------------------------------------
            # 6-6. 촬영 사진과 검사 ID를 Django로 전송
            # --------------------------------------

            r = client.post(
                API + str(jid) + "/",
                data=photo,
                timeout=6,
                headers={
                    "X-Source": source,
                    "Content-Type": "image/jpeg"
                }
            )

            r.raise_for_status()

            print(
                "Django 접수 완료"
                if source != "error"
                else "Django에 촬영 실패 전달",
                jid,
                source,
                r.status_code,
                flush=True
            )

        # 통신 오류가 발생하면 잠시 대기한 후 연결 재확인
        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError
        ) as exc:

            ready = False

            print("통신 확인", exc, flush=True)

            time.sleep(3)


# ==================================================
# 7. 프로그램 시작
# ==================================================

if __name__ == "__main__":

    try:
        main()

    except KeyboardInterrupt:
        print("촬영 대기 종료")
