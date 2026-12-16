from django.contrib.auth import authenticate, login, logout

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .serializers import AuthLoginInputSerializer, AuthSignupInputSerializer


@api_view(["POST"])
@permission_classes([AllowAny])
def auth_signup_api(request):
    """
    [회원가입] SCR-01 M3
    POST /accounts/api/signup/

    요청 예시:
    {
        "username": "user01",
        "password": "1234"
    }

    흐름:
    1. ID / PW 검사 (ID 중복이면 400)
    2. 회원 생성
    3. 비밀번호를 뺀 회원 정보 반환
    """

    # 1️⃣ 요청 검사
    serializer = AuthSignupInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    # 2️⃣ 회원 생성
    user = serializer.save()

    # 3️⃣ 응답 (비밀번호는 절대 응답에 넣지 않음)
    return Response(
        {
            "id": user.pk,
            "username": user.username,
            "message": "회원가입이 완료되었습니다.",
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def auth_login_api(request):
    """
    [로그인] SCR-01 M4
    POST /accounts/api/login/

    요청 예시:
    {
        "username": "user01",
        "password": "1234"
    }

    흐름:
    1. ID / PW 가 들어왔는지 검사
    2. authenticate() 로 ID / PW 확인
    3. 맞으면 login() → 세션 쿠키 발급
    """

    # 1️⃣ 요청 검사
    serializer = AuthLoginInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    # 2️⃣ ID / PW 확인 (틀리면 None)
    user = authenticate(
        request,
        username=serializer.validated_data["username"],
        password=serializer.validated_data["password"],
    )

    if user is None:
        return Response(
            {"detail": "아이디 또는 비밀번호가 올바르지 않습니다."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # 3️⃣ 로그인 (sessionid 쿠키 발급)
    login(request, user)

    return Response(
        {
            "id": user.pk,
            "username": user.username,
            "message": "로그인 되었습니다.",
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def auth_logout_api(request):
    """
    [로그아웃]
    POST /accounts/api/logout/

    요청 예시 (JWT 사용 시):
    {
        "refresh": "eyJ..."
    }

    - refresh 토큰이 오면 블랙리스트에 등록 (다시 못 쓰게)
    - 세션도 지워서 로그아웃
    """
    refresh = request.data.get("refresh")
    if refresh:
        try:
            RefreshToken(refresh).blacklist()
        except TokenError:
            pass

    logout(request)
    return Response({"message": "로그아웃 되었습니다."}, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([AllowAny])
def auth_me_api(request):
    """
    [로그인 상태 확인]
    GET /accounts/api/me/

    - 화면이 처음 열릴 때 로그인 되어 있는지 확인
    - 로그인 안 되어 있어도 에러가 아니라 is_authenticated: false 로 응답
    """
    if request.user.is_authenticated:
        return Response({
            "is_authenticated": True,
            "id": request.user.id,
            "username": request.user.username,
            "is_staff": request.user.is_staff,
        })

    return Response({"is_authenticated": False})