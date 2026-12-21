"""
[모니터링] 서비스 안에서만 알 수 있는 숫자 (12-4 기획서 v3 · 05 측정 위치 P2 · P4)
- HTTP 요청 수 · 응답시간 · CPU · 메모리는 django-prometheus 기본 지표를 그대로 씀 (여기서 다시 안 셈)
- Django(접수) 와 Worker(실행) 가 같이 import 합니다.
  Worker 는 자식 프로세스마다 숫자가 따로라서, PROMETHEUS_MULTIPROC_DIR 폴더에 모아 :9101 에서 합쳐 보여 줌 (config/celery.py)
"""
from prometheus_client import Counter, Histogram

# 대기 · 전체 시간 구간 (초) : 라인 속도 실험(S1)에서는 수십 초까지 밀림
SECONDS_BUCKETS = (0.5, 1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 90, 120)

# P2 접수 (Django) · M01
JOBS_CREATED = Counter("kimchi_jobs_created_total", "검사 작업 접수 건수", ["device"])

# P4 Worker 실행 · M02 M04 M06
JOB_QUEUE_WAIT = Histogram(
    "kimchi_job_queue_wait_seconds", "작업 대기시간 (started_at - requested_at)", buckets=SECONDS_BUCKETS,
)
JOB_TOTAL = Histogram(
    "kimchi_job_total_seconds", "접수부터 끝날 때까지 전체 시간", buckets=SECONDS_BUCKETS,
)
JOBS_FINISHED = Counter("kimchi_jobs_finished_total", "Worker 가 끝낸 작업 수", ["outcome"])

# 처음부터 0 으로 만들어 둠 → 실패가 한 번도 없어도 실패율이 No data 가 아니라 0% 로 보임
for outcome in ("success", "failed"):
    JOBS_FINISHED.labels(outcome=outcome)
