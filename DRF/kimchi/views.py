from django.http import HttpResponse
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import InspectionSerializer


def index(request):
    return HttpResponse("수정 예정")

class InspectionUploadAPIView(APIView):
    parser_classes = [MultiPartParser, FormParser]  # "이 API는 파일이 섞인 요청을 받는다"고 알려주는 설정

    def post(self, request):
        serializer = InspectionSerializer(data=request.data)

        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)