import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


def new_event_id():
    """
    [event_id 자동 생성]
    - 추론 결과마다 겹치지 않는 문자열 ID 를 만듭니다. (예: "evt_3f2a9c...")
    - id(숫자 PK)는 우리 DB 안에서만 의미가 있지만,
      event_id 는 AI 서버 · 레이크하우스 파일 · 로그처럼 DB 바깥에서도 같은 결과를 가리킬 때 씁니다.
    - lambda 가 아니라 함수로 만든 이유: migration 파일에 "이 함수를 불러라"라고 저장되어야 하기 때문
    """
    return f"evt_{uuid.uuid4().hex}"


# ─────────────────────────────────────────────
# 기준 정보 (먼저 등록해 두고 계속 재사용)
# ─────────────────────────────────────────────

class Device(models.Model):
    """
    [디바이스] 장치 1대당 1줄
    - 웹 업로드도 "web-upload" 라는 장치 1대로 등록해서 씁니다.
    """

    # 장치 종류 선택지 (DB 에는 왼쪽 값 "upload", 화면에는 오른쪽 "웹 업로드" 가 보임)
    class DeviceType(models.TextChoices):
        UPLOAD = "upload", "웹 업로드"
        CAMERA = "camera", "카메라"

    # ERD: name VARCHAR(100) UK
    name = models.CharField("장치 이름", max_length=100, unique=True)
    # ERD: device_type VARCHAR(20)
    device_type = models.CharField("장치 종류", max_length=20, choices=DeviceType.choices)
    # ERD: last_seen_at TIMESTAMPTZ NULL → 한 번도 접속 안 한 장치는 값이 없음
    last_seen_at = models.DateTimeField("마지막 접속 시각", null=True, blank=True)
    # ERD: is_connected BOOLEAN → 처음 등록할 땐 "연결 안 됨"
    is_connected = models.BooleanField("연결 여부", default=False)

    class Meta:
        verbose_name = "디바이스"
        verbose_name_plural = "디바이스"
        constraints = [
            # choices 는 admin·폼에서만 검사 → DB 에서도 막도록 CHECK 추가
            models.CheckConstraint(
                condition=Q(device_type__in=["upload", "camera"]),
                name="device_type_valid",
            ),
        ]

    def __str__(self):
        return self.name


class AIModel(models.Model):
    """
    [AI 모델] 모델 버전 1개당 1줄
    - 같은 이름이라도 버전이 다르면 다른 줄 (name + version 을 묶어서 중복 불가)
    - 쓴 기록이 있는 모델은 삭제할 수 없습니다(PROTECT). 대신 is_active=False 로 사용 중지합니다.
    """

    # ERD: name VARCHAR(50) UK1, version VARCHAR(20) UK1 → 각각에는 unique 를 붙이지 않음
    name = models.CharField("모델 이름", max_length=50)
    version = models.CharField("버전", max_length=20)
    # ERD: weights_path VARCHAR(255) → .pt 가중치 파일 위치
    weights_path = models.CharField("가중치 파일 경로", max_length=255)
    # ERD: imgsz INTEGER → YOLO 입력 크기 (예: 640)
    imgsz = models.IntegerField("입력 이미지 크기")
    # ERD: conf_threshold DOUBLE PRECISION → 이 값 이상의 박스만 검출로 인정 (예: 0.25)
    conf_threshold = models.FloatField("확신도 기준점")
    # ERD: is_active BOOLEAN → 새로 등록하면 "사용 중"
    is_active = models.BooleanField("사용 중", default=True)

    class Meta:
        verbose_name = "AI 모델"
        verbose_name_plural = "AI 모델"
        constraints = [
            # ERD 의 UK1 + UK1 = 두 컬럼을 묶은 복합 UNIQUE
            models.UniqueConstraint(
                fields=["name", "version"],
                name="aimodel_name_version_unique",
            ),
            models.CheckConstraint(
                condition=Q(conf_threshold__gte=0) & Q(conf_threshold__lte=1),
                name="aimodel_conf_threshold_0_1",
            ),
            models.CheckConstraint(
                condition=Q(imgsz__gt=0),
                name="aimodel_imgsz_positive",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.version})"


# ─────────────────────────────────────────────
# 검사 기록 (요청 → 결과 → 검출 상세)
# ─────────────────────────────────────────────

class InspectionJob(models.Model):
    """
    [검사 요청] 검사 요청 1회당 1줄
    - 추론을 시작하기 전에 먼저 만들어지고 (PENDING),
      끝나면 성공(SUCCESS) 또는 실패(FAILED)로 바뀝니다.
    - 실패해도 1줄 남습니다. 결과(InferenceEvent)는 성공했을 때만 생깁니다.
    - ERD 의 data_id 는 순환 참조(Job → Raw → Event → Job)를 없애기 위해 두지 않습니다.
      원본은 job.event.raw 로 찾아갑니다.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "대기"
        RUNNING = "RUNNING", "실행 중"
        SUCCESS = "SUCCESS", "성공"
        FAILED = "FAILED", "실패"

    # ERD: user_id BIGINT NULL → 회원이 탈퇴해도 검사 기록은 남기고 user 만 NULL
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="jobs",          # user.jobs.all()
        verbose_name="요청한 회원",
    )
    # ERD: ai_model_id BIGINT NULL → 쓴 기록이 있는 모델은 삭제 금지
    ai_model = models.ForeignKey(
        AIModel,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="jobs",          # ai_model.jobs.all()
        verbose_name="AI 모델",
    )
    # ERD: status VARCHAR(10)
    status = models.CharField("상태", max_length=10, choices=Status.choices, default=Status.PENDING)
    # ERD: img_path VARCHAR(255)
    img_path = models.CharField("이미지 경로", max_length=255)
    # ERD: requested_at TIMESTAMPTZ → 날짜별 조회가 많아서 색인(db_index)
    requested_at = models.DateTimeField("요청 시각", default=timezone.now, db_index=True)
    # Worker 가 실행을 시작한 시각 (10회차) → started_at - requested_at = 큐 대기 시간
    started_at = models.DateTimeField("실행 시작 시각", null=True, blank=True)
    # ERD: duration_ms INTEGER NULL → 끝나기 전에는 값이 없음
    duration_ms = models.IntegerField("처리 시간 (ms)", null=True, blank=True)
    # ERD: error_msg TEXT NULL → 실패했을 때만
    error_msg = models.TextField("실패 이유", null=True, blank=True)
    # ERD: is_hidden BOOLEAN → 사용자가 "삭제"를 누르면 True (실제로 지우지 않고 숨김)
    # - 본인 이력 · 상세에서는 안 보이고, 관리자 · 통계 · 마트에는 그대로 남음 (품질 기록 보존)
    is_hidden = models.BooleanField("숨김", default=False)

    class Meta:
        verbose_name = "검사 요청"
        verbose_name_plural = "검사 요청"
        ordering = ["-requested_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["PENDING", "RUNNING", "SUCCESS", "FAILED"]),
                name="job_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(duration_ms__isnull=True) | Q(duration_ms__gte=0),
                name="job_duration_ms_positive",
            ),
        ]

    def __str__(self):
        return f"Job #{self.pk} ({self.status})"


class InferenceEvent(models.Model):
    """
    [추론 결과] 성공한 검사 요청 1회당 1줄
    - 검사 요청 : 추론 결과 = 1 : 0..1 (실패한 요청에는 결과가 없음)
    - 판정(decision)은 AI 예측값이 아니라 "서비스 판정"입니다. (OK / NG / UNKNOWN)
    """

    class Decision(models.TextChoices):
        OK = "OK", "정상"
        NG = "NG", "불량"
        UNKNOWN = "UNKNOWN", "판정불가"

    # ERD: event_id VARCHAR(180) UK → 값을 안 주면 자동 생성
    event_id = models.CharField("결과 ID", max_length=180, unique=True, default=new_event_id, editable=False)
    # ERD: job_id BIGINT FK,UK → FK + UK = OneToOneField
    job = models.OneToOneField(
        InspectionJob,
        on_delete=models.CASCADE,     # 요청이 지워지면 그 결과도 의미가 없음
        related_name="event",         # job.event
        verbose_name="검사 요청",
    )
    # ERD: model_id BIGINT → 이름을 ai_model 로 통일 (컬럼 ai_model_id)
    ai_model = models.ForeignKey(
        AIModel,
        on_delete=models.PROTECT,
        related_name="events",        # ai_model.events.all()
        verbose_name="AI 모델",
    )
    # ERD: device_id BIGINT NULL
    device = models.ForeignKey(
        Device,
        on_delete=models.PROTECT,     # 기록이 있는 장치는 삭제 금지
        null=True,
        blank=True,
        related_name="events",        # device.events.all()
        verbose_name="디바이스",
    )
    # ERD: decision VARCHAR(8)
    decision = models.CharField("판정", max_length=8, choices=Decision.choices)
    # ERD: file_name VARCHAR(255) → 사용자가 올린 원래 파일 이름
    file_name = models.CharField("입력 파일명", max_length=255)
    # ERD: detection_count INTEGER → 검출된 박스 수 (0 이상)
    detection_count = models.PositiveIntegerField("검출 개수")
    # ERD: confidence DOUBLE PRECISION NULL → 이물 중 최고 확신도 (박스가 없으면 NULL)
    confidence = models.FloatField("최고 확신도", null=True, blank=True)
    # ERD: rule_version VARCHAR(20) → 판정 규칙이 바뀌어도 어떤 규칙으로 판정했는지 추적
    rule_version = models.CharField("판정 규칙 버전", max_length=20, default="v1")
    # ERD: recorded_at TIMESTAMPTZ → 마트(날짜별 집계)의 기준 시각
    recorded_at = models.DateTimeField("기록 시각", default=timezone.now, db_index=True)

    class Meta:
        verbose_name = "추론 결과"
        verbose_name_plural = "추론 결과"
        ordering = ["-recorded_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(decision__in=["OK", "NG", "UNKNOWN"]),
                name="event_decision_valid",
            ),
            models.CheckConstraint(
                condition=Q(confidence__isnull=True) | (Q(confidence__gte=0) & Q(confidence__lte=1)),
                name="event_confidence_0_1",
            ),
        ]

    def __str__(self):
        return f"{self.event_id} → {self.decision}"


class DetectionResult(models.Model):
    """
    [검출 상세] 검출된 이물 1개당 1줄
    - 추론 결과 : 검출 상세 = 1 : N (이물이 0개면 0줄)
    - 좌표는 원본 이미지 기준 픽셀, (x1, y1) 왼쪽 위 / (x2, y2) 오른쪽 아래
    """

    # ERD: inference_id BIGINT FK
    inference = models.ForeignKey(
        InferenceEvent,
        on_delete=models.CASCADE,     # 결과가 지워지면 박스도 같이
        related_name="detections",    # event.detections.all()
        verbose_name="추론 결과",
    )
    # ERD: class_id SMALLINT → YOLO 클래스 번호 (0~6)
    class_id = models.PositiveSmallIntegerField("클래스 번호")
    # ERD: class_name VARCHAR(50) → 클래스 이름 (예: insect)
    class_name = models.CharField("클래스 이름", max_length=50)
    # ERD: x1, y1, x2, y2 DOUBLE PRECISION
    x1 = models.FloatField("x1")
    y1 = models.FloatField("y1")
    x2 = models.FloatField("x2")
    y2 = models.FloatField("y2")
    # ERD: confidence DOUBLE PRECISION
    confidence = models.FloatField("확신도")

    class Meta:
        verbose_name = "검출 상세"
        verbose_name_plural = "검출 상세"
        constraints = [
            models.CheckConstraint(
                condition=Q(confidence__gte=0) & Q(confidence__lte=1),
                name="detection_confidence_0_1",
            ),
        ]

    def __str__(self):
        return f"{self.class_name} {self.confidence:.2f}"
