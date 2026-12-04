from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response

from .serializers import DateRangeQuerySerializer
from .services import build_classes, build_daily, build_summary

@api_view(["GET"])
@permission_classes([IsAdminUser])
def summary_api(request):
    """
    [S1] 요약 숫자 카드
    GET /dashboard/api/summary/
    """
    query = DateRangeQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    q = query.validated_data

    return Response(build_summary(q["date_from"], q["date_to"]))


@api_view(["GET"])
@permission_classes([IsAdminUser])
def daily_api(request):
    """
    [S2] 일별 OK / NG
    GET /dashboard/api/daily/
    """
    query = DateRangeQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    q = query.validated_data

    return Response(build_daily(q["date_from"], q["date_to"]))


@api_view(["GET"])
@permission_classes([IsAdminUser])
def classes_api(request):
    """
    [S3] 클래스별 검출 수
    GET /dashboard/api/classes/
    """
    query = DateRangeQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    q = query.validated_data

    return Response(build_classes(q["date_from"], q["date_to"]))