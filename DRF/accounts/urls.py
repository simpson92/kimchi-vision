from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from . import views

urlpatterns = [
    path("api/signup/", views.signup_api, name="signup-api"),   # POST 회원가입
    path("api/login/", views.login_api, name="login-api"),      # POST 로그인 (세션)
    path("api/logout/", views.logout_api, name="logout-api"),   # POST 로그아웃
    path("api/me/", views.me_api, name="me-api"),               # GET  로그인 상태 확인
    path("api/token/", TokenObtainPairView.as_view(), name="token-api"),                  # POST 토큰 발급 (A5)
    path("api/token/refresh/", TokenRefreshView.as_view(), name="token-refresh-api"),    # POST 토큰 갱신 (A6)
]