"""Контекстные процессоры приложения пользователей."""


def navigation_context(request):
    """Передаёт признак менеджера заказов во все шаблоны."""
    return {
        "is_manager": (
            request.user.is_authenticated
            and request.user.has_perm("orders.change_order")
        ),
    }
