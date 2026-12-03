from django.contrib.auth.decorators import login_not_required
from django.urls import path

from . import views

publica = login_not_required

urlpatterns = [
    path("", views.index, name="index"),
    path("entrar/", publica(views.Entrar.as_view()), name="login"),
    path("cadastro/", views.cadastro, name="cadastro"),
    path("sair/", views.sair, name="sair"),
    path("recuperar-senha/", publica(views.RecuperarSenha.as_view()), name="recuperar_senha"),
    path("recuperar-senha/enviado/", publica(views.RecuperarEnviado.as_view()), name="recuperar_enviado"),
    path("recuperar-senha/<uidb64>/<token>/", publica(views.NovaSenha.as_view()), name="nova_senha"),
    path("recuperar-senha/concluido/", publica(views.NovaSenhaOk.as_view()), name="nova_senha_ok"),
    path("conta/", views.conta, name="conta"),
    path("conta/senha/", views.alterar_senha, name="alterar_senha"),
]
