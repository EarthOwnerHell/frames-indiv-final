from django.urls import path

from . import views

app_name = "homepage"

urlpatterns = [
    path("", views.HomePageView.as_view(), name="index"),
    path("health/", views.health, name="health"),
]
