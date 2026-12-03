from django.urls import path
from . import views

urlpatterns = [
    # POST /inspections/api/inference/ → AI 추론
    path("api/inference/", views.inference_api, name="inference-api"),
]