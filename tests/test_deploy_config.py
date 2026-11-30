"""Проверки конфигураций production-деплоя (ПР13)."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def test_nginx_config_has_tls_and_security_headers():
    """Конфигурация Nginx включает TLS, проксирование и защитные заголовки."""
    conf = (BASE_DIR / "deploy" / "nginx" / "default.conf").read_text(
        encoding="utf-8"
    )
    assert "listen 443 ssl;" in conf
    assert "ssl_protocols TLSv1.2 TLSv1.3;" in conf
    assert "Strict-Transport-Security" in conf
    assert "limit_req zone=api_limit" in conf
    assert "proxy_pass http://delivery_app;" in conf


def test_docker_compose_has_nginx_and_healthcheck():
    """docker-compose.yml содержит web и nginx с healthcheck."""
    compose = (BASE_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    assert "nginx:" in compose
    assert "443:443" in compose
    assert "condition: service_healthy" in compose


def test_logrotate_config_exists():
    """Конфигурация ротации логов настроена."""
    logrotate = (BASE_DIR / "deploy" / "logrotate" / "delivery").read_text(
        encoding="utf-8"
    )
    assert "rotate 14" in logrotate
    assert "compress" in logrotate
