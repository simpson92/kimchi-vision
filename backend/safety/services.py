"""
[S4] 관절 프레임 받기 → 쓰러짐 판정 → 라인 정지
- 카메라마다 FallJudge 1개를 메모리에 둠 (runserver 1개라 충분, 서버가 여러 개가 되면 Redis 로 옮겨야 함)
- 정지는 트랜잭션 안에서 LineState 를 잠그고 바꿈 → 두 카메라가 동시에 쓰러짐을 보내도 기록은 1건
"""
import logging
import threading

from django.db import transaction
from django.utils import timezone

from inspections.models import Device
from .fall_rules import FallJudge
from .models import FallEvent, LineState

logger = logging.getLogger(__name__)

LINE_NAME = "line-1"

_judges = {}                   # 카메라 이름 → FallJudge
_judges_lock = threading.Lock()


def line_get():
    """라인 1개 (처음 부르면 RUNNING 으로 만들어 둠)"""
    line, _ = LineState.objects.get_or_create(name=LINE_NAME)
    return line


def pose_frame_handle(device_name, frame):
    """
    프레임 1장 처리 → {"score", "fall", "fall_event_id"}
    - 관절이 안 보이는 프레임은 score None (판정에서 빠짐)
    """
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
    logger.warning(
        "event=fall_detected fall_id=%s device=%s score=%.2f frame=%s",
        event.pk, device_name, result["score"], frame_no,
    )
    logger.warning("event=line_stopped line=%s fall_id=%s stop_ms=%s", LINE_NAME, event.pk, stop_ms)
    return event