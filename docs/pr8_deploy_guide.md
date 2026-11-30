# Практическое занятие №8: Деплой и настройка серверного окружения

## 1. Выбор серверной инфраструктуры

Для монолитного веб-приложения «Сервис доставки заказов» (Django 5.2 + SQLite) выбрана гибридная схема:
- **Целевой сервер**: виртуальная машина (VPS) под управлением **Ubuntu 24.04 LTS** (предсказуемая стоимость, полный контроль над ОС, сетью и правами доступа).
- **Изоляция и воспроизводимость**: контейнеризация через **Docker** и **Docker Compose** (`Dockerfile`, `docker-compose.yml`), что исключает расхождение версий Python и системных библиотек между разработкой и сервером.
- **WSGI-сервер**: **Gunicorn** (3 воркера) вместо встроенного `runserver`, не предназначенного для production.

## 2. Подготовка и настройка сервера

1. Обновление пакетов ОС и установка базовых утилит:
   ```bash
   sudo apt update && sudo apt upgrade -y
   sudo apt install -y docker.io docker-compose-v2 ufw fail2ban
   ```
2. Создание отдельного пользователя для деплоя (принцип наименьших привилегий):
   ```bash
   sudo adduser --disabled-password --gecos "" deploy
   sudo usermod -aG docker deploy
   ```
3. Внутри контейнера приложение также запускается не от `root`, а от системного пользователя `appuser` (`Dockerfile`).

## 3. Деплой приложения

1. Копирование проекта и настройка переменных окружения:
   ```bash
   cp .env.example .env
   # Задать надёжный DJANGO_SECRET_KEY, DJANGO_DEBUG=False и DJANGO_ALLOWED_HOSTS
   ```
2. Сборка и запуск контейнера:
   ```bash
   docker compose up -d --build
   ```
3. При сборке образа выполняются:
   - импорт данных в SQLite (`python -m db.import_json`);
   - применение миграций Django (`python manage.py migrate --noinput`);
   - сборка статики (`python manage.py collectstatic --noinput` в `STATIC_ROOT = BASE_DIR / 'staticfiles'`).

## 4. Безопасность и мониторинг

- **Брандмауэр (UFW)**: разрешены только порты `22/tcp` (SSH), `80/tcp` (HTTP) и `443/tcp` (HTTPS); порт `8000` закрыт снаружи при работе за reverse-proxy.
- **Защита SSH**: вход только по ключам, отключение входа под `root`, защита от перебора через `fail2ban`.
- **Настройки Django (`delivery/settings.py`)**: при `DJANGO_DEBUG=False` включаются `SECURE_CONTENT_TYPE_NOSNIFF = True`, `X_FRAME_OPTIONS = 'DENY'`, а при `DJANGO_SECURE_SSL=True` — `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` и `HSTS`.
- **SSL/TLS**: выпуск сертификатов Let's Encrypt через `certbot` на уровне reverse-proxy (детально в финальном развёртывании ПР13).
- **Мониторинг**:
  - встроенный эндпоинт `GET /health/` (`homepage/views.py`), проверяющий доступность SQLite (`SELECT 1`) и возвращающий `200 OK` или `503 Service Unavailable`;
  - `HEALTHCHECK` в `Dockerfile` и `docker-compose.yml` с интервалом 30 секунд;
  - структурированное логирование Django и Gunicorn в `stdout`/`stderr` (`docker compose logs -f web`).

## 5. Ответы на контрольные вопросы (балльная шкала ПР8)

- **Факторы выбора инфраструктуры**: нагрузка (RPS), требования к БД (SQLite для малых/средних нагрузок, PostgreSQL при росте), бюджет, простота сопровождения и воспроизводимость окружения.
- **Базовые шаги настройки сервера**: обновление ОС, создание непривилегированного пользователя, настройка прав на каталоги, установка Python/Docker и зависимостей.
- **Дополнительные меры безопасности**: UFW, отключение `DEBUG`, вынесение `SECRET_KEY` в `.env`, запуск контейнера от `appuser`, `fail2ban`, security-заголовки HTTP.
- **Мониторинг и отказоустойчивость**: эндпоинт `/health/`, Docker `HEALTHCHECK`, политика `restart: unless-stopped`, несколько воркеров Gunicorn и вынесение `data/` на постоянный volume.
