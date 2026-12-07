"""Настройка административной панели для пользовательской модели."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    """Отображение пользователей в админке Django."""

    list_display = (
        "id",
        "username",
        "name",
        "email",
        "is_staff",
        "is_active",
    )
    list_display_links = ("id", "name")
    search_fields = ("username", "name", "email")
    ordering = ("name",)
    list_per_page = 20

    fieldsets = UserAdmin.fieldsets + (
        (
            "Дополнительная информация",
            {"fields": ("name",)},
        ),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            "Дополнительная информация",
            {"fields": ("name", "email")},
        ),
    )
