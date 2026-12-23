"""
[S4] 관절 프레임 받기 → 쓰러짐 판정 → 라인 정지
- 카메라마다 FallJudge 1개를 메모리에 둠 (gunicorn 프로세스 1개라 충분, 여러 개가 되면 Redis 로 옮겨야 함)
- 정지는 트랜잭션 안에서 LineState 를 잠그고 바꿈 → 두 카메라가 동시에 쓰러짐을 보내도 기록은 1건
"""
import logging
import threading

from django.db import transaction
from django.utils import timezone

from inspections.models import Device
from .alerts import alert_later
from .fall_rules import FallJudge
from .metrics import FALL_EVENTS, FALL_STOP, JOBS_REJECTED, LINE_DOWNTIME, POSE_FRAMES
from .models import FallEvent, LineState

logger = logging.getLogger(__name__)

LINE_NAME = "line-1"

_judges = {}                   # 카메라 이름 → FallJudge
_judges_lock = threading.Lock()


def line_get():
    """라인 1개 (처음 부르면 RUNNING 으로 만들어 둠)"""
    line, _ = LineState.objects.get_or_create(name=LINE_NAME)
    return line


def line_intake_blocked(user):
    """
    [S4] 검사 접수(I1) 앞에서 확인 → 라인이 정지면 True (접수 안 받음)
    - 쓰러짐 감지 후 관리자가 재가동하기 전까지 새 검사를 막음
    """
    line = line_get()
    if line.status != LineState.Status.STOPPED:
        return False
    JOBS_REJECTED.labels(reason="line_stopped").inc()
    logger.warning("event=intake_rejected line=%s reason=line_stopped user_id=%s", line.name, user.pk)
    return True


def pose_frame_handle(device_name, frame):
    """
    프레임 1장 처리 → {"score", "fall", "fall_event_id"}
    - 관절이 안 보이는 프레임은 score None (판정에서 빠짐)
    """
    POSE_FRAMES.labels(device=device_name).inc()
    with _judges_lock:
        judge = _judges.setdefault(device_name, FallJudge())
        result = judge.add(frame["t"], frame["person"], timezone.now())
        if result and result["fall"]:
            _judges.pop(device_name)      # 판정 끝 → 다음 프레임부터 새로 봄

    if not result:
        return {"score": None, "fall": False, "fall_event_id": None}
    if not result["fall"]:
        return {"score": round(result["score"], 3), "fall": False, "fall_event_id": None}

    event = line_stop(device_name, result, frame["i"])
    return {"score": round(result["score"], 3), "fall": True, "fall_event_id": event.pk if event else None}


@transaction.atomic
def line_stop(device_name, result, frame_no):
    """쓰러짐 확정 → 라인 STOPPED + FallEvent 1건 (이미 멈춰 있으면 None)"""
    device, _ = Device.objects.get_or_create(
        name=device_name,
        defaults={"device_type": Device.DeviceType.CAMERA},
    )
    line_get()
    line = LineState.objects.select_for_update().get(name=LINE_NAME)
    if line.status == LineState.Status.STOPPED:
        return None

    now = timezone.now()
    fallen_at = result["run_start_at"] or now
    line.status = LineState.Status.STOPPED
    line.stopped_at = now
    line.stop_reason = f"fall:{device_name}"
    line.save(update_fields=["status", "stopped_at", "stop_reason", "updated_at"])

    event = FallEvent.objects.create(
        line=line,
        device=device,
        score=round(result["score"], 3),
        frame_no=frame_no,
        fallen_at=fallen_at,
        stopped_at=now,
    )
    stop_ms = int((now - fallen_at).total_seconds() * 1000)
    FALL_EVENTS.labels(device=device_name).inc()
    FALL_STOP.observe(stop_ms / 1000)
    logger.warning(
        "event=fall_detected fall_id=%s device=%s score=%.2f frame=%s",
        event.pk, device_name, result["score"], frame_no,
    )
    logger.warning("event=line_stopped line=%s fall_id=%s stop_ms=%s", LINE_NAME, event.pk, stop_ms)
    message = (
        f"🚨 **작업자 쓰러짐 감지 → {LINE_NAME} 정지**\n"
        f"시각 {timezone.localtime(fallen_at):%H:%M:%S} · 카메라 {device_name} · 점수 {result['score']:.2f} · 기록 #{event.pk}\n"
        f"정지까지 {stop_ms / 1000:.1f}초 · 현장 확인 후 관리자가 재가동하세요."
    )
    transaction.on_commit(lambda: alert_later("fall", message))   # DB 저장이 확정된 뒤에만 보냄
    return event


@transaction.atomic
def line_resume(user):
    """
    [S4] 관리자 재가동 → 라인 RUNNING + 아직 안 끝난 쓰러짐 기록에 재가동 시각 · 관리자
    - 이미 가동 중이면 None, 아니면 멈춰 있던 시간(ms)
    """
    line_get()
    line = LineState.objects.select_for_update().get(name=LINE_NAME)
    if line.status == LineState.Status.RUNNING:
        return None

    now = timezone.now()
    downtime_ms = int((now - line.stopped_at).total_seconds() * 1000) if line.stopped_at else 0
    line.status = LineState.Status.RUNNING
    line.stopped_at = None
    line.stop_reason = ""
    line.save(update_fields=["status", "stopped_at", "stop_reason", "updated_at"])

    event = line.fall_events.filter(resumed_at__isnull=True).order_by("-fallen_at").first()
    if event:
        event.resumed_at = now
        event.resumed_by = user
        event.save(update_fields=["resumed_at", "resumed_by"])

    LINE_DOWNTIME.observe(downtime_ms / 1000)
    with _judges_lock:
        _judges.clear()               # 멈춰 있던 동안의 프레임은 버리고 새로 봄

    logger.info(
        "event=line_resumed line=%s fall_id=%s downtime_ms=%s user_id=%s",
        LINE_NAME, event.pk if event else None, downtime_ms, user.pk,
    )
    minutes, seconds = divmod(downtime_ms // 1000, 60)
    message = f"✅ **{LINE_NAME} 재가동** · 멈춰 있던 시간 {minutes}분 {seconds}초 · 관리자 {user.get_username()}"
    transaction.on_commit(lambda: alert_later("resume", message))
    return downtime_ms
