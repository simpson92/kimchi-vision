# DRF/kimchi/models.py : 검사 1건(업로드 사진 + 추론 결과)을 저장하는 모델
from django.db import models
from django.conf import settings


class Inspection(models.Model):
    # 검사 진행 상태 선택지
    STATUS_CHOICES = [
        ("pending", "대기"),
        ("done", "완료"),
        ("failed", "실패"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="inspections",
        null=True,
        blank=True,
    )

    # 업로드한 사진 (media/inspections/ 폴더에 저장됨)
    image = models.ImageField(upload_to="inspections/")

    # 현재 검사 상태 (처음엔 대기)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")

    # 이물질 검출 여부 (추론 전에는 값이 없으니 null 허용)
    has_foreign_object = models.BooleanField(null=True, blank=True)

    # 탐지 상세 결과 (이물질 종류, 박스 좌표, 신뢰도 목록)
    detections = models.JSONField(default=list, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)


    def __str__(self):
        return f"Inspection {self.id} ({self.status})"