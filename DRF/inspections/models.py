from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


# ─────────────────────────────────────────────
# 기준 정보 (먼저 등록해 두고 계속 재사용)
# ─────────────────────────────────────────────

class Device(models.Model):
    """
    [디바이스] 장치 1대당 1줄
    - 웹 업로드도 "upload" 장치 1대로 등록해서 씁니다.
    """

    class Type(models.TextChoices):
        UPLOAD = "upload", "웹 업로드"
        CAMERA = "camera", "카메라"

    code = models.CharField("디바이스 코드", max_length=50, unique=True)
    name = models.CharField("이름", max_length=100)
    type = models.CharField("타입", max_length=20, choices=Type.choices)
    created_at = models.DateTimeField("추가 날짜", auto_now_add=True)

    class Meta:
        verbose_name = "디바이스"
        verbose_name_plural = "디바이스"

    def __str__(self):
        return f"{self.code} ({self.name})"


class AIModel(models.Model):
    """
    [AI 모델] 모델 1개(model_key)당 1줄
    """

    model_key = models.CharField("모델 키", max_length=100, unique=True)
    name = models.CharField("모델 이름", max_length=100)
    imgsz = models.IntegerField("이미지 사이즈")
    conf = models.FloatField("확신도 기준점")
    created_at = models.DateTimeField("추가 날짜", auto_now_add=True)

    class Meta:
        verbose_name = "AI 모델"
        verbose_name_plural = "AI 모델"
        constraints = [
            models.CheckConstraint(
                condition=Q(conf__gte=0) & Q(conf__lte=1),
                name="aimodel_conf_0_1",
            ),
        ]

    def __str__(self):
        return self.model_key


# ─────────────────────────────────────────────
# 검사 기록 (추론 시도 1회를 중심으로 붙음)
# ─────────────────────────────────────────────

class InferenceAttempt(models.Model):
    """
    [추론 시도] 검사 요청 1회당 1줄
    - 성공해도, 실패해도 1줄 남습니다.
    """

    class Status(models.TextChoices):
        SUCCESS = "SUCCESS", "성공"
        FAILED = "FAILED", "실패"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="attempts",
        verbose_name="회원",
    )
    device = models.ForeignKey(
        Device,
        on_delete=models.PROTECT,
        related_name="attempts",
        verbose_name="디바이스",
    )
    ai_model = models.ForeignKey(
        AIModel,
        on_delete=models.PROTECT,
        related_name="attempts",
        verbose_name="AI 모델",
    )
    file_name = models.CharField("입력 파일명", max_length=255)
    status = models.CharField("성공/실패", max_length=10, choices=Status.choices)
    error_message = models.TextField("실패 이유", null=True, blank=True)
    requested_at = models.DateTimeField("요청 날짜, 시간", default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "추론 시도"
        verbose_name_plural = "추론 시도"
        ordering = ["-requested_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["SUCCESS", "FAILED"]),
                name="attempt_status_valid",
            ),
        ]

    def __str__(self):
        return f"#{self.pk} {self.file_name} ({self.status})"


class InferenceResult(models.Model):
    """
    [추론 결과] 성공한 추론 1회당 1줄
    - 실패한 시도에는 결과가 없습니다. (추론 시도 : 추론 결과 = 1 : 0..1)
    """

    class Decision(models.TextChoices):
        OK = "OK", "정상"
        NG = "NG", "불량"

    attempt_id: int  # attempt 의 실제 컬럼 (Django 가 자동 생성, 편집기 타입 표시용)

    attempt = models.OneToOneField(
        InferenceAttempt,
        on_delete=models.CASCADE,
        related_name="result",
        verbose_name="추론 시도",
    )
    decision = models.CharField("판정 (OK/NG)", max_length=2, choices=Decision.choices)
    confidence = models.FloatField("이물 중 최고 확신도", null=True, blank=True)
    box_count = models.PositiveIntegerField("총 박스 개수")
    inference_ms = models.FloatField("추론 걸린 시간 (ms)")

    class Meta:
        verbose_name = "추론 결과"
        verbose_name_plural = "추론 결과"
        constraints = [
            models.CheckConstraint(
                condition=Q(decision__in=["OK", "NG"]),
                name="result_decision_valid",
            ),
            models.CheckConstraint(
                condition=Q(confidence__isnull=True) | (Q(confidence__gte=0) & Q(confidence__lte=1)),
                name="result_confidence_0_1",
            ),
        ]

    def __str__(self):
        return f"시도 #{self.attempt_id} → {self.decision}"


class DetectionBox(models.Model):
    """
    [상세 결과] 검출된 이물 1개당 1줄
    - 좌표는 원본 이미지 기준 픽셀, (x1, y1) 왼쪽 위 / (x2, y2) 오른쪽 아래
    """

    result = models.ForeignKey(
        InferenceResult,
        on_delete=models.CASCADE,
        related_name="boxes",
        verbose_name="추론 결과",
    )
    label = models.CharField("레이블명", max_length=50)
    confidence = models.FloatField("확신도")
    x1 = models.FloatField("x1")
    y1 = models.FloatField("y1")
    x2 = models.FloatField("x2")
    y2 = models.FloatField("y2")

    class Meta:
        verbose_name = "상세 결과"
        verbose_name_plural = "상세 결과"
        constraints = [
            models.CheckConstraint(
                condition=Q(confidence__gte=0) & Q(confidence__lte=1),
                name="box_confidence_0_1",
            ),
        ]

    def __str__(self):
        return f"{self.label} {self.confidence:.2f}"