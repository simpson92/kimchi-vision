from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from inspections.serializers import InspectionRunInputSerializer
from inspections.services import InspectionError, ModelCompatibilityError
from safety.services import line_intake_blocked

from .models import CameraShot
from .serializers import ShotOutputSerializer
from .services import (
    MSG_SHOOT_FAILED,
    shot_claim,
    shot_create,
    shot_expire,
    shot_filter_visible,
    shot_finish,
    shot_queue_job,
)

MSG_LINE_STOPPED = "라인이 정지되어 검사를 접수하지 않습니다. 관리자 재가동 후 다시 시도하세요."


def shot_get_visible(request, shot_id):
    """없는 번호 · 남의 요청은 똑같이 404 (관리자는 모두 볼 수 있음)"""
    shot = shot_filter_visible(request.user).select_related("user").filter(pk=shot_id).first()
    if shot is None:
        raise NotFound("촬영 요청을 찾을 수 없습니다.")
    return shot


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def shot_create_api(request):
    """
    POST /camera/api/shots/ → 웹의 "카메라 촬영" 버튼
    - 촬영을 기다리지 않고 요청 번호만 바로 돌려줌 (202)
    - S4 라인 정지 중이면 409 (검사 접수 I1 과 같은 규칙)
    """
    if line_intake_blocked(request.user):
        return Response({"detail": MSG_LINE_STOPPED}, status=status.HTTP_409_CONFLICT)
    shot = shot_create(request.user)
    return Response(ShotOutputSerializer(shot).data, status=status.HTTP_202_ACCEPTED)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def shot_detail_api(request, shot_id):
    """GET /camera/api/shots/3/ → 촬영 상태 (화면이 1초마다 확인)"""
    shot_expire()
    return Response(ShotOutputSerializer(shot_get_visible(request, shot_id)).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def shot_claim_api(request):
    """POST /camera/api/shots/claim/ → 촬영 프로그램이 1초마다 물어봄 (찍을 것 없으면 204)"""
    shot = shot_claim(request.user)
    if shot is None:
        return Response(status=status.HTTP_204_NO_CONTENT)
    return Response(ShotOutputSerializer(shot).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def shot_photo_api(request, shot_id):
    """
    POST /camera/api/shots/3/photo/ → 촬영 프로그램이 찍은 사진을 보냄
    - 사진 검사(이미지 · 10MB)와 검사 접수는 웹 업로드(I1)와 같은 코드
    """
    shot = shot_get_visible(request, shot_id)

    serializer = InspectionRunInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    # 버튼을 누른 뒤 촬영하는 사이에 라인이 멈췄으면 접수하지 않음
    if line_intake_blocked(request.user):
        shot_finish(shot, CameraShot.Status.FAILED, MSG_LINE_STOPPED)
        return Response({"detail": MSG_LINE_STOPPED}, status=status.HTTP_409_CONFLICT)

    if not shot_finish(shot, CameraShot.Status.DONE):
        return Response({"detail": "촬영 중인 요청이 아닙니다."}, status=status.HTTP_409_CONFLICT)

    try:
        job = shot_queue_job(shot, serializer.validated_data["image"])
    except ModelCompatibilityError as error:
        return Response({"detail": str(error)}, status=status.HTTP_409_CONFLICT)
    except InspectionError as error:
        return Response({"detail": error.message, "job_id": error.job.pk}, status=error.status_code)

    return Response({"shot_id": shot.pk, "job_id": job.pk}, status=status.HTTP_202_ACCEPTED)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def shot_fail_api(request, shot_id):
    """POST /camera/api/shots/3/fail/ → 촬영 프로그램이 못 찍었다고 알림 (자세한 이유는 PC 화면에만)"""
    shot = shot_get_visible(request, shot_id)
    if not shot_finish(shot, CameraShot.Status.FAILED, MSG_SHOOT_FAILED):
        return Response({"detail": "촬영 중인 요청이 아닙니다."}, status=status.HTTP_409_CONFLICT)
    return Response(status=status.HTTP_204_NO_CONTENT)
