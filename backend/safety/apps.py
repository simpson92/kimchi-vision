from django.apps import AppConfig


class SafetyConfig(AppConfig):
    name = 'safety'

    def ready(self):
        """[모니터링 S4] 라인 가동 여부 지표를 Django /metrics 에 등록 (한 번만)"""
        from prometheus_client import REGISTRY

        from .metrics import LineRunningCollector

        if not getattr(SafetyConfig, "_collector_registered", False):
            REGISTRY.register(LineRunningCollector())
            SafetyConfig._collector_registered = True
