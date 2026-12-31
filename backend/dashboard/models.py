from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from inspections.models import Device, InferenceEvent


# ─────────────────────────────────────────────
# 데이터 레이어 (원본 · 마트)
# ─────────────────────────────────────────────

class LakehouseRaw(models.Model):
    """
    [레이크하우스 원본] 추론 결과 1건당 원본 1줄
    - 이미지 자체는 파일로 두고, DB 에는 위치(object_uri)와 해시만 저장합니다.
    - raw_payload : AI 서버가 돌려준 응답 JSON 그대로 (나중에 재처리 · 재학습용)
    """

    # ERD: inference_id BIGINT FK,UK → OneToOneField
    inference = models.OneToOneField(
        InferenceEvent,
        on_delete=models.CASCADE,
        related_name="raw",           # event.raw
        verbose_name="추론 결과",
    )
    # ERD: device_id BIGINT FK (NOT NULL)
    device = models.ForeignKey(
        Device,
        on_delete=models.PROTECT,
        related_name="raws",          # device.raws.all()
        verbose_name="디바이스",
    )
    # ERD: object_uri VARCHAR(500)
    object_uri = models.CharField("원본 저장 위치", max_length=500)
    # ERD: file_sha256 CHAR(64) → 같은 사진을 다시 올리면 새 검사라서 UK 는 걸지 않음
    file_sha256 = models.CharField("원본 해시 (SHA-256)", max_length=64, db_index=True)
    # ERD: raw_payload JSONB
    raw_payload = models.JSONField("원본 응답 JSON")
    # ERD: ingested_at TIMESTAMPTZ
    ingested_at = models.DateTimeField("적재 시각", default=timezone.now)

    class Meta:
        verbose_name = "레이크하우스 원본"
        verbose_name_plural = "레이크하우스 원본"

    def __str__(self):
        return f"원본 #{self.pk} ({self.object_uri})"


class InspectionMart(models.Model):
    """
    [검사 마트] 날짜 1일당 1줄 (추론 결과를 날짜별로 집계)
    - 원본: InferenceEvent (recorded_at 을 한국 시간 날짜로 바꿔서 묶음)
    - 검사 종류가 김치 이물 검사 하나뿐이라 ERD 의 task 컬럼은 두지 않습니다.
    - 만드는 방법: dashboard/services.py 의 mart_build_daily(날짜)
    """

    # ERD: date DATE UK
    date = models.DateField("날짜", unique=True)
    # ERD: ok_count / ng_count / unknown_count / total_count INTEGER
    ok_count = models.PositiveIntegerField("정상 수", default=0)
    ng_count = models.PositiveIntegerField("불량 수", default=0)
    unknown_count = models.PositiveIntegerField("판정불가 수", default=0)
    total_count = models.PositiveIntegerField("전체 수", default=0)
    # Gold 를 옮겨 담은 시각 (대시보드의 "마지막 집계 시각"). 아직 한 번도 안 옮겼으면 NULL
    updated_at = models.DateTimeField("집계 시각", null=True, blank=True)

    class Meta:
        verbose_name = "검사 마트"
        verbose_name_plural = "검사 마트"
        ordering = ["-date"]
        constraints = [
            # 합계가 안 맞는 줄은 저장 자체가 안 되게 막음 (집계 버그를 바로 발견)
            models.CheckConstraint(
                condition=Q(total_count=F("ok_count") + F("ng_count") + F("unknown_count")),
                name="mart_total_equals_sum",
            ),
        ]

    def __str__(self):
        return f"{self.date} (전체 {self.total_count})"


class InspectionDefectMart(models.Model):
    """
    [이물 유형 마트] 날짜 + 이물 클래스 1개당 1줄
    - 원본: Gold 파일 mart_defect.parquet
    - 만드는 방법: dashboard/services.py 의 mart_build_from_gold()
    """

    date = models.DateField("날짜")
    class_id = models.PositiveSmallIntegerField("클래스 번호")
    class_name = models.CharField("클래스 이름", max_length=50)
    detection_count = models.PositiveIntegerField("검출 수")                 # 이물 개수
    inspection_count = models.PositiveIntegerField("검사 수")                # 그 이물이 1개 이상 나온 검사 수

    class Meta:
        verbose_name = "이물 유형 마트"
        verbose_name_plural = "이물 유형 마트"
        ordering = ["-date", "class_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["date", "class_id", "class_name"],
                name="defect_mart_date_class_unique",
            ),
        ]

    def __str__(self):
        return f"{self.date} {self.class_name} ({self.detection_count})"
