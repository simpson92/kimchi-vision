from django.urls import path
from . import views

app_name = "inspections"

urlpatterns = [
    # GET /inspections/api/jobs/ → 검사 이력 목록 (I2) · POST → 검사 실행 (I1)
    path("api/jobs/", views.job_list_create_api, name="job-list-create"),
    # POST /inspections/api/jobs/queue/ → 검사 접수 (비동기 연습용, STEP 8 에서 위 주소로 합치고 삭제)
    path("api/jobs/queue/", views.job_queue_api, name="job-queue"),
    # GET /inspections/api/jobs/12/ → 검사 상세 (I3)
    # <int:job_id> : 주소의 숫자 부분을 job_id 라는 이름으로 view 에 넘겨줌 (숫자가 아니면 404)
    path("api/jobs/<int:job_id>/", views.job_detail_api, name="job-detail"),
    # GET /inspections/api/jobs/12/image/ → 검사 이미지 (I4)
    path("api/jobs/<int:job_id>/image/", views.job_image_api, name="job-image"),
]