from rest_framework import serializers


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