import logging
import mimetypes
import time

from django.core.files.storage import default_storage
from django.http import FileResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from dashboard.services import to_kst_range
from .models import InspectionJob
from .serializers import (
    InspectionRunInputSerializer,
    JobDetailOutputSerializer,       # I3 상세 
    JobListInputSerializer,    # I2 목록 쿼리 검사 
    JobListOutputSerializer,         # I2 목록 한 줄 
)
from .services import InspectionError, inspection_queue, inspection_run, to_elapsed_ms   # 저장 · AI 호출 흐름은 services.py 에 모아 둠

logger = logging.getLogger(__name__)


@ensure_csrf_cookie
def main_page(request):
    """
    [메인 화면] = 검사 화면 (피그마 Desktop - 1)
    GET /

    - ensure_csrf_cookie : 화면이 열릴 때 csrftoken 쿠키를 브라우저에 심어줍니다.
    → JS(api.js)가 POST 요청할 때 이 값을 X-CSRFToken 헤더로 보냅니다.
    """
    return render(request, "inspections/main.html")


@ensure_csrf_cookie
def history_page(request):
    """
    [SCR-02 내 검사 이력 화면]
    GET /history/

    - 토큰이 브라우저(localStorage)에 있어서, 서버는 HTML 을 줄 때 누가 왔는지 모름
      → HTML 은 그대로 주고, history.js 가 A4(/accounts/api/me/)로 로그인 확인 후 아니면 / 로 보냄
    - 실제 데이터는 I2 · I3 · I4 · I5 의 IsAuthenticated 가 막음 (대시보드와 같은 방식)
    """
    return render(request, "inspections/history.html")


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def job_list_create_api(request):
    """
    GET  /inspections/api/jobs/ → [I2] 검사 이력 목록
    POST /inspections/api/jobs/ → [I1] 검사 실행 (AI 추론 + 저장)

    - 같은 주소에 방법(Method)만 다름 → 한 view 에서 나눠서 처리 (07 NM-31)
    """
    if request.method == "POST":
        return job_create(request)
    return job_list(request)


def job_create(request):
    """
    [I1] 검사 실행 (AI 추론 + 저장) SCR-01 M2
    POST /inspections/api/jobs/

    - 로그인 후 사용 가능
    - image : M5 파일 불러오기로 선택한 이미지
    - 실제 추론은 FastAPI AI 서버(AI/, :8001)가 담당 → ai_gateway 를 통해 호출
    - 결과는 DB 에 저장됩니다 : InspectionJob → InferenceEvent → DetectionResult · LakehouseRaw
      (흐름은 inspections/services.py 의 inspection_run 참고)
    """
    start = time.perf_counter()
    logger.info("event=request_received user_id=%s", request.user.pk)

    # 1️⃣ 요청 검사 (이미지가 아니거나 10MB 초과면 여기서 400, DB 에는 아무것도 안 남음)
    serializer = InspectionRunInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    image_file = serializer.validated_data["image"]

    # 2️⃣ 검사 실행 + 저장
    # 실패해도 검사 요청(Job)은 FAILED 로 남고, 그 번호(job_id)를 응답에 같이 돌려줌
    try:
        job, event, image, result = inspection_run(request.user, image_file)
    except InspectionError as error:
        logger.warning(
            "event=response_sent job_id=%s status=%s duration_ms=%s",
            error.job.pk, error.status_code, to_elapsed_ms(start),
        )
    
        return Response(
            {"detail": error.message, "job_id": error.job.pk},
            status=error.status_code,
        )

    # 3️⃣ 결과 반환 (화면이 쓰던 값은 그대로 + 저장된 기록 번호 추가)
    logger.info(
        "event=response_sent job_id=%s status=200 duration_ms=%s",
        job.pk, to_elapsed_ms(start),
    )
    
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


def job_get_visible(request, job_id):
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
    - 로그인 안 함 → 401 / 없는 번호 · 남의 기록(관리자 제외) → 404
    """
    job = job_get_visible(request, job_id)

    if request.method == "DELETE":
        return job_hide(request, job)

    return Response(JobDetailOutputSerializer(job).data)


def job_hide(request, job):
    """
    [I5] 검사 기록 숨김 — 실제로 지우지 않고 is_hidden = True 로만 바꿈

    - 본인 이력 · 상세에서는 사라지지만, DB · 이미지 · 마트(대시보드 숫자)는 그대로
      → 품질 기록 보존 (나중에 "왜 그날 NG 가 많았지?" 를 추적할 수 있게)
    """
    # 1️⃣ 본인만 숨길 수 있음 — 관리자는 남의 기록을 "볼 수는" 있지만 숨길 수는 없음 → 403
    #    (일반 사용자의 남의 기록은 job_get_visible 에서 이미 404)
    if job.user_id != request.user.id:
        raise PermissionDenied("본인 기록만 삭제할 수 있습니다.")

    # 2️⃣ 이미 숨긴 기록 → 본인 입장에서는 "없는" 기록 → 404
    #    (관리자는 job_get_visible 을 통과하므로, 관리자 본인 기록은 여기서 한 번 더 확인)
    if job.is_hidden:
        raise NotFound("검사 기록을 찾을 수 없습니다.")

    # 3️⃣ 아직 진행 중인 검사(대기 · 실행 중) → 409 Conflict (지금 상태와 충돌)
    if job.status in (InspectionJob.Status.PENDING, InspectionJob.Status.RUNNING):
        return Response({"detail": "진행 중인 검사는 삭제할 수 없습니다."}, status=status.HTTP_409_CONFLICT)

    # 4️⃣ 숨김 처리 — update_fields : 이 칸만 UPDATE (다른 칸은 건드리지 않음)
    job.is_hidden = True
    job.save(update_fields=["is_hidden"])

    # 204 No Content : 성공했고, 돌려줄 본문은 없음
    return Response(status=status.HTTP_204_NO_CONTENT)

def job_list(request):
    """
    [I2] 검사 이력 목록
    GET /inspections/api/jobs/
    """
    query = JobListInputSerializer(data=request.query_params)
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

    start, end = to_kst_range(q["date_from"], q["date_to"])
    jobs = jobs.filter(requested_at__gte=start, requested_at__lt=end)

    if "status" in q:
        jobs = jobs.filter(status=q["status"])
    if "decision" in q:
        jobs = jobs.filter(event__decision=q["decision"])

    jobs = jobs.order_by("-requested_at", "-id")
    paginator = JobPagination()
    page = paginator.paginate_queryset(jobs, request)
    return paginator.get_paginated_response(JobListOutputSerializer(page, many=True).data)



@api_view(["GET"])
@permission_classes([IsAuthenticated])
def job_image_api(request, job_id):
    """
    [I4] 검사 이미지
    GET /inspections/api/jobs/{job_id}/image/

    - 공개 /media/ 주소 대신, 로그인 · 권한 확인을 거친 뒤에만 이미지를 돌려줌 (NDA)
    - 권한 규칙은 I3 와 똑같음 → job_get_visible 재사용
      (로그인 안 함 401 / 없는 번호 · 남의 기록 · 숨긴 기록 404, 관리자는 볼 수 있음)
    - 응답은 JSON 이 아니라 이미지 파일 그대로
      → <img src> 에는 토큰이 안 붙어서 401. 화면(history.js)은 api 로 blob 을 받아 canvas 에 그림
    """
    job = job_get_visible(request, job_id)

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


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def job_queue_api(request):
    """
    [I1 비동기 · 연습용] 검사 접수
    POST /inspections/api/jobs/queue/

    - 검사를 기다리지 않고 "접수 번호(job_id)"만 바로 돌려줌 → 202 Accepted
    - 실제 검사는 Celery Worker 가 따로 실행, 결과는 I3(GET /inspections/api/jobs/{job_id}/)로 확인
    - STEP 8 에서 POST /inspections/api/jobs/ 를 이 방식으로 바꾸고 이 주소는 지움
    """
    start = time.perf_counter()
    logger.info("event=request_received user_id=%s mode=queue", request.user.pk)

    serializer = InspectionRunInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        job = inspection_queue(request.user, serializer.validated_data["image"])
    except InspectionError as error:
        logger.warning(
            "event=response_sent job_id=%s status=%s duration_ms=%s",
            error.job.pk, error.status_code, to_elapsed_ms(start),
        )
        return Response({"detail": error.message, "job_id": error.job.pk}, status=error.status_code)

    logger.info(
        "event=response_sent job_id=%s status=202 duration_ms=%s",
        job.pk, to_elapsed_ms(start),
    )
    return Response({"job_id": job.pk, "status": job.status}, status=status.HTTP_202_ACCEPTED)