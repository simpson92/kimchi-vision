"""
[모니터링 S4] 쓰러짐 감지 · 라인 정지 지표 (Django /metrics 에 같이 나옴 → prometheus.yml 수정 없음)
- 이름은 규약 14장 kimchi_ 접두사
- 라인 가동 여부는 숫자를 들고 있지 않고 Prometheus 가 가져갈 때마다 DB 에서 읽음
  → Django 를 다시 켜도 "정지"가 0 으로 초기화되지 않음 (apps.py 에서 등록)
"""
from prometheus_client import Counter, Histogram
from prometheus_client.core import GaugeMetricFamily

POSE_FRAMES = Counter("kimchi_pose_frames_total", "받은 관절 프레임 수 (카메라가 살아 있는지)", ["device"])
FALL_EVENTS = Counter("kimchi_fall_events_total", "쓰러짐 판정 횟수", ["device"])
FALL_STOP = Histogram(
    "kimchi_fall_stop_seconds", "쓰러지기 시작한 프레임 도착 → 라인 정지 반영까지 (목표 1초)",
    buckets=(0.25, 0.5, 0.75, 1, 1.5, 2, 3, 5),
)
LINE_DOWNTIME = Histogram(
    "kimchi_line_downtime_seconds", "라인 정지 → 관리자 재가동까지",
    buckets=(10, 30, 60, 120, 300, 600, 1800, 3600),
)
JOBS_REJECTED = Counter("kimchi_jobs_rejected_total", "접수를 막은 검사 수", ["reason"])
JOBS_REJECTED.labels(reason="line_stopped")   # 한 번도 안 막혔어도 0 으로 보이게


class LineRunningCollector:
    """kimchi_line_running{line} : 1 = 가동 · 0 = 정지 (가져갈 때마다 DB 조회)"""

    def describe(self):
        return [GaugeMetricFamily("kimchi_line_running", "라인 가동 여부 (1 가동 · 0 정지)", labels=["line"])]

    def collect(self):
        from .models import LineState

        gauge = GaugeMetricFamily("kimchi_line_running", "라인 가동 여부 (1 가동 · 0 정지)", labels=["line"])
        try:
            rows = list(LineState.objects.values_list("name", "status"))
        except Exception:   # DB 를 못 쓸 때(DB 장애 · DB 를 막은 테스트)도 /metrics 전체가 깨지지 않게 → 이 지표만 비움
            rows = []
        for name, status in rows:
            gauge.add_metric([name], 1 if status == LineState.Status.RUNNING else 0)
        yield gauge
