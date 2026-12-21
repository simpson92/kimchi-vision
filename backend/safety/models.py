"""
[S4 작업자 쓰러짐 감지] 라인 상태 · 쓰러짐 기록
- 관절 좌표(프레임)는 저장하지 않음 → 판정 결과(쓰러짐 1건)만 FallEvent 로 남김
- 라인은 지금 1개(line-1) → 나중에 라인이 늘면 줄만 추가
"""
from django.conf import settings
from django.db import models
from django.db.models import Q


class LineState(models.Model):
    """
    [라인 상태] 컨베이어 라인 1개당 1줄
    - STOPPED 이면 검사 접수(I1)를 409 로 막음
    - 나중에 젯슨 · 라즈베리파이가 이 값을 보고 카메라 · 컨베이어를 멈춤
    """

    class Status(models.TextChoices):
        RUNNING = "RUNNING", "가동"
        STOPPED = "STOPPED", "정지"

    name = models.CharField("라인 이름", max_length=50, unique=True)
    status = models.CharField("상태", max_length=10, choices=Status.choices, default=Status.RUNNING)
    stopped_at = models.DateTimeField("정지 시각", null=True, blank=True)
    stop_reason = models.CharField("정지 이유", max_length=100, blank=True, default="")
    updated_at = models.DateTimeField("마지막 변경 시각", auto_now=True)

    class Meta:
        verbose_name = "라인 상태"
        verbose_name_plural = "라인 상태"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["RUNNING", "STOPPED"]),
                name="line_status_valid",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.status})"


class FallEvent(models.Model):
    """
    [쓰러짐 기록] 쓰러짐 판정 1회당 1줄
    - fallen_at(쓰러진 프레임) → stopped_at(정지 반영) = 정지까지 걸린 시간
    - stopped_at → resumed_at(관리자 재가동) = 라인이 멈춰 있던 시간
    """

    line = models.ForeignKey(
        LineState,
        on_delete=models.PROTECT,
        related_name="fall_events",   # line.fall_events.all()
        verbose_name="라인",
    )
    device = models.ForeignKey(
        "inspections.Device",
        on_delete=models.PROTECT,
        related_name="fall_events",   # device.fall_events.all()
        verbose_name="카메라",
    )
    score = models.FloatField("판정 점수 (0~1)")
    frame_no = models.IntegerField("쓰러짐 판정 프레임 번호")
    fallen_at = models.DateTimeField("쓰러진 시각 (프레임 도착)", db_index=True)
    stopped_at = models.DateTimeField("정지 반영 시각")
    resumed_at = models.DateTimeField("재가동 시각", null=True, blank=True)
    resumed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resumed_falls",
        verbose_name="재가동한 관리자",
    )

    class Meta:
        verbose_name = "쓰러짐 기록"
        verbose_name_plural = "쓰러짐 기록"
        ordering = ["-fallen_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(score__gte=0) & Q(score__lte=1),
                name="fall_score_range",
            ),
        ]

    def __str__(self):
        return f"Fall #{self.pk} {self.device} ({self.score:.2f})"
