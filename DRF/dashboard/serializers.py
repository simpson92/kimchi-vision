from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

DEFAULT_DAYS = 7
MAX_DAYS = 366


class DateRangeQuerySerializer(serializers.Serializer):
    """[S1 · S2 · S3] 통계 기간 쿼리 검사. 날짜를 안 주면 최근 7일(오늘 포함)"""

    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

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