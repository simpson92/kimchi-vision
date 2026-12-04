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