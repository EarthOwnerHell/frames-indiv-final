"""Django ORM-модели приложения заказов."""

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from couriers.models import Courier
from models.orders import (
    PREP_MINUTES,
    delivery_zone,
    is_free_delivery,
    payment_method_name,
    weight_surcharge,
    zone_base_price,
    zone_travel_minutes,
)


class Customer(models.Model):
    """Клиент сервиса доставки."""

    name = models.CharField("Имя", max_length=120)
    phone = models.CharField("Телефон", max_length=40)

    class Meta:
        verbose_name = "Клиент"
        verbose_name_plural = "Клиенты"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.phone})"


class OrderQuerySet(models.QuerySet):
    """Набор запросов для фильтрации и оптимизации выборки заказов."""

    def active(self):
        return self.filter(is_cancelled=False)

    def waiting(self):
        return self.filter(is_cancelled=False, courier__isnull=True)

    def with_relations(self):
        return self.select_related("customer", "courier")


class Order(models.Model):
    """Заказ на доставку."""

    customer = models.ForeignKey(
        Customer,
        on_delete=models.PROTECT,
        related_name="orders",
        verbose_name="Клиент",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="orders",
        verbose_name="Пользователь",
    )
    courier = models.ForeignKey(
        Courier,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
        verbose_name="Курьер",
    )
    distance_km = models.FloatField("Расстояние, км")
    weight = models.FloatField("Вес, кг")
    goods_sum = models.FloatField("Сумма товаров, руб.")
    payment_is_online = models.BooleanField("Онлайн-оплата", default=True)
    created_at = models.DateTimeField("Создан", default=timezone.now)
    is_cancelled = models.BooleanField("Отменён", default=False)

    objects = OrderQuerySet.as_manager()

    class Meta:
        verbose_name = "Заказ"
        verbose_name_plural = "Заказы"
        ordering = ["-created_at"]
        permissions = [
            ("cancel_order", "Может отменять любые заказы"),
        ]

    def __str__(self) -> str:
        return f"Заказ #{self.pk} ({self.customer.name})"

    def get_absolute_url(self) -> str:
        return reverse("orders:order_detail", kwargs={"order_id": self.pk})

    @property
    def status(self) -> str:
        if self.is_cancelled:
            return "отменён"
        if self.courier_id is None:
            return "ожидает курьера"
        return "передан курьеру"

    @property
    def created_at_display(self) -> str:
        dt = self.created_at
        if timezone.is_aware(dt):
            dt = timezone.localtime(dt)
        return dt.strftime("%d.%m.%Y %H:%M")

    @property
    def customer_name(self) -> str:
        return self.customer.name

    @property
    def courier_name(self) -> str | None:
        return self.courier.name if self.courier else None

    @property
    def tracking_number(self) -> str:
        return f"DLV-{self.created_at:%Y%m%d}-{self.pk}"

    @property
    def zone(self) -> str:
        return delivery_zone(self.distance_km)

    @property
    def delivery_cost(self) -> float:
        if is_free_delivery(self.goods_sum):
            return 0.0
        return zone_base_price(self.distance_km) + weight_surcharge(self.weight)

    @property
    def total_to_pay(self) -> float:
        return round(self.goods_sum + self.delivery_cost, 2)

    @property
    def planned_delivery_at(self):
        return self.created_at + timedelta(
            minutes=PREP_MINUTES + zone_travel_minutes(self.distance_km)
        )

    @property
    def payment_method(self) -> str:
        return payment_method_name(self.payment_is_online)
