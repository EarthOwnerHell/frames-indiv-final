"""Пользовательская модель Django для сервиса доставки."""

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Модель пользователя с отображаемым именем."""

    name = models.CharField(
        max_length=150,
        verbose_name="Имя",
    )

    REQUIRED_FIELDS = ["email", "name"]

    class Meta:
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"

    def __str__(self) -> str:
        return self.name or self.username
