"""
[카메라 촬영] 웹 버튼 → PC 촬영 프로그램에 보내는 촬영 요청
- 카메라는 Windows PC 에 꽂혀 있어서 Django 가 직접 찍지 못함
  → 요청을 DB 에 적어 두면 촬영 프로그램이 1초마다 물어보고 가져감
- 사진 원본은 PC 에만 보관, 여기에는 요청 상태만 남김
"""
from django.conf import settings
from django.db import models
from django.db.models import Q


class CameraShot(models.Model):
    """
    [촬영 요청] 버튼 1번당 1줄
    - WAITING → CLAIMED → DONE (사진 도착 → 검사 접수) / FAILED
    """

    class Status(models.TextChoices):
        WAITING = "WAITING", "촬영 대기"
        CLAIMED = "CLAIMED", "촬영 중"
        DONE = "DONE", "사진 도착"
        FAILED = "FAILED", "실패"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="camera_shots",   # user.camera_shots.all()
        verbose_name="요청한 사용자",
    )
    job = models.OneToOneField(
        "inspections.InspectionJob",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="camera_shot",   # job.camera_shot
        verbose_name="검사 요청",
    )
    status = models.CharField("상태", max_length=10, choices=Status.choices, default=Status.WAITING, db_index=True)
    error_msg = models.CharField("실패 이유", max_length=200, blank=True, default="")
    requested_at = models.DateTimeField("요청 시각", auto_now_add=True)
    claimed_at = models.DateTimeField("촬영 시작 시각", null=True, blank=True)
    finished_at = models.DateTimeField("끝난 시각", null=True, blank=True)

    class Meta:
        verbose_name = "촬영 요청"
        verbose_name_plural = "촬영 요청"
        ordering = ["-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["WAITING", "CLAIMED", "DONE", "FAILED"]),
                name="camera_shot_status_valid",
            ),
        ]

    def __str__(self):
        return f"Shot #{self.pk} ({self.status})"
