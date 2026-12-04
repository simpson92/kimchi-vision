from django.urls import path
from . import views

urlpatterns = [
    # POST /inspections/api/inference/ → AI 추론
    path("api/inference/", views.inference_api, name="inference-api"),
    path("api/jobs/", views.job_list_api, name="job-list-api"),
    # GET /inspections/api/jobs/12/ → 검사 상세 (I3)
    # <int:job_id> : 주소의 숫자 부분을 job_id 라는 이름으로 view 에 넘겨줌 (숫자가 아니면 404)
    path("api/jobs/<int:job_id>/", views.job_detail_api, name="job-detail-api"),
]