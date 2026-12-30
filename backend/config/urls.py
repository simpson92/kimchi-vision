from django.contrib import admin
from django.urls import include, path

from inspections import views as inspection_views
from inspections.pipeline_metrics import pipeline_metrics_view

from .views import health_api

urlpatterns = [
    path('', inspection_views.main_page, name='main-page'),   # 메인 화면 (= 검사 화면)
    path('history/', inspection_views.history_page, name='history-page'),   # SCR-02 내 검사 이력
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),               # 회원가입 / 로그인
    path('inspections/', include('inspections.urls')),         # 검사 API
    path('dashboard/', include('dashboard.urls')),
    path('safety/', include('safety.urls')),                   # S4 쓰러짐 감지 · 라인 상태
    path('camera/', include('camera.urls')),                   # 카메라 촬영 요청 (버튼 → PC 촬영 프로그램)
    path('health/', health_api, name='health'),                # 서버가 켜져 있는지 (Kubernetes 가 5초마다 확인)
    path('', include('django_prometheus.urls')),               # /metrics (Prometheus 가 5초마다 가져감)
    path('pipeline-metrics', pipeline_metrics_view),           # P3 Redis 큐 길이 · DB 상태별 작업 수
]

# 공개 /media/ 주소는 두지 않음 (NDA)
# → 업로드 이미지는 로그인 · 권한 확인을 거치는 I4 (/inspections/api/jobs/{job_id}/image/) 로만 볼 수 있음