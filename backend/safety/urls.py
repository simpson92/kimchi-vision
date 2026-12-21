from django.urls import path
from . import views

app_name = "safety"

urlpatterns = [
    # POST /safety/api/pose/ → 관절 프레임 1장 받아서 쓰러짐 판정 (S4)
    path("api/pose/", views.pose_frame_api, name="pose-frame"),
    # GET /safety/api/line/ → 라인 상태 (가동 / 정지)
    path("api/line/", views.line_status_api, name="line-status"),
    # POST /safety/api/line/resume/ → 관리자 재가동
    path("api/line/resume/", views.line_resume_api, name="line-resume"),
]
