"""Сериализаторы и валидаторы сущностей сервиса доставки."""

import math
import sqlite3

from orders.views import order_from_row

VALID_COURIER_TYPES = ("пеший курьер", "велокурьер", "автокурьер")


def serialize_customer(row: sqlite3.Row) -> dict:
    """Преобразовать строку таблицы customers в словарь для API."""
    return {
        "id": row["id"],
        "name": row["name"],
        "phone": row["phone"],
    }


def serialize_courier(row: sqlite3.Row) -> dict:
    """Преобразовать строку таблицы couriers в словарь для API."""
    return {
        "id": row["id"],
        "name": row["name"],
        "type": row["type"],
        "is_free": bool(row["is_free"]),
    }


def serialize_order_row(row: sqlite3.Row) -> dict:
    """Преобразовать строку JOIN-запроса заказа в словарь с расчётами."""
    order = order_from_row(row)
    courier_data = None
    if order.courier is not None:
        courier_data = {
            "id": order.courier.id,
            "name": order.courier.name,
            "type": order.courier.type,
            "is_free": order.courier.is_free,
        }
    return {
        "id": order.id,
        "tracking_number": order.tracking_number(),
        "status": order.status,
        "is_cancelled": order.is_cancelled,
        "customer": {
            "id": order.customer.id,
            "name": order.customer.name,
            "phone": order.customer.phone,
        },
        "courier": courier_data,
        "distance_km": order.distance_km,
        "weight": order.weight,
        "goods_sum": order.goods_sum,
        "delivery_cost": order.delivery_cost(),
        "total_to_pay": order.total_to_pay(),
        "zone": order.zone,
        "delivery_minutes": order.delivery_minutes(),
        "payment_is_online": order.payment_is_online,
        "created_at": order.created_at.isoformat(timespec="seconds"),
        "planned_delivery_at": (
            order.planned_delivery_at().isoformat(timespec="seconds")
        ),
    }


def parse_non_negative_float(value, field_name: str):
    """Проверить, что значение является конечным неотрицательным числом."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, f"Поле '{field_name}' должно быть числом"
    num = float(value)
    if not math.isfinite(num) or num < 0:
        return None, f"Поле '{field_name}' должно быть >= 0"
    return num, None


def validate_non_empty_str(value, field_name: str):
    """Проверить, что значение является непустой строкой."""
    if not isinstance(value, str) or not value.strip():
        return None, f"Поле '{field_name}' должно быть непустой строкой"
    return value.strip(), None
