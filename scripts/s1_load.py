"""
[S1 실험] Worker 를 늘리면 빨라질까 (12-4 모니터링 시나리오 기획서 v3)
- 김치 사진 30장을 1초에 1장씩 검사 접수 (라인 속도 재현) → 모두 끝날 때까지 기다린 뒤 요약 출력
- Worker 수는 스크립트가 아니라 .env 의 WORKER_CONCURRENCY 로 바꿈 (2 → 8)
- 사진은 NDA → 레포 밖 폴더만 받음
- 표준 라이브러리만 사용 → pip 설치 없이 python3 로 실행
- s2_ai_stop · s3_camera_burst · s4_fall_replay 도 이 파일의 함수를 그대로 씀

실행 (레포 루트에서) :
  python3 scripts/s1_load.py --images ~/kimchi_photos
"""
import argparse
import getpass
import json
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

BASE_URL = "http://127.0.0.1:8000"
REPO_ROOT = Path(__file__).resolve().parent.parent


def images_load(folder, count):
    """레포 밖 폴더에서 사진을 이름순으로 count 장 (모자라면 처음부터 다시 씀)"""
    folder = Path(folder).expanduser().resolve()
    if not folder.is_dir():
        raise SystemExit(f"사진 폴더가 없습니다: {folder}\n(WSL 에서는 C:\\Users\\... 대신 /mnt/c/Users/... 처럼 적고, 파일이 아니라 폴더를 줍니다)")
    if folder.is_relative_to(REPO_ROOT):
        raise SystemExit("김치 사진은 NDA 라 레포 밖 폴더만 씁니다.")
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    if not files:
        raise SystemExit(f"사진이 없습니다: {folder}")
    return [files[i % len(files)] for i in range(count)]


def api_request(path, token=None, body=None, content_type="application/json"):
    """API 1번 호출 → JSON 응답 (4xx · 5xx 는 HTTPError 로 올라감)"""
    headers = {"Content-Type": content_type} if body else {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE_URL + path, data=body, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read())


def kimchi_login():
    """JWT 토큰 발급 (비밀번호는 화면 · 셸 기록에 안 남게 getpass 로 받음)"""
    username = input("아이디: ")
    password = getpass.getpass("비밀번호: ")
    body = json.dumps({"username": username, "password": password}).encode()
    try:
        return api_request("/accounts/api/token/", body=body)["access"]
    except urllib.error.HTTPError as error:
        if error.code == 401:
            raise SystemExit("아이디 또는 비밀번호가 맞지 않습니다. (웹 로그인에 쓰는 계정)") from None
        raise


def kimchi_send(token, image):
    """사진 1장 검사 접수 (multipart) → job_id"""
    boundary = uuid.uuid4().hex
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{image.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + image.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    return api_request("/inspections/api/jobs/", token, body, f"multipart/form-data; boundary={boundary}")["job_id"]


def send_one(token, image, job_ids):
    try:
        job_ids.append(kimchi_send(token, image))
    except Exception as error:
        print(f"  접수 실패 : {image.name} ({error})")


def send_at(token, schedule, job_ids):
    """
    schedule : [(보낼 시각(초), 사진)]
    - 시각에 맞춰 1장씩 따로(스레드) 보냄 → 접수 응답을 기다리느라 다음 사진이 밀리지 않음
    """
    start = time.monotonic()
    threads = []
    for at, image in schedule:
        time.sleep(max(0, start + at - time.monotonic()))
        thread = threading.Thread(target=send_one, args=(token, image, job_ids))
        thread.start()
        threads.append(thread)
    for thread in threads:
        thread.join()


def jobs_wait(token, job_ids, timeout=300):
    """모든 작업이 SUCCESS · FAILED 가 될 때까지 5초마다 확인 → (끝난 것 {job_id: 상태}, 안 끝난 job_id 들)"""
    pending, done = set(job_ids), {}
    deadline = time.monotonic() + timeout
    while pending and time.monotonic() < deadline:
        time.sleep(5)
        for job_id in list(pending):
            status = api_request(f"/inspections/api/jobs/{job_id}/", token)["status"]
            if status in ("SUCCESS", "FAILED"):
                done[job_id] = status
                pending.discard(job_id)
    return done, pending


def run(name, token, schedule):
    """보내기 → 기다리기 → 요약 (Grafana 에서 볼 시간대도 같이 출력)"""
    print(f"[{name}] 시작 {time.strftime('%H:%M:%S')} · {len(schedule)}장")
    started = time.monotonic()
    job_ids = []
    send_at(token, schedule, job_ids)
    done, pending = jobs_wait(token, job_ids)

    success = sum(status == "SUCCESS" for status in done.values())
    print(
        f"[{name}] 끝 {time.strftime('%H:%M:%S')} · 걸린 시간 {time.monotonic() - started:.0f}초\n"
        f"  보냄 {len(schedule)} · 접수 {len(job_ids)} · 성공 {success} · 실패 {len(done) - success} · 미완료 {len(pending)}\n"
        "  대기 p95 · 큐 길이 · lock 대기는 Grafana 에서 위 시간대를 보세요."
    )


def main():
    parser = argparse.ArgumentParser(description="S1 : 사진을 1초에 1장씩 검사 접수")
    parser.add_argument("--images", required=True, help="레포 밖 김치 사진 폴더")
    parser.add_argument("--count", type=int, default=30, help="보낼 장수 (기본 30)")
    args = parser.parse_args()

    images = images_load(args.images, args.count)
    token = kimchi_login()
    run("S1", token, [(i, image) for i, image in enumerate(images)])


if __name__ == "__main__":
    main()
