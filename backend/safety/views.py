from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response

from .serializers import LineOutputSerializer, PoseFrameInputSerializer
from .services import line_get, line_resume, pose_frame_handle


@api_view(["POST"])
def pose_frame_api(request):
    """
    [S4] POST /safety/api/pose/ → 관절 프레임 1장 받아서 판정
    - 지금은 재생 스크립트가 보냄 (나중엔 젯슨) · 로그인 필요 (기본 IsAuthenticated)
    - 응답 : 이 프레임 점수 · 쓰러짐 여부 · 라인 상태
    """
    serializer = PoseFrameInputSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    result = pose_frame_handle(data["device"], data["frame"])
    return Response({**result, "line": line_get().status})


@api_view(["GET"])
def line_status_api(request):
    """[S4] GET /safety/api/line/ → 라인 상태 (나중에 젯슨 · 라즈베리파이가 보고 멈춤)"""
    return Response(LineOutputSerializer(line_get()).data)


@api_view(["POST"])
@permission_classes([IsAdminUser])
def line_resume_api(request):
    """
    [S4] POST /safety/api/line/resume/ → 관리자 재가동
    - 관리자(is_staff)만 · 이미 가동 중이면 409
    - 응답 : 라인 상태 + 멈춰 있던 시간(ms)
    """
    downtime_ms = line_resume(request.user)
    if downtime_ms is None:
        return Response({"detail": "라인이 이미 가동 중입니다."}, status=status.HTTP_409_CONFLICT)
    return Response({**LineOutputSerializer(line_get()).data, "downtime_ms": downtime_ms})
