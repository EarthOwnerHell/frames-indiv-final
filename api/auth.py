"""Аутентификация, ролевая авторизация (RBAC) и rate-limiting для API."""

import base64
import binascii

from django.contrib.auth import authenticate, get_user_model
from django.core.cache import cache
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.http import HttpRequest, JsonResponse

TOKEN_MAX_AGE_SECONDS = 12 * 3600
_SIGNER = TimestampSigner(salt="delivery-api-bearer-v1")

ROLE_OPERATOR = "operator"
ROLE_COURIER = "courier"
ROLE_CUSTOMER = "customer"


def issue_token(user_id: int, username: str) -> str:
    """Выпустить подписанный Bearer-токен для пользователя."""
    payload = f"{user_id}:{username}"
    return _SIGNER.sign(payload)


def verify_token(token: str):
    """Проверить Bearer-токен и вернуть активного пользователя или None."""
    try:
        raw = _SIGNER.unsign(token, max_age=TOKEN_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        return None
    parts = raw.split(":", 1)
    if len(parts) != 2 or not parts[0].isdigit():
        return None
    user_model = get_user_model()
    try:
        user = user_model.objects.get(pk=int(parts[0]), username=parts[1])
    except user_model.DoesNotExist:
        return None
    return user if user.is_active else None


def _authenticate_basic(header_value: str):
    """Проверить заголовок Authorization: Basic <base64>."""
    encoded = header_value[6:].strip()
    try:
        decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return None
    if ":" not in decoded:
        return None
    username, password = decoded.split(":", 1)
    return authenticate(username=username, password=password)


def authenticate_request(request: HttpRequest):
    """Определить пользователя по Bearer-токену, Basic Auth или сессии."""
    auth_header = request.META.get("HTTP_AUTHORIZATION", "").strip()
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        return verify_token(token)
    if auth_header.startswith("Basic "):
        return _authenticate_basic(auth_header)
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and user.is_active:
        return user
    return None


def get_user_role(user) -> str:
    """Определить роль пользователя: operator, courier или customer."""
    if user.is_superuser or user.is_staff:
        return ROLE_OPERATOR
    group_names = set(user.groups.values_list("name", flat=True))
    if ROLE_OPERATOR in group_names:
        return ROLE_OPERATOR
    if ROLE_COURIER in group_names:
        return ROLE_COURIER
    return ROLE_CUSTOMER


def check_rate_limit(
    key: str, limit: int = 30, window_seconds: int = 60
) -> bool:
    """Проверить лимит запросов; True — запрос разрешён."""
    cache_key = f"api_rl:{key}"
    count = cache.get(cache_key)
    if count is None:
        cache.set(cache_key, 1, timeout=window_seconds)
        return True
    if count >= limit:
        return False
    try:
        cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, timeout=window_seconds)
    return True


def apply_security_headers(response):
    """Добавить защитные HTTP-заголовки к ответу API."""
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "no-store"
    return response


def error_response(message: str, code: str, status: int) -> JsonResponse:
    """Сформировать единый JSON-ответ об ошибке."""
    resp = JsonResponse(
        {"error": message, "code": code},
        status=status,
        json_dumps_params={"ensure_ascii": False},
    )
    return apply_security_headers(resp)


def require_auth(request: HttpRequest, allowed_roles: tuple[str, ...] | None):
    """Проверить аутентификацию и роль; вернуть (user, role) или ошибку."""
    user = authenticate_request(request)
    if user is None:
        resp = error_response(
            "Требуется аутентификация (Bearer-токен, Basic Auth или сессия)",
            "unauthorized",
            401,
        )
        resp["WWW-Authenticate"] = 'Bearer realm="api"'
        return None, None, resp
    role = get_user_role(user)
    if allowed_roles is not None and role not in allowed_roles:
        return (
            None,
            None,
            error_response(
                "Недостаточно прав для выполнения операции",
                "forbidden",
                403,
            ),
        )
    return user, role, None
