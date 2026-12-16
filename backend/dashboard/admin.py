from django.contrib import admin

from .models import InspectionMart, LakehouseRaw


@admin.register(LakehouseRaw)
class LakehouseRawAdmin(admin.ModelAdmin):
    list_display = ("id", "inference", "device", "object_uri", "file_sha256", "ingested_at")
    list_filter = ("device",)


@admin.register(InspectionMart)
class InspectionMartAdmin(admin.ModelAdmin):
    list_display = ("date", "ok_count", "ng_count", "unknown_count", "total_count")
