from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import LineOutputSerializer, PoseFrameInputSerializer
from .services import line_get, pose_frame_handle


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