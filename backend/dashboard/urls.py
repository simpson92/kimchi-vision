from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.dashboard_page, name="dashboard-page"),
    path("api/summary/", views.stats_summary_api, name="stats-summary"),
    path("api/daily/", views.stats_daily_api, name="stats-daily"),
    path("api/classes/", views.stats_classes_api, name="stats-classes"),
]