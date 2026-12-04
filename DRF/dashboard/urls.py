from django.urls import path

from . import views

urlpatterns = [
    path("api/summary/", views.summary_api, name="summary-api"),
    path("api/daily/", views.daily_api, name="daily-api"),
    path("api/classes/", views.classes_api, name="classes-api"),
]