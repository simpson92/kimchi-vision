"""
[모니터링 P6] FastAPI 추론 (12-4 기획서 v3 · 05 측정 위치 P6 · M05)
- "줄이 Redis 에서 FastAPI 안(predict_lock 앞)으로 옮겨 갔다"를 보여 주는 숫자
- CPU · 메모리 기본 지표는 prometheus-client 가 알아서 내보냄 (GET /metrics)
"""
from prometheus_client import Gauge, Histogram

# 시간 구간 (초) : 추론은 약 2초, lock 대기는 Worker 수만큼 늘어남 (Worker 8개면 14초 넘게)
SECONDS_BUCKETS = (0.5, 1, 2, 3, 5, 10, 15, 20, 30)

AI_INFERENCE = Histogram(
    "kimchi_ai_inference_seconds", "실제 추론 시간 (lock 을 얻은 뒤부터)", buckets=SECONDS_BUCKETS,
)
AI_LOCK_WAIT = Histogram(
    "kimchi_ai_lock_wait_seconds", "predict_lock 앞에서 기다린 시간", buckets=SECONDS_BUCKETS,
)
AI_INFLIGHT = Gauge("kimchi_ai_inflight", "predict_lock 앞에 줄 서 있는 요청 수 (추론 중인 1건은 빼고)")
