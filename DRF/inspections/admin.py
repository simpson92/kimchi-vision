from django.contrib import admin

from .models import AIModel, DetectionBox, Device, InferenceAttempt, InferenceResult


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "name", "type", "created_at")


@admin.register(AIModel)
class AIModelAdmin(admin.ModelAdmin):
    list_display = ("id", "model_key", "name", "imgsz", "conf", "created_at")


@admin.register(InferenceAttempt)
class InferenceAttemptAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "device", "ai_model", "file_name", "status", "requested_at")
    list_filter = ("status", "device", "ai_model")


class DetectionBoxInline(admin.TabularInline):
    model = DetectionBox
    extra = 0


@admin.register(InferenceResult)
class InferenceResultAdmin(admin.ModelAdmin):
    list_display = ("id", "attempt", "decision", "confidence", "box_count", "inference_ms")
    list_filter = ("decision",)
    inlines = [DetectionBoxInline]