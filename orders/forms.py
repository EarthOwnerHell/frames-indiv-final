"""Формы фильтрации и создания/редактирования заказов."""

from django import forms

from .models import Order


class OrderFilterForm(forms.Form):
    """Форма фильтрации списка заказов."""

    STATUS_CHOICES = [
        ("", "Все статусы"),
        ("waiting", "Ожидает курьера"),
        ("assigned", "Передан курьеру"),
        ("cancelled", "Отменён"),
    ]

    q = forms.CharField(
        label="Поиск",
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Клиент или курьер",
            }
        ),
    )
    status = forms.ChoiceField(
        label="Статус",
        choices=STATUS_CHOICES,
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )


class OrderForm(forms.ModelForm):
    """Форма создания и редактирования заказа."""

    class Meta:
        model = Order
        fields = [
            "customer",
            "courier",
            "distance_km",
            "weight",
            "goods_sum",
            "payment_is_online",
            "is_cancelled",
        ]
        widgets = {
            "customer": forms.Select(attrs={"class": "form-select"}),
            "courier": forms.Select(attrs={"class": "form-select"}),
            "distance_km": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.1", "min": "0.1"}
            ),
            "weight": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.1", "min": "0.1"}
            ),
            "goods_sum": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": "0"}
            ),
            "payment_is_online": forms.CheckboxInput(
                attrs={"class": "form-check-input"}
            ),
            "is_cancelled": forms.CheckboxInput(
                attrs={"class": "form-check-input"}
            ),
        }

    def clean_distance_km(self) -> float:
        value = self.cleaned_data["distance_km"]
        if value <= 0:
            raise forms.ValidationError("Расстояние должно быть больше нуля.")
        return value

    def clean_weight(self) -> float:
        value = self.cleaned_data["weight"]
        if value <= 0:
            raise forms.ValidationError("Вес заказа должен быть больше нуля.")
        return value

    def clean_goods_sum(self) -> float:
        value = self.cleaned_data["goods_sum"]
        if value < 0:
            raise forms.ValidationError(
                "Сумма товаров не может быть отрицательной."
            )
        return value
