from django.urls import path
from . import views

urlpatterns = [
    path("", views.index, name="index"),    # 수정 할 예정
]