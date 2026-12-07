import sqlite3
from datetime import datetime

from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Avg, Case, CharField, Count, F, FloatField, Q, Sum, Value, When
from django.db.models.functions import Coalesce, Round
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from couriers.models import Courier
from delivery.utils import DataMixin
from models import Courier as DomainCourier, Customer as DomainCustomer, Order as DomainOrder

from .forms import OrderFilterForm, OrderForm
from .models import Customer, Order

# Минимальное число активных заказов, начиная с которого клиент
# считается постоянным (строго больше этого значения)
REGULAR_CUSTOMER_MIN_ORDERS = 1


def order_from_row(row: sqlite3.Row) -> DomainOrder:
    """Собрать объект Order со связанными Customer и Courier из строки SQLite."""
    customer = DomainCustomer(
        row["customer_id"], row["customer_name"], row["customer_phone"]
    )
    courier = None
    if row["courier_id"] is not None:
        courier = DomainCourier(
            row["courier_id"],
            row["courier_name"],
            row["courier_type"],
            is_free=bool(row["courier_is_free"]),
        )
    order = DomainOrder(
        order_id=row["id"],
        customer=customer,
        distance_km=row["distance_km"],
        weight=row["weight"],
        goods_sum=row["goods_sum"],
        payment_is_online=bool(row["payment_is_online"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        courier=courier,
    )
    order.is_cancelled = bool(row["is_cancelled"])
    return order


class OrderListView(LoginRequiredMixin, DataMixin, ListView):
    """Страница /orders/: список заказов с фильтрацией и пагинацией."""

    model = Order
    template_name = "orders/order_list.html"
    context_object_name = "orders"
    title_page = "Заказы – Сервис доставки"
    allow_empty = True

    def get_queryset(self):
        queryset = (
            Order.objects.with_relations()
            .filter(user=self.request.user)
            .order_by("-created_at")
        )
        self.filter_form = OrderFilterForm(self.request.GET or None)
        if self.filter_form.is_valid():
            q = self.filter_form.cleaned_data.get("q", "").strip()
            status = self.filter_form.cleaned_data.get("status", "")
            if q:
                queryset = queryset.filter(
                    Q(customer__name__icontains=q)
                    | Q(courier__name__icontains=q)
                )
            if status == "waiting":
                queryset = queryset.filter(
                    is_cancelled=False, courier__isnull=True
                )
            elif status == "assigned":
                queryset = queryset.filter(
                    is_cancelled=False, courier__isnull=False
                )
            elif status == "cancelled":
                queryset = queryset.filter(is_cancelled=True)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        return self.get_mixin_context(
            context,
            filter_form=self.filter_form,
        )


class OrderDetailView(LoginRequiredMixin, DataMixin, DetailView):
    """Страница /orders/<id>/: карточка заказа или 404."""

    model = Order
    template_name = "orders/order_detail.html"
    context_object_name = "order"
    pk_url_kwarg = "order_id"

    def get_queryset(self):
        return Order.objects.with_relations().filter(user=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        return self.get_mixin_context(
            context,
            title=f"Заказ #{self.object.pk} – Сервис доставки",
            payment_method=self.object.payment_method,
        )


class _OrderCourierValidationMixin:
    """Общая проверка назначения курьера для CreateView и UpdateView."""

    def _validate_courier_assignment(self, form, exclude_pk=None):
        courier = form.cleaned_data.get("courier")
        weight = form.cleaned_data["weight"]
        is_cancelled = form.cleaned_data.get("is_cancelled", False)
        if courier is None or is_cancelled:
            return True

        if courier.type == Courier.CourierType.FOOT and weight > 5.0:
            form.add_error(
                "courier",
                "Пеший курьер не может доставлять заказы тяжелее 5 кг.",
            )
            return False

        conflict_qs = Order.objects.active().filter(courier=courier)
        if exclude_pk is not None:
            conflict_qs = conflict_qs.exclude(pk=exclude_pk)
        if conflict_qs.exists():
            form.add_error(
                "courier",
                "Этот курьер уже занят другим активным заказом.",
            )
            return False
        return True


class OrderCreateView(
    LoginRequiredMixin, _OrderCourierValidationMixin, DataMixin, CreateView
):
    """Создание нового заказа с помощью CreateView."""

    model = Order
    form_class = OrderForm
    template_name = "orders/order_form.html"
    success_url = reverse_lazy("orders:orders")
    title_page = "Новый заказ – Сервис доставки"

    def form_valid(self, form):
        if not self._validate_courier_assignment(form):
            return self.form_invalid(form)
        form.instance.user = self.request.user
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        return self.get_mixin_context(context, is_edit=False)


class OrderUpdateView(
    LoginRequiredMixin, _OrderCourierValidationMixin, DataMixin, UpdateView
):
    """Редактирование заказа с помощью UpdateView."""

    model = Order
    form_class = OrderForm
    template_name = "orders/order_form.html"
    pk_url_kwarg = "order_id"
    success_url = reverse_lazy("orders:orders")

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user)

    def form_valid(self, form):
        if not self._validate_courier_assignment(
            form, exclude_pk=self.object.pk
        ):
            return self.form_invalid(form)
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        return self.get_mixin_context(
            context,
            title=f"Редактирование заказа #{self.object.pk} – Сервис доставки",
            is_edit=True,
        )


class OrderStatisticsView(DataMixin, TemplateView):
    """Страница /orders/statistics/: сводные показатели по заказам."""

    template_name = "orders/statistics.html"
    title_page = "Статистика заказов – Сервис доставки"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        summary_raw = Order.objects.active().aggregate(
            orders_count=Count("id"),
            goods_total=Coalesce(Sum("goods_sum"), Value(0.0), output_field=FloatField()),
            goods_avg=Coalesce(Avg("goods_sum"), Value(0.0), output_field=FloatField()),
        )
        summary = {
            "orders_count": summary_raw["orders_count"],
            "goods_total": round(summary_raw["goods_total"], 2),
            "goods_avg": round(summary_raw["goods_avg"], 2),
        }

        by_status = list(
            Order.objects.annotate(
                status_label=Case(
                    When(is_cancelled=True, then=Value("отменён")),
                    When(courier__isnull=True, then=Value("ожидает курьера")),
                    default=Value("передан курьеру"),
                    output_field=CharField(),
                )
            )
            .values(status=F("status_label"))
            .annotate(orders_count=Count("id"))
            .order_by("-orders_count")
        )

        by_courier = list(
            Courier.objects.annotate(
                orders_count=Count("orders"),
                active_count=Count(
                    "orders", filter=Q(orders__is_cancelled=False)
                ),
            )
            .values("id", "name", "type", "orders_count", "active_count")
            .order_by("-orders_count", "name")
        )

        by_customer = list(
            Customer.objects.annotate(
                orders_count=Count(
                    "orders", filter=Q(orders__is_cancelled=False)
                ),
                goods_total=Round(
                    Coalesce(
                        Sum(
                            "orders__goods_sum",
                            filter=Q(orders__is_cancelled=False),
                        ),
                        Value(0.0),
                        output_field=FloatField(),
                    ),
                    2,
                ),
            )
            .values(
                "orders_count",
                "goods_total",
                customer_name=F("name"),
            )
            .order_by("-goods_total")
        )

        regular_customers = list(
            Customer.objects.annotate(
                orders_count=Count(
                    "orders", filter=Q(orders__is_cancelled=False)
                )
            )
            .filter(orders_count__gt=REGULAR_CUSTOMER_MIN_ORDERS)
            .values("orders_count", customer_name=F("name"))
            .order_by("-orders_count")
        )

        waiting_orders = list(
            Order.objects.waiting()
            .with_relations()
            .order_by("created_at")
        )

        return self.get_mixin_context(
            context,
            summary=summary,
            by_status=by_status,
            by_courier=by_courier,
            by_customer=by_customer,
            regular_customers=regular_customers,
            regular_min_orders=REGULAR_CUSTOMER_MIN_ORDERS,
            waiting_orders=waiting_orders,
        )
