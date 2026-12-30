from django.urls import path
from . import views

app_name = "camera"

urlpatterns = [
    # POST /camera/api/shots/ → 촬영 요청 (웹 버튼)
    path("api/shots/", views.shot_create_api, name="shot-create"),
    # POST /camera/api/shots/claim/ → 촬영 프로그램이 요청 가져가기 (없으면 204)
    path("api/shots/claim/", views.shot_claim_api, name="shot-claim"),
    # GET /camera/api/shots/3/ → 촬영 상태
    path("api/shots/<int:shot_id>/", views.shot_detail_api, name="shot-detail"),
    # POST /camera/api/shots/3/photo/ → 사진 받기 → 검사 접수
    path("api/shots/<int:shot_id>/photo/", views.shot_photo_api, name="shot-photo"),
    # POST /camera/api/shots/3/fail/ → 촬영 실패 알림
    path("api/shots/<int:shot_id>/fail/", views.shot_fail_api, name="shot-fail"),
]
