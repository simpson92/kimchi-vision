from django.contrib import admin

from .models import FallEvent, LineState


@admin.register(LineState)
class LineStateAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "status", "stopped_at", "stop_reason", "updated_at")


@admin.register(FallEvent)
class FallEventAdmin(admin.ModelAdmin):
    """쓰러짐 기록은 증거 데이터라 보기만 (재가동은 API 로)"""

    list_display = ("id", "line", "device", "score", "frame_no", "fallen_at", "stopped_at", "resumed_at", "resumed_by")
    list_filter = ("line", "device")

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
