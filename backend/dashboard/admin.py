from django.contrib import admin

from inspections.admin import ReadOnlyAdminMixin

from .models import InspectionDefectMart, InspectionMart, LakehouseRaw


@admin.register(LakehouseRaw)
class LakehouseRawAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("id", "inference", "device", "object_uri", "file_sha256", "ingested_at")
    list_filter = ("device",)


@admin.register(InspectionMart)
class InspectionMartAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("date", "ok_count", "ng_count", "unknown_count", "total_count", "updated_at")


@admin.register(InspectionDefectMart)
class InspectionDefectMartAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("date", "class_id", "class_name", "detection_count", "inspection_count")
    list_filter = ("class_name",)
