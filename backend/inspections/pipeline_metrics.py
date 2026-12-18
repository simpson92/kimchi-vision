"""
[모니터링 P3] 파이프라인 상태 조회 · M03
GET /pipeline-metrics
- Prometheus 가 가져갈 때마다 그 순간의 값을 새로 조회 (Redis 큐 길이 · DB 상태별 작업 수)
- 로그인 없이 열림 : Prometheus 는 로그인을 못 함 (일반 Django 뷰라 DRF 기본 권한과 상관없음)
"""
import redis
from django.conf import settings
from django.db.models import Count
from django.http import HttpResponse
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Gauge, generate_latest

from .models import InspectionJob


def pipeline_metrics_view(request):
    registry = CollectorRegistry()   # 요청마다 새로 만듦 → 지난 값이 남지 않음

    queue_length = Gauge("kimchi_queue_length", "Redis celery 큐에서 기다리는 작업 수", registry=registry)
    queue_length.set(redis.Redis.from_url(settings.CELERY_BROKER_URL).llen("celery"))

    db_jobs = Gauge("kimchi_db_jobs", "DB 상태별 작업 수", ["status"], registry=registry)
    counts = dict(InspectionJob.objects.values_list("status").annotate(n=Count("pk")))
    for status in InspectionJob.Status.values:
        db_jobs.labels(status=status).set(counts.get(status, 0))

    return HttpResponse(generate_latest(registry), content_type=CONTENT_TYPE_LATEST)
