"""Django ORM-модели приложения курьеров."""

from django.db import models
from django.urls import reverse


class Courier(models.Model):
    """Курьер сервиса доставки."""

    class CourierType(models.TextChoices):
        FOOT = "пеший", "Пеший"
        AUTO = "авто", "Авто"

    name = models.CharField("Имя", max_length=120)
    type = models.CharField(
        "Тип",
        max_length=20,
        choices=CourierType.choices,
        default=CourierType.FOOT,
    )
    is_free = models.BooleanField("Свободен", default=True)

    class Meta:
        verbose_name = "Курьер"
        verbose_name_plural = "Курьеры"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.type})"

    def get_absolute_url(self) -> str:
        return reverse("couriers:courier_detail", kwargs={"courier_id": self.pk})
