from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from . import views

app_name = "accounts"

urlpatterns = [
    path("api/signup/", views.auth_signup_api, name="auth-signup"),   # POST 회원가입
    path("api/login/", views.auth_login_api, name="auth-login"),      # POST 로그인 (세션)
    path("api/logout/", views.auth_logout_api, name="auth-logout"),   # POST 로그아웃
    path("api/me/", views.auth_me_api, name="auth-me"),               # GET  로그인 상태 확인
    path("api/token/", TokenObtainPairView.as_view(), name="auth-token"),                  # POST 토큰 발급 (A5)
    path("api/token/refresh/", TokenRefreshView.as_view(), name="auth-token-refresh"),    # POST 토큰 갱신 (A6)
]