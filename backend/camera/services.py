"""
[카메라 촬영] 요청 만들기 → 촬영 프로그램이 가져가기 → 사진 받기
- 사진을 받은 뒤는 웹 업로드와 같은 접수 함수(inspection_queue)를 그대로 씀
"""
import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from inspections.services import inspection_queue

from .models import CameraShot

logger = logging.getLogger(__name__)

WAIT_LIMIT = timedelta(seconds=15)    # 촬영 프로그램이 이 안에 안 가져가면 꺼진 것으로 봄
SHOOT_LIMIT = timedelta(seconds=40)   # 가져간 뒤 사진이 이 안에 안 오면 실패

MSG_AGENT_OFF = "촬영 프로그램이 응답하지 않습니다. PC에서 촬영 프로그램이 켜져 있는지 확인하세요."
MSG_NO_PHOTO = "촬영한 사진이 도착하지 않았습니다. 다시 시도하세요."
MSG_SHOOT_FAILED = "카메라로 사진을 찍지 못했습니다. PC의 촬영 프로그램 화면을 확인하세요."
MSG_QUEUE_FAILED = "사진은 도착했지만 검사를 접수하지 못했습니다."


def shot_expire():
    """오래된 요청을 실패로 → 촬영 프로그램을 나중에 켰을 때 지난 요청을 찍지 않게"""
    now = timezone.now()
    CameraShot.objects.filter(
        status=CameraShot.Status.WAITING, requested_at__lt=now - WAIT_LIMIT,
    ).update(status=CameraShot.Status.FAILED, error_msg=MSG_AGENT_OFF, finished_at=now)
    CameraShot.objects.filter(
        status=CameraShot.Status.CLAIMED, claimed_at__lt=now - SHOOT_LIMIT,
    ).update(status=CameraShot.Status.FAILED, error_msg=MSG_NO_PHOTO, finished_at=now)


def shot_filter_visible(user):
    """본인 요청만, 관리자(is_staff)는 모두"""
    if user.is_staff:
        return CameraShot.objects.all()
    return CameraShot.objects.filter(user=user)


def shot_create(user):
    shot = CameraShot.objects.create(user=user)
    logger.info("event=shot_requested shot_id=%s user_id=%s", shot.pk, user.pk)
    return shot


@transaction.atomic
def shot_claim(user):
    """가장 오래된 요청 1개를 촬영 중으로 바꿔서 돌려줌 (없으면 None)"""
    shot_expire()
    shot = (
        shot_filter_visible(user)
        .select_for_update(skip_locked=True)   # 촬영 프로그램이 두 개 켜져도 같은 요청을 두 번 찍지 않음
        .filter(status=CameraShot.Status.WAITING)
        .order_by("id")
        .first()
    )
    if shot is None:
        return None
    shot.status = CameraShot.Status.CLAIMED
    shot.claimed_at = timezone.now()
    shot.save(update_fields=["status", "claimed_at"])
    logger.info("event=shot_claimed shot_id=%s", shot.pk)
    return shot


def shot_finish(shot, status, error_msg=""):
    """
    촬영 중인 요청만 끝냄 → 바꿨으면 True
    - 조건부 UPDATE 1번이라 같은 사진이 두 번 와도 검사는 1번만 접수됨
    """
    updated = CameraShot.objects.filter(
        pk=shot.pk, status=CameraShot.Status.CLAIMED,
    ).update(status=status, error_msg=error_msg, finished_at=timezone.now())
    return updated == 1


def shot_queue_job(shot, image_file):
    """사진 → 검사 접수 (요청한 사람의 검사로 남음). 접수에 실패하면 요청도 실패로 바꾸고 예외는 그대로 올림"""
    try:
        job = inspection_queue(shot.user, image_file)
    except Exception:
        CameraShot.objects.filter(pk=shot.pk).update(
            status=CameraShot.Status.FAILED, error_msg=MSG_QUEUE_FAILED,
        )
        raise
    CameraShot.objects.filter(pk=shot.pk).update(job=job)
    logger.info("event=shot_done shot_id=%s job_id=%s", shot.pk, job.pk)
    return job
