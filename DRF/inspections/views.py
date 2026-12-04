from datetime import datetime, time, timedelta

from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import InspectionJob
from .serializers import (
    InferenceRequestSerializer,
    JobDetailSerializer,       # I3 상세 (우리)
    JobListQuerySerializer,    # I2 목록 쿼리 검사 (팀원)
    JobListSerializer,         # I2 목록 한 줄 (팀원)
)
from .services import InspectionError, run_inspection   # 저장 · AI 호출 흐름은 services.py 에 모아 둠


@ensure_csrf_cookie
def main_page(request):
    """
    [메인 화면] = 검사 화면 (피그마 Desktop - 1)
    GET /

    - ensure_csrf_cookie : 화면이 열릴 때 csrftoken 쿠키를 브라우저에 심어줍니다.
    → JS(api.js)가 POST 요청할 때 이 값을 X-CSRFToken 헤더로 보냅니다.
    """
    return render(request, "inspections/main.html")


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def inference_api(request):
    """
    [AI 추론] 피그마 ②
    POST /inspections/api/inference/

    - 로그인 후 사용 가능
    - image : ⑤ 파일 불러오기로 선택한 이미지
    - 실제 추론은 FastAPI AI 서버(AI/, :8001)가 담당 → ai_gateway 를 통해 호출
    - 결과는 DB 에 저장됩니다 : InspectionJob → InferenceEvent → DetectionResult · LakehouseRaw
      (흐름은 inspections/services.py 의 run_inspection 참고)
    """

    # 1️⃣ 요청 검사 (이미지가 아니거나 10MB 초과면 여기서 400, DB 에는 아무것도 안 남음)
    serializer = InferenceRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    image_file = serializer.validated_data["image"]

    # 2️⃣ 검사 실행 + 저장
    # 실패해도 검사 요청(Job)은 FAILED 로 남고, 그 번호(job_id)를 응답에 같이 돌려줌
    try:
        job, event, image, result = run_inspection(request.user, image_file)
    except InspectionError as error:
        return Response(
            {"detail": error.message, "job_id": error.job.pk},
            status=error.status_code,
        )

    # 3️⃣ 결과 반환 (화면이 쓰던 값은 그대로 + 저장된 기록 번호 추가)
    return Response(
        {
            "file_name": image_file.name,
            "width": image.width,
            "height": image.height,
            **result,
            "job_id": job.pk,
            "event_id": event.event_id,
            "decision": event.decision,
        },
        status=status.HTTP_200_OK,
    )


def get_visible_job(request, job_id):
    """
    job_id 로 검사 기록을 찾되, 볼 권한이 없으면 404

    - 본인 기록 → OK
    - 관리자(is_staff) → 남의 기록도 OK
    - 그 외 (없는 번호 · 남의 기록) → 둘 다 똑같이 404
      → "그 번호의 기록이 있긴 하다"는 사실조차 알려주지 않기 위해
    - I3 (상세) · I4 (이미지) 가 같이 씀
    """
    job = (
        InspectionJob.objects
        .select_related("user", "event__ai_model", "event__device")   # 1:1 · N:1 은 JOIN 으로 한 번에
        .prefetch_related("event__detections")                        # 1:N (박스들) 은 쿼리 1번 더
        .filter(pk=job_id)
        .first()
    )
    if job is None:
        raise NotFound("검사 기록을 찾을 수 없습니다.")
    if job.user_id != request.user.id and not request.user.is_staff:
        raise NotFound("검사 기록을 찾을 수 없습니다.")   # 남의 기록도 "없음"과 똑같이
    return job


class JobPagination(PageNumberPagination):
    page_size = 20


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def job_detail_api(request, job_id):
    """
    [I3] 검사 상세 (+ 검출 박스)
    GET /inspections/api/jobs/{job_id}/

    - 로그인 안 함 → 403 / 없는 번호 · 남의 기록(관리자 제외) → 404
    """
    job = get_visible_job(request, job_id)
    return Response(JobDetailSerializer(job).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def job_list_api(request):
    """
    [I2] 검사 이력 목록
    GET /inspections/api/jobs/
    """
    query = JobListQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    q = query.validated_data

    if ("scope" in q or "user" in q) and not request.user.is_staff:
        return Response(
            {"detail": "scope · user 는 관리자만 사용할 수 있습니다."},
            status=status.HTTP_403_FORBIDDEN,
        )

    jobs = InspectionJob.objects.select_related("user", "event")
    if "user" in q:
        jobs = jobs.filter(user__username=q["user"])
    elif "scope" not in q:
        jobs = jobs.filter(user=request.user)

    tz = timezone.get_current_timezone()
    start = datetime.combine(q["date_from"], time.min, tzinfo=tz)
    end = datetime.combine(q["date_to"], time.min, tzinfo=tz) + timedelta(days=1)
    jobs = jobs.filter(requested_at__gte=start, requested_at__lt=end)

    if "status" in q:
        jobs = jobs.filter(status=q["status"])
    if "decision" in q:
        jobs = jobs.filter(event__decision=q["decision"])

    jobs = jobs.order_by("-requested_at", "-id")
    paginator = JobPagination()
    page = paginator.paginate_queryset(jobs, request)
    return paginator.get_paginated_response(JobListSerializer(page, many=True).data)