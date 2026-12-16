from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """
    사용자 모델
    - username(ID), password(PW) 는 AbstractUser 에 이미 들어있음
    - username 은 기본으로 중복 불가(unique)
    - 가입 시각은 AbstractUser 의 date_joined 를 씁니다.
    """

    def __str__(self):
        return self.username