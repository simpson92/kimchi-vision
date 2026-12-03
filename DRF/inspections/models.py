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
    - 웹 업로드도 "web-upload" 라는 장치 1대로 등록해서 씁니다.
    """

    # 장치 종류 선택지 (DB에는 왼쪽 값 "upload", 화면에는 오른쪽 "웹 업로드" 가 보임)
    # 필드 이름이 device_type 이라서 클래스 이름도 DeviceType 으로 맞췄어요
    class DeviceType(models.TextChoices):
        UPLOAD = "upload", "웹 업로드"
        CAMERA = "camera", "카메라"

    # ERD: name VARCHAR(100) UK → 장치 이름은 중복될 수 없음
    name = models.CharField("장치 이름", max_length=100, unique=True)

    # ERD: device_type VARCHAR(20) → choices 로 허용값을 정해 둠
    device_type = models.CharField("장치 종류", max_length=20, choices=DeviceType.choices)

    # ERD: last_seen_at TIMESTAMPTZ NULL → 한 번도 접속 안 한 장치는 값이 없을 수 있음
    last_seen_at = models.DateTimeField("마지막 접속 시각", null=True, blank=True)

    # ERD: is_connected BOOLEAN (NOT NULL) → 처음 등록할 땐 "연결 안 됨"으로 시작
    is_connected = models.BooleanField("연결 여부", default=False)

    class Meta:
        verbose_name = "디바이스"
        verbose_name_plural = "디바이스"
        constraints = [
            # choices 는 admin·폼에서만 검사해요. DB 에 직접 넣으면 "phone" 도 들어가 버려요.
            # → DB 자체에서도 막도록 CHECK 제약을 걸어 둠
            models.CheckConstraint(
                condition=Q(device_type__in=["upload", "camera"]),
                name="device_type_valid",
            ),
        ]

    def __str__(self):
        # admin 목록이나 shell 에서 객체를 출력할 때 보이는 이름
        return self.name

class AIModel(models.Model):
    """
    [AI 모델] 모델 버전 1개당 1줄
    - 같은 이름이라도 버전이 다르면 다른 줄 (name + version 을 묶어서 중복 불가)
    """

    # ERD: name VARCHAR(50) UK1, version VARCHAR(20) UK1
    # → 각각에는 unique=True 를 붙이지 않아요! (붙이면 같은 이름의 새 버전을 못 만듦)
    # → 둘을 "묶어서" 중복 불가로 만드는 건 아래 Meta 의 UniqueConstraint 가 담당
    name = models.CharField("모델 이름", max_length=50)
    version = models.CharField("버전", max_length=20)

    # ERD: weights_path VARCHAR(255) → .pt 파일 위치 (AI 서버가 어떤 가중치를 쓰는지 기록)
    weights_path = models.CharField("가중치 파일 경로", max_length=255)

    # ERD: imgsz INTEGER → YOLO 입력 크기 (예: 640)
    imgsz = models.IntegerField("입력 이미지 크기")

    # ERD: conf_threshold DOUBLE PRECISION → 이 값 이상의 박스만 검출로 인정 (예: 0.25)
    conf_threshold = models.FloatField("확신도 기준점")

    # ERD: is_active BOOLEAN → 새로 등록한 모델은 "사용 중"으로 시작
    is_active = models.BooleanField("사용 중", default=True)

    class Meta:
        verbose_name = "AI 모델"
        verbose_name_plural = "AI 모델"
        constraints = [
            # ⭐ ERD 의 UK1 + UK1 = 복합 UNIQUE
            # kimchi-yolo11 + exp001 ✅ / kimchi-yolo11 + exp002 ✅ / kimchi-yolo11 + exp001 다시 ❌
            models.UniqueConstraint(
                fields=["name", "version"],
                name="aimodel_name_version_unique",
            ),
            # 확신도는 0~1 사이만 (기존 코드의 안전장치를 새 이름에 맞춰 유지)
            models.CheckConstraint(
                condition=Q(conf_threshold__gte=0) & Q(conf_threshold__lte=1),
                name="aimodel_conf_threshold_0_1",
            ),
            # 이미지 크기는 0보다 커야 함
            models.CheckConstraint(
                condition=Q(imgsz__gt=0),
                name="aimodel_imgsz_positive",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.version})"   # 예: kimchi-yolo11 (exp001)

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