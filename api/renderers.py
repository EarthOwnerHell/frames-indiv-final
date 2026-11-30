"""Сериализация ответов API (JSON, CSV, XML) и разбор входного JSON."""

import csv
import io
import json
import xml.etree.ElementTree as ET

from django.http import HttpRequest, HttpResponse, JsonResponse

from api.auth import apply_security_headers, error_response

MAX_BODY_BYTES = 64 * 1024


def parse_json_body(request: HttpRequest):
    """Разобрать JSON-тело запроса с ограничением размера."""
    body = request.body or b""
    if len(body) > MAX_BODY_BYTES:
        return None, error_response(
            "Размер тела запроса превышает допустимый лимит",
            "payload_too_large",
            413,
        )
    if not body:
        return {}, None
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, error_response(
            "Некорректный формат JSON в теле запроса",
            "invalid_json",
            400,
        )
    if not isinstance(data, dict):
        return None, error_response(
            "Ожидается JSON-объект",
            "invalid_json_type",
            400,
        )
    return data, None


def detect_format(request: HttpRequest) -> str:
    """Определить формат ответа по ?format= или заголовку Accept."""
    fmt = request.GET.get("format", "").strip().lower()
    if fmt in ("json", "csv", "xml"):
        return fmt
    accept = request.META.get("HTTP_ACCEPT", "").lower()
    if "text/csv" in accept:
        return "csv"
    if "application/xml" in accept or "text/xml" in accept:
        return "xml"
    return "json"


def _flatten_dict(item: dict, prefix: str = "") -> dict:
    """Преобразовать вложенные словари в плоские ключи для CSV."""
    flat = {}
    for key, value in item.items():
        full_key = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict):
            flat.update(_flatten_dict(value, full_key))
        elif isinstance(value, list):
            flat[full_key] = json.dumps(value, ensure_ascii=False)
        else:
            flat[full_key] = value
    return flat


def _to_csv(data) -> str:
    """Сериализовать объект или список объектов в CSV."""
    rows = data if isinstance(data, list) else [data]
    if not rows:
        return ""
    flat_rows = [_flatten_dict(r) for r in rows]
    fieldnames = list(flat_rows[0].keys())
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in flat_rows:
        writer.writerow(row)
    return buf.getvalue()


def _dict_to_xml(parent: ET.Element, data) -> None:
    """Рекурсивно заполнить XML-узел из словаря или списка."""
    if isinstance(data, dict):
        for key, value in data.items():
            child = ET.SubElement(parent, str(key))
            _dict_to_xml(child, value)
    elif isinstance(data, list):
        for item in data:
            child = ET.SubElement(parent, "item")
            _dict_to_xml(child, item)
    elif data is not None:
        parent.text = str(data)


def _to_xml(data, root_tag: str = "response") -> str:
    """Сериализовать данные в XML-строку."""
    root = ET.Element(root_tag)
    _dict_to_xml(root, data)
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def render_response(
    request: HttpRequest,
    data,
    status: int = 200,
    root_tag: str = "response",
) -> HttpResponse:
    """Вернуть ответ в запрошенном формате (JSON, CSV или XML)."""
    fmt = detect_format(request)
    if fmt == "csv":
        payload = data.get("results", data) if isinstance(data, dict) else data
        resp = HttpResponse(
            _to_csv(payload),
            status=status,
            content_type="text/csv; charset=utf-8",
        )
        return apply_security_headers(resp)
    if fmt == "xml":
        resp = HttpResponse(
            _to_xml(data, root_tag=root_tag),
            status=status,
            content_type="application/xml; charset=utf-8",
        )
        return apply_security_headers(resp)
    resp = JsonResponse(
        data,
        status=status,
        safe=isinstance(data, dict),
        json_dumps_params={"ensure_ascii": False},
    )
    return apply_security_headers(resp)
