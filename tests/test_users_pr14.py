"""Тесты пользовательской подсистемы и разграничения доступа (ПР14–ПР15)."""

from datetime import datetime

import pytest
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils import timezone

from orders.models import Order


def test_user_creation(user):
    """Проверяет создание пользователя и его поля."""
    assert user.pk is not None
    assert user.username == "test_user"
    assert user.email == "test_user@example.com"
    assert user.name == "Тестовый пользователь"


def test_user_password_is_hashed(user):
    """Проверяет хранение пароля в хешированном виде."""
    assert user.password != "test_password123"
    assert user.check_password("test_password123")


def test_user_str(user):
    """Проверяет строковое представление пользователя."""
    assert str(user) == user.name


def test_registration_form_valid_and_validation_errors(db, user):
    """Проверяет форму регистрации: валидные данные и отклонение ошибок."""
    from users.forms import CustomUserCreationForm

    valid_form = CustomUserCreationForm(
        data={
            "username": "new_user",
            "name": "Новый пользователь",
            "email": "new_user@example.com",
            "password1": "StrongPassword123!",
            "password2": "StrongPassword123!",
        }
    )
    assert valid_form.is_valid()

    diff_pw_form = CustomUserCreationForm(
        data={
            "username": "new_user2",
            "name": "Новый пользователь",
            "email": "new_user2@example.com",
            "password1": "StrongPassword123!",
            "password2": "AnotherPassword123!",
        }
    )
    assert not diff_pw_form.is_valid()

    dup_user_form = CustomUserCreationForm(
        data={
            "username": user.username,
            "name": "Дубликат",
            "email": "unique@example.com",
            "password1": "StrongPassword123!",
            "password2": "StrongPassword123!",
        }
    )
    assert not dup_user_form.is_valid()

    dup_email_form = CustomUserCreationForm(
        data={
            "username": "unique_user",
            "name": "Дубликат почты",
            "email": user.email,
            "password1": "StrongPassword123!",
            "password2": "StrongPassword123!",
        }
    )
    assert not dup_email_form.is_valid()


def test_register_view_creates_user_and_redirects_to_done(client, db):
    """Проверяет регистрацию через RegisterView и переход на register_done."""
    from django.contrib.auth import get_user_model

    response = client.post(
        reverse("users:register"),
        {
            "username": "fresh_user",
            "name": "Свежий Пользователь",
            "email": "fresh@example.com",
            "password1": "StrongPassword123!",
            "password2": "StrongPassword123!",
        },
    )
    assert response.status_code == 302
    assert response.url == reverse("users:register_done")
    assert get_user_model().objects.filter(username="fresh_user").exists()


def test_login_and_logout_flow(client, user):
    """Проверяет вход с верным/неверным паролем и выход через POST."""
    get_resp = client.get(reverse("users:login"))
    assert get_resp.status_code == 200

    bad_resp = client.post(
        reverse("users:login"),
        {"username": user.username, "password": "wrong_password"},
    )
    assert bad_resp.status_code == 200
    assert not bad_resp.wsgi_request.user.is_authenticated

    ok_resp = client.post(
        reverse("users:login"),
        {"username": user.username, "password": "test_password123"},
    )
    assert ok_resp.status_code == 302
    assert ok_resp.wsgi_request.user.is_authenticated

    logout_resp = client.post(reverse("users:logout"))
    assert logout_resp.status_code == 302
    assert not logout_resp.wsgi_request.user.is_authenticated


def test_anonymous_user_redirected_from_profile(client):
    """Неавторизованный пользователь перенаправляется со страницы профиля."""
    anon_resp = client.get(reverse("users:profile"))
    assert anon_resp.status_code == 302
    assert anon_resp.url.startswith(reverse("users:login"))


def test_profile_view_and_update(authenticated_client, user):
    """Проверяет профиль: доступ, обновление разрешённых полей."""
    get_resp = authenticated_client.get(reverse("users:profile"))
    assert get_resp.status_code == 200
    assert get_resp.context["form"].instance == user

    post_resp = authenticated_client.post(
        reverse("users:profile"),
        {
            "name": "Обновлённое имя",
            "email": "updated@example.com",
            "username": "hacked_username",
        },
    )
    assert post_resp.status_code == 302
    user.refresh_from_db()
    assert user.name == "Обновлённое имя"
    assert user.email == "updated@example.com"
    assert user.username == "test_user"


def test_password_reset_sends_email(client, user, mailoutbox):
    """Проверяет формирование письма при запросе восстановления пароля."""
    response = client.post(
        reverse("users:password_reset"),
        {"email": user.email},
    )
    assert response.status_code == 302
    assert response.url == reverse("users:password_reset_done")
    assert len(mailoutbox) == 1
    assert user.email in mailoutbox[0].to


@pytest.mark.parametrize(
    "url_name,kwargs",
    [
        ("orders:orders", {}),
        ("orders:order_create", {}),
    ],
)
def test_anonymous_redirected_from_protected_order_pages(client, db, url_name, kwargs):
    """Неавторизованный пользователь перенаправляется на страницу входа."""
    response = client.get(reverse(url_name, kwargs=kwargs))
    assert response.status_code == 302
    assert response.url.startswith(reverse("users:login"))


def test_order_access_isolation_between_users(
    authenticated_client, user, another_user, customer, courier, order
):
    """Пользователь видит и редактирует только собственные заказы."""
    another_order = Order.objects.create(
        customer=customer,
        user=another_user,
        courier=None,
        distance_km=3.0,
        weight=2.0,
        goods_sum=500.0,
        payment_is_online=True,
        created_at=timezone.make_aware(datetime(2026, 9, 11, 10, 0)),
    )

    list_resp = authenticated_client.get(reverse("orders:orders"))
    assert list_resp.status_code == 200
    visible_ids = [o.pk for o in list_resp.context["orders"]]
    assert order.pk in visible_ids
    assert another_order.pk not in visible_ids

    own_detail = authenticated_client.get(
        reverse("orders:order_detail", kwargs={"order_id": order.pk})
    )
    assert own_detail.status_code == 200

    foreign_detail = authenticated_client.get(
        reverse("orders:order_detail", kwargs={"order_id": another_order.pk})
    )
    assert foreign_detail.status_code == 404

    foreign_edit = authenticated_client.get(
        reverse("orders:order_update", kwargs={"order_id": another_order.pk})
    )
    assert foreign_edit.status_code == 404


def test_user_cannot_edit_or_cancel_another_users_order(
    authenticated_client, another_user, customer
):
    """Попытка POST-редактирования и отмены чужого заказа запрещена (404), данные не меняются."""
    another_order = Order.objects.create(
        customer=customer,
        user=another_user,
        courier=None,
        distance_km=3.0,
        weight=2.0,
        goods_sum=500.0,
        payment_is_online=True,
        created_at=timezone.make_aware(datetime(2026, 9, 11, 10, 0)),
    )

    response = authenticated_client.post(
        reverse("orders:order_update", kwargs={"order_id": another_order.pk}),
        {
            "customer": customer.pk,
            "distance_km": 9.0,
            "weight": 5.0,
            "goods_sum": 9999.0,
            "payment_is_online": False,
            "is_cancelled": True,
        },
    )

    another_order.refresh_from_db()
    assert response.status_code == 404
    assert another_order.goods_sum == 500.0
    assert another_order.distance_km == 3.0
    assert another_order.is_cancelled is False
    assert another_order.status == "ожидает курьера"


def test_order_create_assigns_current_user_on_server(
    authenticated_client, user, customer, courier
):
    """При создании заказа владельцем назначается текущий пользователь."""
    response = authenticated_client.post(
        reverse("orders:order_create"),
        {
            "customer": customer.pk,
            "courier": courier.pk,
            "distance_km": 4.0,
            "weight": 2.0,
            "goods_sum": 750.0,
            "payment_is_online": True,
        },
    )
    assert response.status_code == 302
    created = Order.objects.get(goods_sum=750.0)
    assert created.user == user


def test_manager_group_and_context_processor(
    client, authenticated_client, user
):
    """Проверяет группу с правами, пользовательское право и is_manager в шаблоне."""
    content_type = ContentType.objects.get_for_model(Order)
    change_perm = Permission.objects.get(
        codename="change_order", content_type=content_type
    )
    cancel_perm = Permission.objects.get(
        codename="cancel_order", content_type=content_type
    )
    group = Group.objects.create(name="Менеджеры заказов")
    group.permissions.add(change_perm, cancel_perm)
    user.groups.add(group)

    user.refresh_from_db()
    assert user.has_perm("orders.change_order")
    assert user.has_perm("orders.cancel_order")

    resp = authenticated_client.get(reverse("homepage:index"))
    assert resp.status_code == 200
    assert resp.context["is_manager"] is True
    assert "Менеджер" in resp.content.decode()
