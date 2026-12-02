from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import LoginPageView, MeAPIView, SignupAPIView, SignupPageView, UserViewSet

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")

urlpatterns = [
    path("signup/", SignupPageView.as_view(), name="signup-page"),
    path("login/", LoginPageView.as_view(), name="login-page"),

    path("api/", include(router.urls)),
    path("api/signup/", SignupAPIView.as_view(), name="signup"),
    path("api/login/", TokenObtainPairView.as_view(), name="login"),
    path("api/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("api/me/", MeAPIView.as_view(), name="me"),
]