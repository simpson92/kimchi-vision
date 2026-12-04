import mimetypes
from datetime import datetime, time, timedelta

from django.core.files.storage import default_storage
from django.http import FileResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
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
    if job.user_id != request.user.id and not request.user.is_staff:
        raise NotFound("검사 기록을 찾을 수 없습니다.")   # 남의 기록도 "없음"과 똑같이
    if job.is_hidden and not request.user.is_staff:
        raise NotFound("검사 기록을 찾을 수 없습니다.")   # 숨긴 기록은 본인에게도 "없음" (관리자는 볼 수 있음)
    return job


class JobPagination(PageNumberPagination):
    page_size = 20


@api_view(["GET", "DELETE"])
@permission_classes([IsAuthenticated])
def job_detail_api(request, job_id):
    """
    GET    /inspections/api/jobs/{job_id}/ → [I3] 검사 상세 (+ 검출 박스)
    DELETE /inspections/api/jobs/{job_id}/ → [I5] 검사 기록 숨김

    - 같은 주소(같은 기록)에 방법(Method)만 다름 → 한 view 에서 나눠서 처리
    - 로그인 안 함 → 403 / 없는 번호 · 남의 기록(관리자 제외) → 404
    """
    job = get_visible_job(request, job_id)

    if request.method == "DELETE":
        return hide_job(request, job)

    return Response(JobDetailSerializer(job).data)


def hide_job(request, job):
    """
    [I5] 검사 기록 숨김 — 실제로 지우지 않고 is_hidden = True 로만 바꿈

    - 본인 이력 · 상세에서는 사라지지만, DB · 이미지 · 마트(대시보드 숫자)는 그대로
      → 품질 기록 보존 (나중에 "왜 그날 NG 가 많았지?" 를 추적할 수 있게)
    """
    # 1️⃣ 본인만 숨길 수 있음 — 관리자는 남의 기록을 "볼 수는" 있지만 숨길 수는 없음 → 403
    #    (일반 사용자의 남의 기록은 get_visible_job 에서 이미 404)
    if job.user_id != request.user.id:
        raise PermissionDenied("본인 기록만 삭제할 수 있습니다.")

    # 2️⃣ 이미 숨긴 기록 → 본인 입장에서는 "없는" 기록 → 404
    #    (관리자는 get_visible_job 을 통과하므로, 관리자 본인 기록은 여기서 한 번 더 확인)
    if job.is_hidden:
        raise NotFound("검사 기록을 찾을 수 없습니다.")

    # 3️⃣ 아직 진행 중인 검사 → 409 Conflict (지금 상태와 충돌)
    if job.status == InspectionJob.Status.PENDING:
        return Response({"detail": "진행 중인 검사는 삭제할 수 없습니다."}, status=status.HTTP_409_CONFLICT)

    # 4️⃣ 숨김 처리 — update_fields : 이 칸만 UPDATE (다른 칸은 건드리지 않음)
    job.is_hidden = True
    job.save(update_fields=["is_hidden"])

    # 204 No Content : 성공했고, 돌려줄 본문은 없음
    return Response(status=status.HTTP_204_NO_CONTENT)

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
        jobs = jobs.filter(user=request.user, is_hidden=False)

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



@api_view(["GET"])
@permission_classes([IsAuthenticated])
def job_image_api(request, job_id):
    """
    [I4] 검사 이미지
    GET /inspections/api/jobs/{job_id}/image/

    - 공개 /media/ 주소 대신, 로그인 · 권한 확인을 거친 뒤에만 이미지를 돌려줌 (NDA)
    - 권한 규칙은 I3 와 똑같음 → get_visible_job 재사용
      (로그인 안 함 403 / 없는 번호 · 남의 기록 · 숨긴 기록 404, 관리자는 볼 수 있음)
    - 응답은 JSON 이 아니라 이미지 파일 그대로 → 화면에서 <img src="이 주소"> 로 바로 사용
    """
    job = get_visible_job(request, job_id)

    # 1️⃣ 디스크에 파일이 있는지 — 기록은 있는데 파일이 지워졌으면 404
    #    img_path 예: "uploads/2026/12/04/abc.jpg" (media 폴더 기준 저장 경로)
    if not job.img_path or not default_storage.exists(job.img_path):
        raise NotFound("이미지 파일을 찾을 수 없습니다.")

    # 2️⃣ 확장자로 종류 추측 (abc.jpg → image/jpeg, abc.png → image/png)
    content_type, _ = mimetypes.guess_type(job.img_path)

    # 3️⃣ FileResponse : 파일을 조금씩 나눠서 보냄 (큰 이미지도 메모리를 한꺼번에 쓰지 않음)
    #    파일은 응답이 끝나면 Django 가 알아서 닫아 줌
    return FileResponse(
        default_storage.open(job.img_path, "rb"),
        content_type=content_type or "application/octet-stream",
    )