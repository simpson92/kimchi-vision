from django.contrib import admin

from .models import AIModel, DetectionResult, Device, InferenceEvent, InspectionJob


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "device_type", "is_connected", "last_seen_at")
    list_filter = ("device_type", "is_connected")


@admin.register(AIModel)
class AIModelAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "version", "imgsz", "conf_threshold", "is_active")
    list_filter = ("is_active",)


@admin.register(InspectionJob)
class InspectionJobAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "ai_model", "status", "img_path", "requested_at", "duration_ms", "is_hidden")
    list_filter = ("status", "ai_model", "is_hidden")


class DetectionResultInline(admin.TabularInline):
    """추론 결과 화면 아래에 검출 상세(박스)를 표로 같이 보여줌"""

    model = DetectionResult
    extra = 0


@admin.register(InferenceEvent)
class InferenceEventAdmin(admin.ModelAdmin):
    list_display = (
        "id", "event_id", "job", "ai_model", "device", "decision",
        "detection_count", "confidence", "rule_version", "recorded_at",
    )
    list_filter = ("decision", "ai_model", "device", "rule_version")
    readonly_fields = ("event_id",)
    inlines = [DetectionResultInline]
