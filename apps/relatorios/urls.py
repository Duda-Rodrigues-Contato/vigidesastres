from django.urls import path

from . import views

urlpatterns = [
    path("relatorios/", views.relatorios_view, name="relatorios"),
    path("api/relatorio/", views.api_relatorio, name="api_relatorio"),
]
