from rest_framework import serializers

from .models import Inspection


class InspectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Inspection
        fields = [
            "id",
            "image",
            "status",
            "has_foreign_object",
            "detections",
            "user",
            "created_at",
        ]

        # 사용자가 요청에 "has_foreign_object": false를 직접 넣어서 결과를 조작할 수 있어요. 그걸 막는 역할
        read_only_fields = [
            "id",
            "status",
            "has_foreign_object",
            "detections",
            "user",
            "created_at",
        ]