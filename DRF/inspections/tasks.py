import logging
import time

from celery import shared_task

from .models import InspectionJob
from .services import inspection_run_queued, to_elapsed_ms

logger = logging.getLogger(__name__)


@shared_task
def job_check_task(job_id):
    """
    [STEP 4 테스트용 작업] Worker 가 Redis 에서 작업을 꺼내 DB 를 읽을 수 있는지만 확인
    - 아무것도 바꾸지 않음 (읽기만)
    - Redis 에는 job_id(숫자)만 보냄 → 나머지는 Worker 가 DB 에서 직접 조회
    """
    start = time.perf_counter()
    logger.info("event=task_started task=job_check_task job_id=%s", job_id)

    job = InspectionJob.objects.filter(pk=job_id).first()
    if job is None:
        logger.warning("event=task_done task=job_check_task job_id=%s found=False", job_id)
        return

    logger.info(
        "event=task_done task=job_check_task job_id=%s status=%s duration_ms=%s",
        job.pk, job.status, to_elapsed_ms(start),
    )


@shared_task
def inspection_run_task(job_id, file_name):
    """
    [검사 작업] Worker 가 실행하는 실제 검사
    - Redis 에는 job_id · 원래 파일명만 (이미지 자체는 안 보냄, 파일은 media 에 이미 저장됨)
    - 실제 흐름은 services.inspection_run_queued (tasks.py 는 호출만)
    """
    inspection_run_queued(job_id, file_name)