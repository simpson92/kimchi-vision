from django.contrib import admin

from .models import CameraShot


@admin.register(CameraShot)
class CameraShotAdmin(admin.ModelAdmin):
    """촬영 요청은 보기만 (상태는 촬영 프로그램이 바꿈)"""

    list_display = ("id", "user", "status", "job", "requested_at", "claimed_at", "finished_at", "error_msg")
    list_filter = ("status",)

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False
