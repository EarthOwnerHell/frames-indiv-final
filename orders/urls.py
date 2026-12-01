from django.urls import path

from . import views

app_name = "orders"

urlpatterns = [
    path("", views.OrderListView.as_view(), name="orders"),
    path("create/", views.OrderCreateView.as_view(), name="order_create"),
    path("statistics/", views.OrderStatisticsView.as_view(), name="statistics"),
    path(
        "<int:order_id>/",
        views.OrderDetailView.as_view(),
        name="order_detail",
    ),
    path(
        "<int:order_id>/edit/",
        views.OrderUpdateView.as_view(),
        name="order_update",
    ),
]
