from django.contrib.auth import get_user_model
from rest_framework import serializers


User = get_user_model()


class AuthSignupInputSerializer(serializers.Serializer):
    """
    회원가입용 Serializer

    - SCR-01 M3 : ID / PW 만 받음
    - ID 중복 검사
    - create_user()를 사용해서 비밀번호를 해시(암호화) 저장
    """

    username = serializers.CharField(max_length=150)

    password = serializers.CharField(
        write_only=True,
        min_length=4,
        style={"input_type": "password"},
    )

    def validate_username(self, value):
        """
        ID 중복 검사
        """
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("이미 사용 중인 아이디입니다.")

        return value

    def create(self, validated_data):
        """
        회원 생성
        - create_user()를 사용해야 비밀번호가 해시 처리됨
        """
        return User.objects.create_user(
            username=validated_data["username"],
            password=validated_data["password"],
        )


class AuthLoginInputSerializer(serializers.Serializer):
    """
    로그인용 Serializer
    - ID / PW 가 들어왔는지만 검사
    - 실제 ID / PW 확인은 view 에서 authenticate() 로 처리
    """

    username = serializers.CharField()

    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )