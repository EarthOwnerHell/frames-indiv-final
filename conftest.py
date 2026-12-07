"""Общие фикстуры pytest для тестирования проекта (ПР15)."""

from datetime import datetime

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from couriers.models import Courier
from orders.models import Customer, Order

User = get_user_model()


@pytest.fixture
def user(db):
    """Создаёт тестового пользователя."""
    return User.objects.create_user(
        username="test_user",
        email="test_user@example.com",
        password="test_password123",
        name="Тестовый пользователь",
    )


@pytest.fixture
def another_user(db):
    """Создаёт второго тестового пользователя для проверки прав доступа."""
    return User.objects.create_user(
        username="another_user",
        email="another_user@example.com",
        password="test_password123",
        name="Другой пользователь",
    )


@pytest.fixture
def authenticated_client(client, user):
    """Возвращает тестовый клиент с авторизованным пользователем."""
    client.force_login(user)
    return client


@pytest.fixture
def customer(db):
    """Создаёт тестового клиента."""
    return Customer.objects.create(
        name="Тестовый клиент",
        phone="+7 900 000-00-01",
    )


@pytest.fixture
def courier(db):
    """Создаёт свободного автокурьера."""
    return Courier.objects.create(
        name="Тестовый курьер",
        type=Courier.CourierType.AUTO,
        is_free=True,
    )


@pytest.fixture
def order(db, user, customer, courier):
    """Создаёт активный заказ, принадлежащий тестовому пользователю."""
    return Order.objects.create(
        customer=customer,
        user=user,
        courier=courier,
        distance_km=5.0,
        weight=3.0,
        goods_sum=1000.0,
        payment_is_online=True,
        created_at=timezone.make_aware(datetime(2026, 9, 10, 12, 0)),
    )
