from celery import shared_task

from .services import lakehouse_run


@shared_task
def lakehouse_run_task():
    """
    [레이크하우스 집계 작업] Worker 가 실행 (Beat 가 정해진 시간마다 부름)
    - 실제 흐름은 services.lakehouse_run (tasks.py 는 호출만)
    """
    lakehouse_run()
