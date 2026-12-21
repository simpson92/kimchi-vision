from rest_framework import serializers


class PersonSerializer(serializers.Serializer):
    """fall_extract.py 가 만든 사람 1명 (좌표는 0~1)"""

    box = serializers.ListField(child=serializers.FloatField(), min_length=4, max_length=4)
    conf = serializers.FloatField()
    kpts = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=3, max_length=3),
        min_length=17,
        max_length=17,
    )


class FrameSerializer(serializers.Serializer):
    i = serializers.IntegerField(min_value=0)       # 프레임 번호
    t = serializers.FloatField(min_value=0)         # 영상 안의 시간 (초)
    person = PersonSerializer(allow_null=True)      # 사람을 못 찾은 프레임은 null


class PoseFrameInputSerializer(serializers.Serializer):
    """POST /safety/api/pose/ 입력"""

    device = serializers.CharField(max_length=100)  # 카메라 이름 (예: cam-line1)
    frame = FrameSerializer()


class LineOutputSerializer(serializers.Serializer):
    """라인 상태 출력"""

    name = serializers.CharField()
    status = serializers.CharField()
    stopped_at = serializers.DateTimeField(allow_null=True)
    stop_reason = serializers.CharField()
