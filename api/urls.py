"""Маршруты RESTful API v1 и документации OpenAPI/Swagger."""

from django.urls import path

from api.openapi import openapi_schema_view, swagger_ui_view
from api.views import (
    api_auth_token,
    courier_detail,
    couriers_collection,
    customer_detail,
    customers_collection,
    order_cancel,
    order_detail,
    order_status_action,
    orders_collection,
)

app_name = "api"

urlpatterns = [
    path("auth/token/", api_auth_token, name="auth_token"),
    path("customers/", customers_collection, name="customers_collection"),
    path(
        "customers/<int:customer_id>/",
        customer_detail,
        name="customer_detail",
    ),
    path("couriers/", couriers_collection, name="couriers_collection"),
    path(
        "couriers/<int:courier_id>/",
        courier_detail,
        name="courier_detail",
    ),
    path("orders/", orders_collection, name="orders_collection"),
    path("orders/<int:order_id>/", order_detail, name="order_detail"),
    path(
        "orders/<int:order_id>/cancel/",
        order_cancel,
        name="order_cancel",
    ),
    path(
        "orders/<int:order_id>/status/",
        order_status_action,
        name="order_status",
    ),
    path("openapi.json", openapi_schema_view, name="openapi_schema"),
    path("docs/", swagger_ui_view, name="swagger_ui"),
]
