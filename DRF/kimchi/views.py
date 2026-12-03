from django.shortcuts import get_object_or_404, render
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.viewsets import ViewSet

from ai_gateway.services import run_inference

from .models import Inspection
from .serializers import InspectionSerializer


def index(request):
    return render(request, "kimchi/index.html")


class InspectionViewSet(ViewSet):
    parser_classes = [MultiPartParser, FormParser]

    def list(self, request):
        inspections = Inspection.objects.all().order_by("-id")
        serializer = InspectionSerializer(inspections, many=True)
        return Response(serializer.data)

    def retrieve(self, request, pk=None):
        inspection = get_object_or_404(Inspection, pk=pk)
        serializer = InspectionSerializer(inspection)
        return Response(serializer.data)

    def create(self, request):
        serializer = InspectionSerializer(data=request.data)

        if serializer.is_valid():
            user = request.user if request.user.is_authenticated else None
            serializer.save(user=user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def destroy(self, request, pk=None):
        inspection = get_object_or_404(Inspection, pk=pk)
        inspection.image.delete(save=False)
        inspection.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def inference(self, request, pk=None):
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