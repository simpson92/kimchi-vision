from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("api/inspections", views.InspectionViewSet, basename="inspection")

urlpatterns = [
    path("", views.index, name="index"),
    path("", include(router.urls)),
]