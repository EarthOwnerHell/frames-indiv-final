"""Представления главной страницы и проверки состояния сервиса."""

import sqlite3

from django.db.models import Count, Q
from django.http import HttpRequest, JsonResponse
from django.views.generic import TemplateView

from couriers.models import Courier
from db.database import fetch_one
from delivery.utils import DataMixin
from orders.models import Order


class HomePageView(DataMixin, TemplateView):
    """Главная страница: описание сервиса, сводка и последние заказы."""

    template_name = "homepage/index.html"
    title_page = "Главная – Сервис доставки"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        latest_orders = Order.objects.with_relations().order_by("-created_at")[:3]
        couriers_summary = Courier.objects.aggregate(
            couriers_count=Count("id"),
            free_count=Count("id", filter=Q(is_free=True)),
        )
        return self.get_mixin_context(
            context,
            latest_orders=latest_orders,
            couriers_summary=couriers_summary,
        )


def health(request: HttpRequest) -> JsonResponse:
    """Проверка состояния сервиса и доступности SQLite для мониторинга."""
    try:
        fetch_one("SELECT 1 AS ok")
    except sqlite3.Error as exc:
        return JsonResponse(
            {"status": "error", "database": str(exc)},
            status=503,
        )
    return JsonResponse({"status": "ok", "database": "ok"})
