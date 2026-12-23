from django.http import JsonResponse


def health_api(request):
    """
    GET /health/
    - Django 가 요청을 받을 수 있는지만 확인 (Kubernetes readiness · start_k8s.sh)
    - 로그인 없이 열림. DB · Redis · AI 서버는 확인하지 않음 (각 서비스가 따로 확인)
    """
    return JsonResponse({"status": "ok"})
