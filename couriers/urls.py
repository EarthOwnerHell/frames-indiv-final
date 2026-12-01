from django.urls import path

from . import views

app_name = "couriers"

urlpatterns = [
    path("", views.CourierListView.as_view(), name="couriers"),
    path("available/", views.AvailableCouriersView.as_view(), name="available"),
    path(
        "<int:courier_id>/",
        views.CourierDetailView.as_view(),
        name="courier_detail",
    ),
]
