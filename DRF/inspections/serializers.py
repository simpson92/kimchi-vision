from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from .models import InferenceEvent, InspectionJob


# 업로드 최대 용량 (10MB)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


class InferenceRequestSerializer(serializers.Serializer):
    """
    AI 추론 요청 형식

    - image : 이미지 파일 (필수)
      → ImageField 가 Pillow 로 실제로 열어서 이미지가 맞는지 검사
    """

    image = serializers.ImageField()

    def validate_image(self, value):
        """
        용량 검사
        """
        if value.size > MAX_UPLOAD_BYTES:
            raise serializers.ValidationError("이미지는 10MB 이하만 올릴 수 있습니다.")

        return value


DEFAULT_DAYS = 7
MAX_DAYS = 366


class JobListQuerySerializer(serializers.Serializer):
    """[I2] 검사 이력 목록 쿼리 검사. 날짜를 안 주면 최근 7일(오늘 포함)"""

    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    status = serializers.ChoiceField(choices=InspectionJob.Status.choices, required=False)
    decision = serializers.ChoiceField(choices=InferenceEvent.Decision.choices, required=False)
    scope = serializers.ChoiceField(choices=["all"], required=False)
    user = serializers.CharField(required=False)

    def validate(self, data):
        date_to = data.get("date_to", timezone.localdate())
        date_from = data.get("date_from", date_to - timedelta(days=DEFAULT_DAYS - 1))

        if date_from > date_to:
            raise serializers.ValidationError({"date_from": ["시작 날짜가 끝 날짜보다 늦습니다."]})
        if (date_to - date_from).days + 1 > MAX_DAYS:
            raise serializers.ValidationError({"date_from": [f"기간은 최대 {MAX_DAYS}일까지 조회할 수 있습니다."]})

        data["date_from"] = date_from
        data["date_to"] = date_to
        return data


class JobListSerializer(serializers.ModelSerializer):
    """[I2] 검사 이력 목록 응답 1줄. 실패 · 진행 중이면 결과 값은 null"""

    job_id = serializers.IntegerField(source="id")
    username = serializers.CharField(source="user.username", default=None)
    file_name = serializers.CharField(source="event.file_name", default=None)
    decision = serializers.CharField(source="event.decision", default=None)
    detection_count = serializers.IntegerField(source="event.detection_count", default=None)
    confidence = serializers.FloatField(source="event.confidence", default=None)

    class Meta:
        model = InspectionJob
        fields = [
            "job_id",
            "username",
            "requested_at",
            "status",
            "file_name",
            "decision",
            "detection_count",
            "confidence",
            "duration_ms",
        ]



# ─────────────────────────────────────────────
# I3. 검사 상세 : 요청 → 결과 → 검출 박스 (3단 중첩)
# ─────────────────────────────────────────────

class DetectionSerializer(serializers.Serializer):
    """검출 박스 1개 — DB 는 x1 · y1 · x2 · y2 4칸, 응답은 bbox 리스트 1칸"""

    class_id = serializers.IntegerField()
    class_name = serializers.CharField()
    confidence = serializers.FloatField()
    bbox = serializers.SerializerMethodField()

    def get_bbox(self, det):
        # [왼쪽 위 x, 왼쪽 위 y, 오른쪽 아래 x, 오른쪽 아래 y] — 원본 이미지 기준 픽셀
        return [det.x1, det.y1, det.x2, det.y2]


class InferenceResultSerializer(serializers.Serializer):
    """추론 결과 (InferenceEvent) + 그 안의 검출 박스들"""

    event_id = serializers.CharField()
    decision = serializers.CharField()
    file_name = serializers.CharField()
    detection_count = serializers.IntegerField()
    confidence = serializers.FloatField(allow_null=True)
    rule_version = serializers.CharField()
    recorded_at = serializers.DateTimeField()
    ai_model = serializers.SerializerMethodField()
    device = serializers.SerializerMethodField()
    # many=True : 박스가 여러 개 → 리스트로. 이름이 모델의 related_name("detections")과 같아서 자동으로 찾아감
    detections = DetectionSerializer(many=True)

    def get_ai_model(self, event):
        return {"name": event.ai_model.name, "version": event.ai_model.version}

    def get_device(self, event):
        return event.device.name if event.device else None


class JobDetailSerializer(serializers.Serializer):
    """
    [I3] 검사 상세

    - 성공 : result 안에 결과 + 박스
    - 실패 · 진행 중 : result 가 null (결과가 없으니까), 실패 이유는 error_msg
    """

    job_id = serializers.IntegerField(source="pk")
    username = serializers.SerializerMethodField()
    requested_at = serializers.DateTimeField()       # +09:00 (한국시간) 으로 나감
    status = serializers.CharField()
    duration_ms = serializers.IntegerField(allow_null=True)
    error_msg = serializers.CharField(allow_null=True)
    image_url = serializers.SerializerMethodField()
    result = serializers.SerializerMethodField()

    def get_username(self, job):
        return job.user.username if job.user else None   # 탈퇴한 회원이면 None

    def get_image_url(self, job):
        # 이미지는 공개 /media/ 주소가 아니라, 로그인 확인을 거치는 I4 주소로만 줌 (NDA)
        return f"/inspections/api/jobs/{job.pk}/image/"

    def get_result(self, job):
        event = getattr(job, "event", None)       # 결과가 없으면 에러 대신 None
        if event is None:
            return None
        return InferenceResultSerializer(event).data