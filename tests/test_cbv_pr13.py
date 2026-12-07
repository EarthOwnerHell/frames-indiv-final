"""Тесты классовых представлений (CBV), пагинации и форм ПР13."""

from datetime import datetime, timedelta

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connections
from django.test import Client
from django.utils import timezone

from couriers.models import Courier
from couriers.views import CourierDetailView, CourierListView
from delivery.utils import DataMixin
from homepage.views import HomePageView
from orders.models import Customer, Order
from orders.views import (
    OrderCreateView,
    OrderDetailView,
    OrderListView,
    OrderUpdateView,
)


@pytest.fixture
def orm_client(db):
    """Клиент Django с изолированной тестовой БД для ORM-тестов."""
    user_model = get_user_model()
    user = user_model.objects.create_user(
        username="pr13_user",
        email="pr13@example.com",
        password="test_password123",
        name="Тестовый пользователь ПР13",
    )
    customer = Customer.objects.create(
        id=1, name="Иван Петров", phone="+7 900 111-22-33"
    )
    courier = Courier.objects.create(
        id=2, name="Марат", type=Courier.CourierType.AUTO, is_free=False
    )
    Order.objects.create(
        id=10,
        customer=customer,
        user=user,
        courier=courier,
        distance_km=6.2,
        weight=7.4,
        goods_sum=1490.0,
        payment_is_online=True,
        created_at=timezone.make_aware(datetime(2026, 9, 8, 19, 30)),
    )
    Order.objects.create(
        id=11,
        customer=customer,
        user=user,
        courier=None,
        distance_km=2.0,
        weight=1.0,
        goods_sum=300.0,
        payment_is_online=False,
        created_at=timezone.make_aware(datetime(2026, 9, 9, 10, 0)),
    )

    client = Client()
    client.force_login(user)
    return client


def test_cbv_classes_inherit_datamixin():
    assert issubclass(HomePageView, DataMixin)
    assert issubclass(OrderListView, DataMixin)
    assert issubclass(OrderDetailView, DataMixin)
    assert issubclass(OrderCreateView, DataMixin)
    assert issubclass(OrderUpdateView, DataMixin)
    assert issubclass(CourierListView, DataMixin)
    assert issubclass(CourierDetailView, DataMixin)


def test_order_list_pagination_and_filter(orm_client):
    customer = Customer.objects.get(pk=1)
    user = get_user_model().objects.get(username="pr13_user")
    base_dt = timezone.make_aware(datetime(2026, 9, 10, 12, 0))
    for i in range(6):
        Order.objects.create(
            customer=customer,
            user=user,
            distance_km=2.0,
            weight=1.5,
            goods_sum=500.0 + i,
            payment_is_online=True,
            created_at=base_dt + timedelta(minutes=i),
        )

    page1 = orm_client.get("/orders/")
    assert page1.status_code == 200
    assert page1.context["is_paginated"] is True
    assert len(page1.context["orders"]) == 5

    page2 = orm_client.get("/orders/", {"page": 2})
    assert page2.status_code == 200
    assert len(page2.context["orders"]) == 3

    filtered = orm_client.get("/orders/", {"status": "waiting"})
    assert filtered.status_code == 200
    assert filtered.context["page_obj"].paginator.count == 7


def test_order_create_view_get_and_post(orm_client):
    get_resp = orm_client.get("/orders/create/")
    assert get_resp.status_code == 200
    assert "Новый заказ" in get_resp.content.decode()

    free_auto = Courier.objects.create(
        name="Дмитрий", type=Courier.CourierType.AUTO, is_free=True
    )
    post_resp = orm_client.post(
        "/orders/create/",
        {
            "customer": 1,
            "courier": free_auto.pk,
            "distance_km": 4.5,
            "weight": 8.0,
            "goods_sum": 1200.0,
            "payment_is_online": True,
        },
    )
    assert post_resp.status_code == 302
    assert post_resp.url == "/orders/"
    assert Order.objects.filter(courier=free_auto, goods_sum=1200.0).exists()


def test_order_create_view_rejects_busy_courier_and_heavy_foot(orm_client):
    resp_busy = orm_client.post(
        "/orders/create/",
        {
            "customer": 1,
            "courier": 2,
            "distance_km": 3.0,
            "weight": 2.0,
            "goods_sum": 800.0,
        },
    )
    assert resp_busy.status_code == 200
    assert "уже занят другим активным заказом" in resp_busy.content.decode()

    foot_courier = Courier.objects.create(
        name="Артём", type=Courier.CourierType.FOOT, is_free=True
    )
    resp_heavy = orm_client.post(
        "/orders/create/",
        {
            "customer": 1,
            "courier": foot_courier.pk,
            "distance_km": 2.0,
            "weight": 7.5,
            "goods_sum": 900.0,
        },
    )
    assert resp_heavy.status_code == 200
    assert "тяжелее 5 кг" in resp_heavy.content.decode()


def test_order_update_view_excludes_self_on_courier_check(orm_client):
    resp = orm_client.post(
        "/orders/10/edit/",
        {
            "customer": 1,
            "courier": 2,
            "distance_km": 6.5,
            "weight": 7.4,
            "goods_sum": 1600.0,
            "payment_is_online": True,
        },
    )
    assert resp.status_code == 302
    assert resp.url == "/orders/"
    updated = Order.objects.get(pk=10)
    assert updated.goods_sum == 1600.0
    assert updated.distance_km == 6.5
