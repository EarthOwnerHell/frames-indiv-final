"""RESTful API представления для ресурсов сервиса доставки (ПР11–ПР12)."""

from datetime import datetime

from django.contrib.auth import authenticate
from django.http import HttpRequest, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from api.auth import (
    ROLE_COURIER,
    ROLE_CUSTOMER,
    ROLE_OPERATOR,
    TOKEN_MAX_AGE_SECONDS,
    apply_security_headers,
    check_rate_limit,
    error_response,
    get_user_role,
    issue_token,
    require_auth,
)
from api.renderers import parse_json_body, render_response
from api.serializers import (
    VALID_COURIER_TYPES,
    parse_non_negative_float,
    serialize_courier,
    serialize_customer,
    serialize_order_row,
    validate_non_empty_str,
)
from db.database import execute_write, fetch_all, fetch_one
from models.couriers import courier_type

_ORDER_SELECT_SQL = """
    SELECT
        o.id, o.customer_id, o.courier_id, o.distance_km, o.weight,
        o.goods_sum, o.payment_is_online, o.created_at, o.is_cancelled,
        c.name AS customer_name, c.phone AS customer_phone,
        cr.name AS courier_name, cr.type AS courier_type,
        cr.is_free AS courier_is_free
    FROM orders o
    JOIN customers c ON o.customer_id = c.id
    LEFT JOIN couriers cr ON o.courier_id = cr.id
"""

ALL_ROLES = (ROLE_OPERATOR, ROLE_COURIER, ROLE_CUSTOMER)
WRITE_ROLES = (ROLE_OPERATOR, ROLE_CUSTOMER)


def _client_ip(request: HttpRequest) -> str:
    """Получить IP-адрес клиента с учётом reverse-proxy."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _fetch_order_row(order_id: int):
    """Загрузить заказ с данными клиента и курьера по ID."""
    return fetch_one(f"{_ORDER_SELECT_SQL} WHERE o.id = ?", (order_id,))


def _method_not_allowed() -> HttpResponse:
    """Вернуть 405 Method Not Allowed в едином формате API."""
    return error_response(
        "HTTP-метод не поддерживается для данного ресурса",
        "method_not_allowed",
        405,
    )


def _no_content() -> HttpResponse:
    """Вернуть 204 No Content с защитными заголовками."""
    return apply_security_headers(HttpResponse(status=204))


def _check_write_rate_limit(request: HttpRequest, user) -> HttpResponse | None:
    """Ограничить частоту изменяющих API-запросов."""
    key = f"write:{user.id}:{_client_ip(request)}"
    if not check_rate_limit(key, limit=60, window_seconds=60):
        return error_response(
            "Превышен лимит запросов, повторите позже",
            "rate_limited",
            429,
        )
    return None


@csrf_exempt
@require_http_methods(["POST"])
def api_auth_token(request: HttpRequest) -> HttpResponse:
    """POST /api/v1/auth/token/ — выдача подписанного Bearer-токена."""
    ip = _client_ip(request)
    if not check_rate_limit(f"token:{ip}", limit=15, window_seconds=60):
        return error_response(
            "Слишком много попыток входа, повторите позже",
            "rate_limited",
            429,
        )
    data, err = parse_json_body(request)
    if err is not None:
        return err
    username = data.get("username")
    password = data.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return error_response(
            "Необходимо передать строковые поля username и password",
            "validation_error",
            400,
        )
    user = authenticate(username=username, password=password)
    if user is None or not user.is_active:
        return error_response(
            "Неверное имя пользователя или пароль",
            "invalid_credentials",
            401,
        )
    return render_response(
        request,
        {
            "token": issue_token(user.id, user.username),
            "token_type": "Bearer",
            "expires_in": TOKEN_MAX_AGE_SECONDS,
            "user": {
                "id": user.id,
                "username": user.username,
                "role": get_user_role(user),
            },
        },
        root_tag="auth",
    )


@csrf_exempt
def customers_collection(request: HttpRequest) -> HttpResponse:
    """GET, POST /api/v1/customers/ — список и создание клиентов."""
    if request.method == "GET":
        _, _, auth_err = require_auth(request, ALL_ROLES)
        if auth_err is not None:
            return auth_err
        rows = fetch_all("SELECT id, name, phone FROM customers ORDER BY id")
        items = [serialize_customer(r) for r in rows]
        return render_response(
            request,
            {"count": len(items), "results": items},
            root_tag="customers",
        )

    if request.method == "POST":
        user, _, auth_err = require_auth(request, WRITE_ROLES)
        if auth_err is not None:
            return auth_err
        rl_err = _check_write_rate_limit(request, user)
        if rl_err is not None:
            return rl_err
        data, err = parse_json_body(request)
        if err is not None:
            return err
        name, name_err = validate_non_empty_str(data.get("name"), "name")
        if name_err:
            return error_response(name_err, "validation_error", 400)
        phone, phone_err = validate_non_empty_str(data.get("phone"), "phone")
        if phone_err:
            return error_response(phone_err, "validation_error", 400)
        new_id = execute_write(
            "INSERT INTO customers (name, phone) VALUES (?, ?)",
            (name, phone),
        )
        row = fetch_one(
            "SELECT id, name, phone FROM customers WHERE id = ?",
            (new_id,),
        )
        return render_response(
            request, serialize_customer(row), status=201, root_tag="customer"
        )

    return _method_not_allowed()


@csrf_exempt
def customer_detail(request: HttpRequest, customer_id: int) -> HttpResponse:
    """GET, PUT, PATCH, DELETE /api/v1/customers/<id>/."""
    if request.method == "GET":
        _, _, auth_err = require_auth(request, ALL_ROLES)
    elif request.method in ("PUT", "PATCH"):
        _, _, auth_err = require_auth(request, WRITE_ROLES)
    elif request.method == "DELETE":
        _, _, auth_err = require_auth(request, (ROLE_OPERATOR,))
    else:
        return _method_not_allowed()

    if auth_err is not None:
        return auth_err

    row = fetch_one(
        "SELECT id, name, phone FROM customers WHERE id = ?",
        (customer_id,),
    )
    if row is None:
        return error_response("Клиент не найден", "not_found", 404)

    if request.method == "GET":
        return render_response(
            request, serialize_customer(row), root_tag="customer"
        )

    if request.method == "DELETE":
        has_orders = fetch_one(
            "SELECT 1 FROM orders WHERE customer_id = ? LIMIT 1",
            (customer_id,),
        )
        if has_orders is not None:
            return error_response(
                "Нельзя удалить клиента, у которого есть заказы",
                "conflict",
                409,
            )
        execute_write("DELETE FROM customers WHERE id = ?", (customer_id,))
        return _no_content()

    data, err = parse_json_body(request)
    if err is not None:
        return err
    if request.method == "PUT" or "name" in data:
        name, name_err = validate_non_empty_str(data.get("name"), "name")
        if name_err:
            return error_response(name_err, "validation_error", 400)
    else:
        name = row["name"]
    if request.method == "PUT" or "phone" in data:
        phone, phone_err = validate_non_empty_str(data.get("phone"), "phone")
        if phone_err:
            return error_response(phone_err, "validation_error", 400)
    else:
        phone = row["phone"]

    execute_write(
        "UPDATE customers SET name = ?, phone = ? WHERE id = ?",
        (name, phone, customer_id),
    )
    updated = fetch_one(
        "SELECT id, name, phone FROM customers WHERE id = ?",
        (customer_id,),
    )
    return render_response(
        request, serialize_customer(updated), root_tag="customer"
    )


@csrf_exempt
def couriers_collection(request: HttpRequest) -> HttpResponse:
    """GET, POST /api/v1/couriers/ — список и создание курьеров."""
    if request.method == "GET":
        _, _, auth_err = require_auth(request, ALL_ROLES)
        if auth_err is not None:
            return auth_err
        clauses = []
        params: list = []
        available = request.GET.get("available", "").strip().lower()
        if available in ("1", "true", "yes"):
            clauses.append("is_free = 1")
        weight_raw = request.GET.get("weight", "").strip()
        if weight_raw:
            try:
                weight = float(weight_raw)
                if weight < 0:
                    raise ValueError
            except ValueError:
                return error_response(
                    "Параметр weight должен быть неотрицательным числом",
                    "validation_error",
                    400,
                )
            clauses.append("type = ?")
            params.append(courier_type(weight))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = fetch_all(
            f"SELECT id, name, type, is_free "
            f"FROM couriers {where} ORDER BY id",
            tuple(params),
        )
        items = [serialize_courier(r) for r in rows]
        return render_response(
            request,
            {"count": len(items), "results": items},
            root_tag="couriers",
        )

    if request.method == "POST":
        user, _, auth_err = require_auth(request, (ROLE_OPERATOR,))
        if auth_err is not None:
            return auth_err
        rl_err = _check_write_rate_limit(request, user)
        if rl_err is not None:
            return rl_err
        data, err = parse_json_body(request)
        if err is not None:
            return err
        name, name_err = validate_non_empty_str(data.get("name"), "name")
        if name_err:
            return error_response(name_err, "validation_error", 400)
        kind = data.get("type")
        if kind not in VALID_COURIER_TYPES:
            return error_response(
                f"Поле 'type' должно быть одним из: "
                f"{', '.join(VALID_COURIER_TYPES)}",
                "validation_error",
                400,
            )
        is_free = data.get("is_free", True)
        if not isinstance(is_free, bool):
            return error_response(
                "Поле 'is_free' должно быть логическим",
                "validation_error",
                400,
            )
        new_id = execute_write(
            "INSERT INTO couriers (name, type, is_free) VALUES (?, ?, ?)",
            (name, kind, int(is_free)),
        )
        row = fetch_one(
            "SELECT id, name, type, is_free FROM couriers WHERE id = ?",
            (new_id,),
        )
        return render_response(
            request, serialize_courier(row), status=201, root_tag="courier"
        )

    return _method_not_allowed()


@csrf_exempt
def courier_detail(request: HttpRequest, courier_id: int) -> HttpResponse:
    """GET, PUT, PATCH, DELETE /api/v1/couriers/<id>/."""
    if request.method == "GET":
        _, role, auth_err = require_auth(request, ALL_ROLES)
    elif request.method in ("PUT", "PATCH"):
        _, role, auth_err = require_auth(
            request, (ROLE_OPERATOR, ROLE_COURIER)
        )
    elif request.method == "DELETE":
        _, role, auth_err = require_auth(request, (ROLE_OPERATOR,))
    else:
        return _method_not_allowed()

    if auth_err is not None:
        return auth_err

    row = fetch_one(
        "SELECT id, name, type, is_free FROM couriers WHERE id = ?",
        (courier_id,),
    )
    if row is None:
        return error_response("Курьер не найден", "not_found", 404)

    if request.method == "GET":
        return render_response(
            request, serialize_courier(row), root_tag="courier"
        )

    if request.method == "DELETE":
        has_orders = fetch_one(
            "SELECT 1 FROM orders WHERE courier_id = ? LIMIT 1",
            (courier_id,),
        )
        if has_orders is not None:
            return error_response(
                "Нельзя удалить курьера, привязанного к заказам",
                "conflict",
                409,
            )
        execute_write("DELETE FROM couriers WHERE id = ?", (courier_id,))
        return _no_content()

    data, err = parse_json_body(request)
    if err is not None:
        return err

    if role == ROLE_COURIER and ("name" in data or "type" in data):
        return error_response(
            "Курьер может менять только статус занятости is_free",
            "forbidden",
            403,
        )

    name = row["name"]
    kind = row["type"]
    is_free = bool(row["is_free"])

    if request.method == "PUT" or "name" in data:
        name, name_err = validate_non_empty_str(data.get("name"), "name")
        if name_err:
            return error_response(name_err, "validation_error", 400)
    if request.method == "PUT" or "type" in data:
        kind = data.get("type")
        if kind not in VALID_COURIER_TYPES:
            return error_response(
                "Некорректный тип курьера",
                "validation_error",
                400,
            )
    if request.method == "PUT" or "is_free" in data:
        if not isinstance(data.get("is_free"), bool):
            return error_response(
                "Поле 'is_free' должно быть логическим",
                "validation_error",
                400,
            )
        is_free = data["is_free"]

    execute_write(
        "UPDATE couriers SET name = ?, type = ?, is_free = ? WHERE id = ?",
        (name, kind, int(is_free), courier_id),
    )
    updated = fetch_one(
        "SELECT id, name, type, is_free FROM couriers WHERE id = ?",
        (courier_id,),
    )
    return render_response(
        request, serialize_courier(updated), root_tag="courier"
    )


def _validate_order_payload(
    data: dict,
) -> tuple[dict | None, HttpResponse | None]:
    """Провалидировать данные для создания заказа."""
    customer_id = data.get("customer_id")
    if isinstance(customer_id, bool) or not isinstance(customer_id, int):
        return None, error_response(
            "Поле 'customer_id' должно быть целым числом",
            "validation_error",
            400,
        )
    customer = fetch_one(
        "SELECT id FROM customers WHERE id = ?", (customer_id,)
    )
    if customer is None:
        return None, error_response("Клиент не найден", "not_found", 404)

    distance_km, err = parse_non_negative_float(
        data.get("distance_km"), "distance_km"
    )
    if err:
        return None, error_response(err, "validation_error", 400)
    weight, err = parse_non_negative_float(data.get("weight"), "weight")
    if err:
        return None, error_response(err, "validation_error", 400)
    goods_sum, err = parse_non_negative_float(
        data.get("goods_sum"), "goods_sum"
    )
    if err:
        return None, error_response(err, "validation_error", 400)

    payment_is_online = data.get("payment_is_online", True)
    if not isinstance(payment_is_online, bool):
        return None, error_response(
            "Поле 'payment_is_online' должно быть логическим",
            "validation_error",
            400,
        )

    return {
        "customer_id": customer_id,
        "distance_km": distance_km,
        "weight": weight,
        "goods_sum": goods_sum,
        "payment_is_online": payment_is_online,
        "courier_id": data.get("courier_id"),
        "auto_assign": data.get("auto_assign", True),
    }, None


@csrf_exempt
def orders_collection(request: HttpRequest) -> HttpResponse:
    """GET, POST /api/v1/orders/ — список и оформление заказов."""
    if request.method == "GET":
        _, _, auth_err = require_auth(request, ALL_ROLES)
        if auth_err is not None:
            return auth_err
        clauses = []
        params: list = []
        status_filter = request.GET.get("status", "").strip().lower()
        if status_filter == "active":
            clauses.append("o.is_cancelled = 0")
        elif status_filter == "cancelled":
            clauses.append("o.is_cancelled = 1")
        customer_id = request.GET.get("customer_id", "").strip()
        if customer_id.isdigit():
            clauses.append("o.customer_id = ?")
            params.append(int(customer_id))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = fetch_all(
            f"{_ORDER_SELECT_SQL} {where} ORDER BY o.id DESC",
            tuple(params),
        )
        items = [serialize_order_row(r) for r in rows]
        return render_response(
            request,
            {"count": len(items), "results": items},
            root_tag="orders",
        )

    if request.method == "POST":
        user, _, auth_err = require_auth(request, WRITE_ROLES)
        if auth_err is not None:
            return auth_err
        rl_err = _check_write_rate_limit(request, user)
        if rl_err is not None:
            return rl_err
        data, err = parse_json_body(request)
        if err is not None:
            return err
        payload, val_err = _validate_order_payload(data)
        if val_err is not None:
            return val_err

        courier_id = payload["courier_id"]
        if courier_id is not None:
            if isinstance(courier_id, bool) or not isinstance(courier_id, int):
                return error_response(
                    "Поле 'courier_id' должно быть целым числом",
                    "validation_error",
                    400,
                )
            c_row = fetch_one(
                "SELECT id, is_free FROM couriers WHERE id = ?",
                (courier_id,),
            )
            if c_row is None:
                return error_response("Курьер не найден", "not_found", 404)
            if not c_row["is_free"]:
                return error_response(
                    "Указанный курьер сейчас занят",
                    "conflict",
                    409,
                )
        elif payload["auto_assign"]:
            needed_type = courier_type(payload["weight"])
            c_row = fetch_one(
                "SELECT id FROM couriers "
                "WHERE is_free = 1 AND type = ? ORDER BY id LIMIT 1",
                (needed_type,),
            )
            if c_row is not None:
                courier_id = c_row["id"]

        created_at = datetime.now().isoformat(timespec="seconds")
        order_id = execute_write(
            "INSERT INTO orders "
            "(customer_id, courier_id, distance_km, weight, goods_sum, "
            "payment_is_online, created_at, is_cancelled) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
            (
                payload["customer_id"],
                courier_id,
                payload["distance_km"],
                payload["weight"],
                payload["goods_sum"],
                int(payload["payment_is_online"]),
                created_at,
            ),
        )
        if courier_id is not None:
            execute_write(
                "UPDATE couriers SET is_free = 0 WHERE id = ?",
                (courier_id,),
            )
        row = _fetch_order_row(order_id)
        return render_response(
            request, serialize_order_row(row), status=201, root_tag="order"
        )

    return _method_not_allowed()


@csrf_exempt
def order_detail(request: HttpRequest, order_id: int) -> HttpResponse:
    """GET, PUT, PATCH, DELETE /api/v1/orders/<id>/."""
    if request.method == "GET":
        _, _, auth_err = require_auth(request, ALL_ROLES)
    elif request.method in ("PUT", "PATCH"):
        _, _, auth_err = require_auth(request, (ROLE_OPERATOR,))
    elif request.method == "DELETE":
        _, _, auth_err = require_auth(request, (ROLE_OPERATOR,))
    else:
        return _method_not_allowed()

    if auth_err is not None:
        return auth_err

    row = _fetch_order_row(order_id)
    if row is None:
        return error_response("Заказ не найден", "not_found", 404)

    if request.method == "GET":
        return render_response(
            request, serialize_order_row(row), root_tag="order"
        )

    if request.method == "DELETE":
        if row["courier_id"] is not None and not row["is_cancelled"]:
            execute_write(
                "UPDATE couriers SET is_free = 1 WHERE id = ?",
                (row["courier_id"],),
            )
        execute_write("DELETE FROM orders WHERE id = ?", (order_id,))
        return _no_content()

    data, err = parse_json_body(request)
    if err is not None:
        return err

    distance_km = row["distance_km"]
    weight = row["weight"]
    goods_sum = row["goods_sum"]
    payment_is_online = bool(row["payment_is_online"])

    for field_name, current_val in (
        ("distance_km", distance_km),
        ("weight", weight),
        ("goods_sum", goods_sum),
    ):
        if request.method == "PUT" or field_name in data:
            parsed, p_err = parse_non_negative_float(
                data.get(field_name), field_name
            )
            if p_err:
                return error_response(p_err, "validation_error", 400)
            if field_name == "distance_km":
                distance_km = parsed
            elif field_name == "weight":
                weight = parsed
            else:
                goods_sum = parsed

    if request.method == "PUT" or "payment_is_online" in data:
        val = data.get("payment_is_online")
        if not isinstance(val, bool):
            return error_response(
                "Поле 'payment_is_online' должно быть логическим",
                "validation_error",
                400,
            )
        payment_is_online = val

    execute_write(
        "UPDATE orders SET distance_km = ?, weight = ?, goods_sum = ?, "
        "payment_is_online = ? WHERE id = ?",
        (distance_km, weight, goods_sum, int(payment_is_online), order_id),
    )
    updated = _fetch_order_row(order_id)
    return render_response(
        request, serialize_order_row(updated), root_tag="order"
    )


def _cancel_order_and_free_courier(row) -> dict:
    """Отменить заказ в БД и освободить назначенного курьера."""
    execute_write(
        "UPDATE orders SET is_cancelled = 1 WHERE id = ?",
        (row["id"],),
    )
    if row["courier_id"] is not None:
        execute_write(
            "UPDATE couriers SET is_free = 1 WHERE id = ?",
            (row["courier_id"],),
        )
    return serialize_order_row(_fetch_order_row(row["id"]))


@csrf_exempt
@require_http_methods(["POST"])
def order_cancel(request: HttpRequest, order_id: int) -> HttpResponse:
    """POST /api/v1/orders/<id>/cancel/ — отмена заказа."""
    _, _, auth_err = require_auth(request, WRITE_ROLES)
    if auth_err is not None:
        return auth_err
    row = _fetch_order_row(order_id)
    if row is None:
        return error_response("Заказ не найден", "not_found", 404)
    if row["is_cancelled"]:
        return error_response("Заказ уже отменён", "already_cancelled", 409)
    return render_response(
        request, _cancel_order_and_free_courier(row), root_tag="order"
    )


@csrf_exempt
@require_http_methods(["POST", "PATCH"])
def order_status_action(request: HttpRequest, order_id: int) -> HttpResponse:
    """POST/PATCH /api/v1/orders/<id>/status/ — смена статуса заказа."""
    _, role, auth_err = require_auth(request, (ROLE_OPERATOR, ROLE_COURIER))
    if auth_err is not None:
        return auth_err
    row = _fetch_order_row(order_id)
    if row is None:
        return error_response("Заказ не найден", "not_found", 404)
    data, err = parse_json_body(request)
    if err is not None:
        return err

    action = data.get("action")
    if action == "cancel":
        if row["is_cancelled"]:
            return error_response(
                "Заказ уже отменён", "already_cancelled", 409
            )
        return render_response(
            request, _cancel_order_and_free_courier(row), root_tag="order"
        )

    if action == "complete":
        if row["is_cancelled"]:
            return error_response(
                "Нельзя завершить отменённый заказ",
                "conflict",
                409,
            )
        if row["courier_id"] is not None:
            execute_write(
                "UPDATE couriers SET is_free = 1 WHERE id = ?",
                (row["courier_id"],),
            )
        result = serialize_order_row(_fetch_order_row(order_id))
        result["delivery_state"] = "delivered"
        return render_response(request, result, root_tag="order")

    if action == "assign":
        if role != ROLE_OPERATOR:
            return error_response(
                "Назначать курьера может только оператор",
                "forbidden",
                403,
            )
        courier_id = data.get("courier_id")
        if isinstance(courier_id, bool) or not isinstance(courier_id, int):
            return error_response(
                "Поле 'courier_id' должно быть целым числом",
                "validation_error",
                400,
            )
        c_row = fetch_one(
            "SELECT id, is_free FROM couriers WHERE id = ?",
            (courier_id,),
        )
        if c_row is None:
            return error_response("Курьер не найден", "not_found", 404)
        if not c_row["is_free"]:
            return error_response(
                "Указанный курьер сейчас занят",
                "conflict",
                409,
            )
        if row["courier_id"] is not None and row["courier_id"] != courier_id:
            execute_write(
                "UPDATE couriers SET is_free = 1 WHERE id = ?",
                (row["courier_id"],),
            )
        execute_write(
            "UPDATE orders SET courier_id = ?, is_cancelled = 0 WHERE id = ?",
            (courier_id, order_id),
        )
        execute_write(
            "UPDATE couriers SET is_free = 0 WHERE id = ?",
            (courier_id,),
        )
        return render_response(
            request,
            serialize_order_row(_fetch_order_row(order_id)),
            root_tag="order",
        )

    return error_response(
        "Поле 'action' должно быть одним из: complete, cancel, assign",
        "validation_error",
        400,
    )
