"""Настройка административной панели для курьеров."""

from django.contrib import admin

from .models import Courier


@admin.register(Courier)
class CourierAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "type", "is_free")
    list_filter = ("type", "is_free")
    search_fields = ("name",)
    list_editable = ("is_free",)
    ordering = ("name",)
