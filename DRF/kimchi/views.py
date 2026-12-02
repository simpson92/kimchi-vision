from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import InspectionSerializer
from django.shortcuts import get_object_or_404, render
from ai_gateway.services import run_inference
from .models import Inspection


def index(request):
    return render(request, "kimchi/index.html")

class InspectionUploadAPIView(APIView):
    parser_classes = [MultiPartParser, FormParser]  # "이 API는 파일이 섞인 요청을 받는다"고 알려주는 설정

    def post(self, request):
        serializer = InspectionSerializer(data=request.data)

        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class InspectionInferenceAPIView(APIView):
    def post(self, request, pk):
        inspection = get_object_or_404(Inspection, pk=pk)

        try:
            result = run_inference(inspection.image.path)
        except Exception as error:
            inspection.status = "failed"
            inspection.save()
            return Response({"detail": str(error)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        inspection.has_foreign_object = result["has_foreign_object"]
        inspection.detections = result["detections"]
        inspection.status = "done"
        inspection.save()

        serializer = InspectionSerializer(inspection)
        return Response(serializer.data, status=status.HTTP_200_OK)