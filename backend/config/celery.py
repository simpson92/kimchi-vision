import os

from celery import Celery
from celery.signals import worker_init

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("config")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


@worker_init.connect
def metrics_server_start(**kwargs):
    """
    [모니터링 P4] Worker 지표를 :9101/metrics 로 공개 (Prometheus 가 5초마다 가져감)
    - Worker 는 자식 프로세스(--concurrency 개)에서 작업을 실행해서 숫자가 프로세스마다 따로 생김
      → PROMETHEUS_MULTIPROC_DIR 폴더에 각자 파일로 남기고, 여기(부모)서 모두 합쳐 보여 줌
    - 그 폴더가 설정된 경우(Docker)에만 켬. PC 에서 직접 실행할 때는 아무것도 안 함
    """
    if not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        return

    from prometheus_client import CollectorRegistry, multiprocess, start_http_server

    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)
    start_http_server(9101, registry=registry)
