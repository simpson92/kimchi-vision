"""
FastAPI 혼자 켠 상태에서 상태 확인 · 추론이 되는지 자동으로 검사한다.

실행 : python3 ci/probe.py 28001      (로컬 · CI)
       python3 probe.py 8001          (EC2)

검사 순서
  1. GET /health  : 서버가 켜질 때까지 최대 180초 기다린 뒤 status = ok 인지
  2. POST /predict : 작은 회색 PNG 를 image 필드로 보내고 HTTP 200 · detections 목록 · inference_ms 숫자인지
성공하면 종료 코드 0, 하나라도 실패하면 1 (GitHub Actions 는 1 을 받으면 CI 실패로 처리)

김치 사진은 NDA 라 쓰지 않고, 테스트 이미지는 이 파일 안에서 직접 만든다.
검출이 0개여도 응답 모양만 맞으면 통과 (이 검사는 "고장 나지 않았는지" 를 본다).
표준 라이브러리만 써서 추가 설치가 필요 없다.
"""
import json
import struct
import sys
import time
import urllib.error
import urllib.request
import uuid
import zlib

WAIT_SECONDS = 180      # 모델을 불러오는 동안 기다릴 최대 시간
PREDICT_TIMEOUT = 120   # 추론 한 번을 기다릴 최대 시간


def png_make(width=640, height=480, rgb=(128, 128, 128)):
    """한 가지 색으로 채운 PNG 파일 내용을 만든다 (Pillow 없이)."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    row = b"\x00" + bytes(rgb) * width                  # 줄마다 맨 앞 0 = 필터 없음
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)   # 8비트 RGB
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


def multipart_make(field, filename, data, content_type):
    """파일 하나를 multipart/form-data 본문으로 감싼다 (브라우저의 파일 업로드와 같은 모양)."""
    boundary = uuid.uuid4().hex
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def health_check(base):
    """서버가 준비될 때까지 /health 를 반복해서 부른다."""
    print(f"[1/2] GET /health 준비 대기 (최대 {WAIT_SECONDS}초)")
    deadline = time.time() + WAIT_SECONDS
    last_error = ""
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base}/health", timeout=5) as res:
                body = json.loads(res.read())
            if res.status == 200 and body.get("status") == "ok":
                print(f"[통과] /health HTTP 200, model={body.get('model_name')}")
                return True
            last_error = f"응답이 이상함: {body}"
        except (urllib.error.URLError, ConnectionError, TimeoutError, ValueError) as e:
            last_error = str(e)                  # 아직 켜지는 중이면 연결 거부가 나옴
        time.sleep(2)
    print(f"[실패] /health 응답 없음 : {last_error}")
    return False


def predict_check(base):
    """테스트 이미지를 보내 추론 응답 모양을 확인한다."""
    print("[2/2] POST /predict (640x480 회색 PNG)")
    body, content_type = multipart_make("image", "probe.png", png_make(), "image/png")
    req = urllib.request.Request(f"{base}/predict", data=body,
                                 headers={"Content-Type": content_type}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=PREDICT_TIMEOUT) as res:
            status, result = res.status, json.loads(res.read())
    except urllib.error.HTTPError as e:
        print(f"[실패] /predict HTTP {e.code} : {e.read()[:300]!r}")
        return False
    except (urllib.error.URLError, ConnectionError, TimeoutError, ValueError) as e:
        print(f"[실패] /predict 요청 오류 : {e}")
        return False

    # 필수 응답 항목 : Django(ai_gateway) 가 쓰는 값들
    problems = []
    if status != 200:
        problems.append(f"HTTP {status}")
    if not isinstance(result.get("detections"), list):
        problems.append("detections 가 목록이 아님")
    if not isinstance(result.get("inference_ms"), (int, float)):
        problems.append("inference_ms 가 숫자가 아님")
    if not result.get("model_name"):
        problems.append("model_name 없음")
    if problems:
        print(f"[실패] /predict 응답 : {', '.join(problems)}")
        return False

    print(f"[통과] /predict HTTP 200, detections={len(result['detections'])}개, "
          f"inference_ms={result['inference_ms']}, model={result['model_name']}")
    return True


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        print("사용법 : python3 ci/probe.py <포트>   예) python3 ci/probe.py 28001")
        return 1
    base = f"http://127.0.0.1:{sys.argv[1]}"
    ok = health_check(base) and predict_check(base)
    print("결과 : 성공" if ok else "결과 : 실패")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
