from django.urls import path
from . import views

urlpatterns = [
    path("api/signup/", views.signup_api, name="signup-api"),   # POST 회원가입
    path("api/login/", views.login_api, name="login-api"),      # POST 로그인
    path("api/logout/", views.logout_api, name="logout-api"),   # POST 로그아웃
    path("api/me/", views.me_api, name="me-api"),               # GET  로그인 상태 확인
]