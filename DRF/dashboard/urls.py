from django.urls import path

from . import views

urlpatterns = [
    path("api/summary/", views.summary_api, name="summary-api"),
]