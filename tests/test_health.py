import os

import django
import pytest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "delivery.settings")
django.setup()

from django.test import Client  # noqa: E402

from db import database, import_json  # noqa: E402
import storage  # noqa: E402
from models import Courier, Customer  # noqa: E402


@pytest.fixture
def health_client(tmp_path, monkeypatch):
    """Клиент Django с изолированной SQLite-базой для проверки /health/."""
    monkeypatch.setattr(storage, "CUSTOMERS_FILE", str(tmp_path / "c.json"))
    monkeypatch.setattr(storage, "COURIERS_FILE", str(tmp_path / "cr.json"))
    monkeypatch.setattr(storage, "ORDERS_FILE", str(tmp_path / "o.json"))
    storage.save_customers(
        storage.CUSTOMERS_FILE, [Customer(1, "Тест", "+7000")]
    )
    storage.save_couriers(
        storage.COURIERS_FILE, [Courier(1, "Курьер", "пеший курьер")]
    )
    storage.save_orders(storage.ORDERS_FILE, [])

    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "health.sqlite"))
    import_json.main()
    return Client()


def test_health_ok(health_client):
    """Эндпоинт /health/ возвращает 200 и статус ok при рабочей БД."""
    response = health_client.get("/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_db_error(monkeypatch):
    """При недоступной БД /health/ возвращает 503."""
    def broken_fetch_one(_sql):
        raise database.sqlite3.OperationalError("database is locked")

    monkeypatch.setattr("homepage.views.fetch_one", broken_fetch_one)
    response = Client().get("/health/")
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "error"
    assert "database" in data
