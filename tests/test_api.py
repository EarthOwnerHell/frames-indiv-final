"""Автотесты RESTful API, безопасности, RBAC и OpenAPI (ПР11–ПР12)."""

import base64
import json
import os
from datetime import datetime

import django
import pytest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "delivery.settings")
django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.models import Group  # noqa: E402
from django.core.cache import cache  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.db import connections  # noqa: E402
from django.test import Client  # noqa: E402

import storage  # noqa: E402
from db import database, import_json  # noqa: E402
from models import Courier, Customer, Order  # noqa: E402


@pytest.fixture
def api_env(tmp_path, monkeypatch):
    """Изолированная БД приложения и БД пользователей Django."""
    cache.clear()
    auth_db = str(tmp_path / "auth.sqlite3")
    monkeypatch.setitem(settings.DATABASES["default"], "NAME", auth_db)
    connections["default"].close()
    call_command("migrate", verbosity=0)

    customer = Customer(1, "Анна Смирнова", "+7 900 111-22-33")
    busy_courier = Courier(2, "Марат", "велокурьер", is_free=False)
    free_foot = Courier(3, "Ольга", "пеший курьер", is_free=True)
    order = Order(
        10,
        customer,
        6.2,
        7.4,
        1490.0,
        True,
        datetime(2026, 9, 8, 19, 30),
        busy_courier,
    )

    for name in ("CUSTOMERS_FILE", "COURIERS_FILE", "ORDERS_FILE"):
        monkeypatch.setattr(storage, name, str(tmp_path / f"{name}.json"))
    storage.save_customers(storage.CUSTOMERS_FILE, [customer])
    storage.save_couriers(storage.COURIERS_FILE, [busy_courier, free_foot])
    storage.save_orders(storage.ORDERS_FILE, [order])

    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "test.sqlite"))
    import_json.main()

    user_model = get_user_model()
    op_group, _ = Group.objects.get_or_create(name="operator")
    cr_group, _ = Group.objects.get_or_create(name="courier")
    cu_group, _ = Group.objects.get_or_create(name="customer")

    operator = user_model.objects.create_user(
        "op1", password="secret-op-password"
    )
    operator.groups.add(op_group)

    courier_user = user_model.objects.create_user(
        "cr1", password="secret-cr-password"
    )
    courier_user.groups.add(cr_group)

    customer_user = user_model.objects.create_user(
        "cu1", password="secret-cu-password"
    )
    customer_user.groups.add(cu_group)

    return {
        "client": Client(),
        "operator": ("op1", "secret-op-password"),
        "courier": ("cr1", "secret-cr-password"),
        "customer": ("cu1", "secret-cu-password"),
    }


def _get_token(client: Client, creds: tuple[str, str]) -> str:
    """Получить Bearer-токен через /api/v1/auth/token/."""
    resp = client.post(
        "/api/v1/auth/token/",
        data=json.dumps({"username": creds[0], "password": creds[1]}),
        content_type="application/json",
    )
    assert resp.status_code == 200
    return resp.json()["token"]


def _auth_headers(token: str) -> dict:
    """Сформировать заголовок Authorization: Bearer."""
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def test_unauthenticated_access_rejected(api_env):
    """Запросы без аутентификации к защищённым эндпоинтам дают 401."""
    client = api_env["client"]
    for url in (
        "/api/v1/customers/",
        "/api/v1/couriers/",
        "/api/v1/orders/",
    ):
        resp = client.get(url)
        assert resp.status_code == 401
        assert resp["X-Content-Type-Options"] == "nosniff"
        assert resp["Cache-Control"] == "no-store"


def test_token_and_basic_auth_and_session(api_env):
    """Работают Bearer-токен, Basic Auth и сессионная аутентификация."""
    client = api_env["client"]
    token = _get_token(client, api_env["operator"])
    assert client.get(
        "/api/v1/customers/", **_auth_headers(token)
    ).status_code == 200

    raw = base64.b64encode(b"op1:secret-op-password").decode("ascii")
    assert client.get(
        "/api/v1/customers/",
        HTTP_AUTHORIZATION=f"Basic {raw}",
    ).status_code == 200

    assert client.login(username="cu1", password="secret-cu-password")
    assert client.get("/api/v1/orders/").status_code == 200


def test_rbac_permissions(api_env):
    """Ролевая модель ограничивает доступ к критическим операциям."""
    client = api_env["client"]
    cu_token = _get_token(client, api_env["customer"])
    cr_token = _get_token(client, api_env["courier"])
    op_token = _get_token(client, api_env["operator"])

    # Клиент не может создавать курьеров и удалять заказы
    assert (
        client.post(
            "/api/v1/couriers/",
            data=json.dumps({"name": "Игорь", "type": "пеший курьер"}),
            content_type="application/json",
            **_auth_headers(cu_token),
        ).status_code
        == 403
    )
    assert (
        client.delete(
            "/api/v1/orders/10/", **_auth_headers(cu_token)
        ).status_code
        == 403
    )

    # Курьер не может менять имя курьера, но может менять is_free
    assert (
        client.patch(
            "/api/v1/couriers/3/",
            data=json.dumps({"name": "Взлом"}),
            content_type="application/json",
            **_auth_headers(cr_token),
        ).status_code
        == 403
    )
    assert (
        client.patch(
            "/api/v1/couriers/3/",
            data=json.dumps({"is_free": False}),
            content_type="application/json",
            **_auth_headers(cr_token),
        ).status_code
        == 200
    )

    # Оператор может создать курьера
    resp = client.post(
        "/api/v1/couriers/",
        data=json.dumps({"name": "Игорь", "type": "автокурьер"}),
        content_type="application/json",
        **_auth_headers(op_token),
    )
    assert resp.status_code == 201
    assert resp.json()["type"] == "автокурьер"


def test_customers_crud_and_conflict(api_env):
    """Полный CRUD клиентов и защита от удаления при наличии заказов."""
    client = api_env["client"]
    op_token = _get_token(client, api_env["operator"])
    headers = _auth_headers(op_token)

    # Нельзя удалить клиента 1, у которого есть заказ 10
    assert client.delete("/api/v1/customers/1/", **headers).status_code == 409

    # Создание
    created = client.post(
        "/api/v1/customers/",
        data=json.dumps({"name": "Борис", "phone": "+7 999 000-00-00"}),
        content_type="application/json",
        **headers,
    )
    assert created.status_code == 201
    cid = created.json()["id"]

    # Частичное обновление
    patched = client.patch(
        f"/api/v1/customers/{cid}/",
        data=json.dumps({"phone": "+7 999 111-11-11"}),
        content_type="application/json",
        **headers,
    )
    assert patched.status_code == 200
    assert patched.json()["phone"] == "+7 999 111-11-11"

    # Удаление клиента без заказов
    del_resp = client.delete(f"/api/v1/customers/{cid}/", **headers)
    assert del_resp.status_code == 204
    get_resp = client.get(f"/api/v1/customers/{cid}/", **headers)
    assert get_resp.status_code == 404


def test_order_lifecycle_create_cancel_and_complete(api_env):
    """Создание заказа с автоподбором курьера, отмена и завершение."""
    client = api_env["client"]
    op_token = _get_token(client, api_env["operator"])
    cr_token = _get_token(client, api_env["courier"])

    # Создаём лёгкий заказ (2 кг -> пеший курьер #3 Ольга)
    created = client.post(
        "/api/v1/orders/",
        data=json.dumps({
            "customer_id": 1,
            "distance_km": 2.5,
            "weight": 2.0,
            "goods_sum": 800.0,
            "payment_is_online": True,
        }),
        content_type="application/json",
        **_auth_headers(op_token),
    )
    assert created.status_code == 201
    order_data = created.json()
    assert order_data["courier"]["id"] == 3
    assert order_data["delivery_cost"] == 149.0
    assert order_data["zone"] == "Центр"

    # Курьер #3 стал занят
    courier_resp = client.get(
        "/api/v1/couriers/3/", **_auth_headers(op_token)
    )
    assert courier_resp.json()["is_free"] is False

    # Курьер завершает доставку -> освобождается
    done = client.post(
        f"/api/v1/orders/{order_data['id']}/status/",
        data=json.dumps({"action": "complete"}),
        content_type="application/json",
        **_auth_headers(cr_token),
    )
    assert done.status_code == 200
    assert done.json()["delivery_state"] == "delivered"
    assert (
        client.get("/api/v1/couriers/3/", **_auth_headers(op_token)).json()[
            "is_free"
        ]
        is True
    )

    # Отмена заказа 10 освобождает курьера #2
    cancelled = client.post(
        "/api/v1/orders/10/cancel/",
        content_type="application/json",
        **_auth_headers(op_token),
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["is_cancelled"] is True
    assert (
        client.get("/api/v1/couriers/2/", **_auth_headers(op_token)).json()[
            "is_free"
        ]
        is True
    )
    # Повторная отмена -> 409
    assert (
        client.post(
            "/api/v1/orders/10/cancel/",
            content_type="application/json",
            **_auth_headers(op_token),
        ).status_code
        == 409
    )


def test_response_formats_json_csv_xml(api_env):
    """Поддержка форматов JSON, CSV и XML через ?format= и Accept."""
    client = api_env["client"]
    token = _get_token(client, api_env["operator"])
    headers = _auth_headers(token)

    csv_resp = client.get("/api/v1/couriers/?format=csv", **headers)
    assert csv_resp.status_code == 200
    assert csv_resp["Content-Type"].startswith("text/csv")
    assert "Ольга" in csv_resp.content.decode("utf-8")

    xml_resp = client.get(
        "/api/v1/customers/1/",
        HTTP_ACCEPT="application/xml",
        **headers,
    )
    assert xml_resp.status_code == 200
    assert xml_resp["Content-Type"].startswith("application/xml")
    assert "<name>Анна Смирнова</name>" in xml_resp.content.decode("utf-8")


def test_security_bad_json_payload_limit_and_rate_limit(api_env):
    """Защита от невалидного JSON, слишком большого тела и брутфорса."""
    client = api_env["client"]
    token = _get_token(client, api_env["operator"])
    headers = _auth_headers(token)

    bad_json = client.post(
        "/api/v1/customers/",
        data="{broken",
        content_type="application/json",
        **headers,
    )
    assert bad_json.status_code == 400
    assert bad_json.json()["code"] == "invalid_json"

    huge = client.post(
        "/api/v1/customers/",
        data="x" * (65 * 1024),
        content_type="application/json",
        **headers,
    )
    assert huge.status_code == 413

    # Проверяем rate-limit на /api/v1/auth/token/ (15 попыток/мин)
    for _ in range(15):
        client.post(
            "/api/v1/auth/token/",
            data=json.dumps({"username": "op1", "password": "wrong"}),
            content_type="application/json",
        )
    limited = client.post(
        "/api/v1/auth/token/",
        data=json.dumps({"username": "op1", "password": "wrong"}),
        content_type="application/json",
    )
    assert limited.status_code == 429


def test_openapi_and_swagger_ui(api_env):
    """Эндпоинты OpenAPI 3.0.3 и Swagger UI доступны."""
    client = api_env["client"]
    spec_resp = client.get("/api/v1/openapi.json")
    assert spec_resp.status_code == 200
    spec = spec_resp.json()
    assert spec["openapi"] == "3.0.3"
    assert "/orders/" in spec["paths"]
    assert "BearerAuth" in spec["components"]["securitySchemes"]

    docs_resp = client.get("/api/v1/docs/")
    assert docs_resp.status_code == 200
    assert "SwaggerUIBundle" in docs_resp.content.decode("utf-8")
