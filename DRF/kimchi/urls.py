from django.urls import path
from . import views

urlpatterns = [
    path("", views.index, name="index"),    # 수정 할 예정
    path("api/inspections/", views.InspectionUploadAPIView.as_view(), name="inspection-upload"),
    path("api/inspections/<int:pk>/inference/", views.InspectionInferenceAPIView.as_view(), name="inspection-inference"),
]