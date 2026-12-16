from django.contrib import admin

from .models import AIModel, DetectionResult, Device, InferenceEvent, InspectionJob


class ReadOnlyAdminMixin:
    """
    [보기 전용] 검사 기록은 증거 데이터라 관리자 화면에서 추가 · 수정 · 삭제를 막음
    - 손으로 바꾸면 통계(마트)와 어긋남. 장치 · AI 모델만 관리자 화면에서 고침
    - 본인 기록 삭제는 검사 기록 삭제 API 로만 (마트도 같이 다시 계산)
    """

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "device_type", "is_connected", "last_seen_at")
    list_filter = ("device_type", "is_connected")


@admin.register(AIModel)
class AIModelAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "version", "imgsz", "conf_threshold", "is_active")
    list_filter = ("is_active",)


@admin.register(InspectionJob)
class InspectionJobAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("id", "user", "ai_model", "status", "img_path", "requested_at", "duration_ms", "is_hidden")
    list_filter = ("status", "ai_model", "is_hidden")


class DetectionResultInline(ReadOnlyAdminMixin, admin.TabularInline):
    """추론 결과 화면 아래에 검출 상세(박스)를 표로 같이 보여줌"""

    model = DetectionResult
    extra = 0


@admin.register(InferenceEvent)
class InferenceEventAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "id", "event_id", "job", "ai_model", "device", "decision",
        "detection_count", "confidence", "rule_version", "recorded_at",
    )
    list_filter = ("decision", "ai_model", "device", "rule_version")
    readonly_fields = ("event_id",)
    inlines = [DetectionResultInline]
