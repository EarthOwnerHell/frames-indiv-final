"""Настройка административной панели для клиентов и заказов."""

from django.contrib import admin

from .models import Customer, Order


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "phone")
    search_fields = ("name", "phone")
    ordering = ("name",)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "customer",
        "courier",
        "goods_sum",
        "weight",
        "distance_km",
        "payment_is_online",
        "is_cancelled",
        "created_at",
    )
    list_filter = ("is_cancelled", "payment_is_online", "created_at")
    search_fields = ("customer__name", "courier__name")
    list_select_related = ("customer", "courier")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
