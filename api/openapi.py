"""Спецификация OpenAPI 3.0.3 и Swagger UI для RESTful API (ПР12)."""

from django.http import HttpRequest, HttpResponse, JsonResponse

from api.auth import apply_security_headers


def build_openapi_spec(base_url: str = "/api/v1") -> dict:
    """Сформировать спецификацию OpenAPI 3.0.3 для сервиса доставки."""
    bearer_sec = [{"BearerAuth": []}, {"BasicAuth": []}]
    error_ref = {"$ref": "#/components/schemas/ErrorResponse"}
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "Сервис доставки заказов — RESTful API",
            "version": "1.0.0",
            "description": (
                "RESTful API монолитного веб-приложения доставки заказов. "
                "Поддерживаются форматы JSON, CSV (?format=csv) и XML "
                "(?format=xml), аутентификация Bearer/Basic/Session и "
                "ролевая модель (operator, courier, customer)."
            ),
        },
        "servers": [{"url": base_url}],
        "components": {
            "securitySchemes": {
                "BearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "SignedToken",
                },
                "BasicAuth": {"type": "http", "scheme": "basic"},
            },
            "schemas": {
                "ErrorResponse": {
                    "type": "object",
                    "properties": {
                        "error": {"type": "string"},
                        "code": {"type": "string"},
                    },
                },
                "Customer": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "name": {"type": "string"},
                        "phone": {"type": "string"},
                    },
                },
                "Courier": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "name": {"type": "string"},
                        "type": {
                            "type": "string",
                            "enum": [
                                "пеший курьер",
                                "велокурьер",
                                "автокурьер",
                            ],
                        },
                        "is_free": {"type": "boolean"},
                    },
                },
                "Order": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer"},
                        "tracking_number": {"type": "string"},
                        "status": {"type": "string"},
                        "is_cancelled": {"type": "boolean"},
                        "customer": {"$ref": "#/components/schemas/Customer"},
                        "courier": {"$ref": "#/components/schemas/Courier"},
                        "distance_km": {"type": "number"},
                        "weight": {"type": "number"},
                        "goods_sum": {"type": "number"},
                        "delivery_cost": {"type": "number"},
                        "total_to_pay": {"type": "number"},
                        "zone": {"type": "string"},
                        "delivery_minutes": {"type": "integer"},
                        "payment_is_online": {"type": "boolean"},
                        "created_at": {
                            "type": "string",
                            "format": "date-time",
                        },
                        "planned_delivery_at": {
                            "type": "string",
                            "format": "date-time",
                        },
                    },
                },
            },
        },
        "paths": {
            "/auth/token/": {
                "post": {
                    "summary": "Получить Bearer-токен по логину и паролю",
                    "tags": ["Auth"],
                    "responses": {
                        "200": {"description": "Токен успешно выпущен"},
                        "401": {
                            "description": "Неверные учётные данные",
                            "content": {
                                "application/json": {"schema": error_ref}
                            },
                        },
                        "429": {"description": "Превышен лимит запросов"},
                    },
                }
            },
            "/customers/": {
                "get": {
                    "summary": "Список клиентов",
                    "tags": ["Customers"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Список клиентов"}},
                },
                "post": {
                    "summary": "Создать клиента",
                    "tags": ["Customers"],
                    "security": bearer_sec,
                    "responses": {"201": {"description": "Клиент создан"}},
                },
            },
            "/customers/{customer_id}/": {
                "get": {
                    "summary": "Детали клиента",
                    "tags": ["Customers"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Данные клиента"}},
                },
                "put": {
                    "summary": "Полное обновление клиента",
                    "tags": ["Customers"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Клиент обновлён"}},
                },
                "patch": {
                    "summary": "Частичное обновление клиента",
                    "tags": ["Customers"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Клиент обновлён"}},
                },
                "delete": {
                    "summary": "Удалить клиента (только operator)",
                    "tags": ["Customers"],
                    "security": bearer_sec,
                    "responses": {"204": {"description": "Клиент удалён"}},
                },
            },
            "/couriers/": {
                "get": {
                    "summary": "Список курьеров (фильтр ?available=1&weight=)",
                    "tags": ["Couriers"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Список курьеров"}},
                },
                "post": {
                    "summary": "Добавить курьера (только operator)",
                    "tags": ["Couriers"],
                    "security": bearer_sec,
                    "responses": {"201": {"description": "Курьер создан"}},
                },
            },
            "/couriers/{courier_id}/": {
                "get": {
                    "summary": "Детали курьера",
                    "tags": ["Couriers"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Данные курьера"}},
                },
                "patch": {
                    "summary": "Обновить статус/данные курьера",
                    "tags": ["Couriers"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Курьер обновлён"}},
                },
                "delete": {
                    "summary": "Удалить курьера (только operator)",
                    "tags": ["Couriers"],
                    "security": bearer_sec,
                    "responses": {"204": {"description": "Курьер удалён"}},
                },
            },
            "/orders/": {
                "get": {
                    "summary": "Список заказов",
                    "tags": ["Orders"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Список заказов"}},
                },
                "post": {
                    "summary": "Создать заказ с автоподбором курьера",
                    "tags": ["Orders"],
                    "security": bearer_sec,
                    "responses": {"201": {"description": "Заказ создан"}},
                },
            },
            "/orders/{order_id}/": {
                "get": {
                    "summary": "Детали заказа",
                    "tags": ["Orders"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Данные заказа"}},
                },
                "patch": {
                    "summary": "Обновить заказ",
                    "tags": ["Orders"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Заказ обновлён"}},
                },
                "delete": {
                    "summary": "Удалить заказ (только operator)",
                    "tags": ["Orders"],
                    "security": bearer_sec,
                    "responses": {"204": {"description": "Заказ удалён"}},
                },
            },
            "/orders/{order_id}/cancel/": {
                "post": {
                    "summary": "Отменить заказ и освободить курьера",
                    "tags": ["Orders"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Заказ отменён"}},
                }
            },
            "/orders/{order_id}/status/": {
                "post": {
                    "summary": (
                        "Сменить статус заказа (complete/cancel/assign)"
                    ),
                    "tags": ["Orders"],
                    "security": bearer_sec,
                    "responses": {"200": {"description": "Статус обновлён"}},
                }
            },
        },
    }


def openapi_schema_view(request: HttpRequest) -> HttpResponse:
    """Вернуть OpenAPI 3.0.3 спецификацию в формате JSON."""
    spec = build_openapi_spec()
    resp = JsonResponse(
        spec,
        json_dumps_params={"ensure_ascii": False, "indent": 2},
    )
    return apply_security_headers(resp)


def swagger_ui_view(request: HttpRequest) -> HttpResponse:
    """Отобразить интерактивную документацию Swagger UI."""
    html = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <title>Delivery API — Swagger UI</title>
  <link rel="stylesheet"
        href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css">
</head>
<body>
  <div id="swagger-ui"></div>
  <noscript>
    <p>
      OpenAPI-спецификация:
      <a href="/api/v1/openapi.json">openapi.json</a>
    </p>
  </noscript>
  <script
    src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js">
  </script>
  <script>
    window.onload = function() {
      if (window.SwaggerUIBundle) {
        SwaggerUIBundle({
          url: '/api/v1/openapi.json',
          dom_id: '#swagger-ui'
        });
      }
    };
  </script>
</body>
</html>
"""
    resp = HttpResponse(html, content_type="text/html; charset=utf-8")
    resp["X-Content-Type-Options"] = "nosniff"
    return resp
