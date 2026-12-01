"""Общие вспомогательные классы для представлений проекта."""


class DataMixin:
    """Миксин для общих параметров контекста и пагинации в CBV."""

    title_page: str | None = None
    paginate_by: int = 5
    extra_context: dict = {}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.extra_context = dict(self.extra_context)
        if self.title_page:
            self.extra_context["title"] = self.title_page

    def get_mixin_context(self, context: dict, **kwargs) -> dict:
        """Дополнить словарь контекста переданными именованными аргументами."""
        context.update(kwargs)
        return context
