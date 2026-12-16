from celery import shared_task

from .services import inspection_run_queued


@shared_task
def inspection_run_task(job_id, file_name):
    """
    [검사 작업] Worker 가 실행하는 실제 검사
    - Redis 에는 job_id · 원래 파일명만 (이미지 자체는 안 보냄, 파일은 media 에 이미 저장됨)
    - 실제 흐름은 services.inspection_run_queued (tasks.py 는 호출만)
    """
    inspection_run_queued(job_id, file_name)