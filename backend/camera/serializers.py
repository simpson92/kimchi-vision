from rest_framework import serializers


class ShotOutputSerializer(serializers.Serializer):
    """촬영 요청 상태 (job_id 는 사진이 도착해 검사가 접수된 뒤에 생김)"""

    shot_id = serializers.IntegerField(source="pk")
    status = serializers.CharField()
    job_id = serializers.IntegerField(allow_null=True)
    error_msg = serializers.CharField()
