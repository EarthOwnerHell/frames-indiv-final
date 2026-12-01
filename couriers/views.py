"""Классовые представления приложения курьеров."""

import math

from django.views.generic import DetailView, ListView, TemplateView

from delivery.utils import DataMixin
from models.couriers import courier_type

from .models import Courier


class CourierListView(DataMixin, ListView):
    """Страница /couriers/: список курьеров с пагинацией."""

    model = Courier
    template_name = "couriers/courier_list.html"
    context_object_name = "couriers"
    title_page = "Курьеры – Сервис доставки"
    allow_empty = True


class CourierDetailView(DataMixin, DetailView):
    """Страница /couriers/<id>/: карточка курьера и его заказы или 404."""

    model = Courier
    template_name = "couriers/courier_detail.html"
    context_object_name = "courier"
    pk_url_kwarg = "courier_id"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        courier_orders = (
            self.object.orders.select_related("customer").order_by("-created_at")
        )
        return self.get_mixin_context(
            context,
            title=f"{self.object.name} – Сервис доставки",
            courier_orders=courier_orders,
        )


class AvailableCouriersView(DataMixin, TemplateView):
    """Страница /couriers/available/: подбор свободного курьера по весу."""

    template_name = "couriers/available.html"
    title_page = "Подбор курьера – Сервис доставки"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        weight_text = self.request.GET.get("weight", "").strip().replace(",", ".")
        weight = None
        needed_type = None
        error = None
        couriers_list = []
        if weight_text:
            try:
                weight = float(weight_text)
            except ValueError:
                error = "Вес должен быть числом, например 7.5"
            else:
                if not math.isfinite(weight) or weight < 0:
                    error = "Вес должен быть неотрицательным числом"
                    weight = None
        if weight is not None:
            needed_type = courier_type(weight)
            couriers_list = list(
                Courier.objects.filter(
                    type=needed_type,
                    is_free=True,
                ).order_by("name")
            )
        return self.get_mixin_context(
            context,
            weight_text=weight_text,
            weight=weight,
            needed_type=needed_type,
            error=error,
            couriers=couriers_list,
        )
