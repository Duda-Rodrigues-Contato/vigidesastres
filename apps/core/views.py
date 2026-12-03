"""Página inicial e telas de acesso (entrar, criar conta, recuperar senha, minha conta)."""

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from .forms import AlterarSenhaForm, CadastroForm, ContaForm, EntrarForm, NovaSenhaForm, RecuperarSenhaForm


def index(request):
    # A raiz leva direto ao painel (quem não entrou cai antes na tela de login).
    return redirect("dashboard")


class Entrar(auth_views.LoginView):
    template_name = "core/auth/entrar.html"
    authentication_form = EntrarForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        resposta = super().form_valid(form)
        if not form.cleaned_data.get("lembrar"):
            self.request.session.set_expiry(0)  # expira ao fechar o navegador
        nome = self.request.user.first_name or self.request.user.get_username()
        messages.success(self.request, f"Bem-vindo(a), {nome}!")
        return resposta


@login_not_required
def cadastro(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = CadastroForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, f"Conta criada com sucesso. Bem-vindo(a) ao Sentinela, {usuario.first_name}!")
        return redirect("dashboard")
    return render(request, "core/auth/cadastro.html", {"form": form})


@require_POST
def sair(request):
    logout(request)
    messages.info(request, "Você saiu do Sentinela. Até logo!")
    return redirect("login")


class RecuperarSenha(auth_views.PasswordResetView):
    template_name = "core/auth/recuperar.html"
    form_class = RecuperarSenhaForm
    email_template_name = "core/auth/email_recuperar.txt"
    subject_template_name = "core/auth/email_recuperar_assunto.txt"
    success_url = reverse_lazy("recuperar_enviado")


class RecuperarEnviado(auth_views.PasswordResetDoneView):
    template_name = "core/auth/recuperar_enviado.html"


class NovaSenha(auth_views.PasswordResetConfirmView):
    template_name = "core/auth/nova_senha.html"
    form_class = NovaSenhaForm
    success_url = reverse_lazy("nova_senha_ok")


class NovaSenhaOk(auth_views.PasswordResetCompleteView):
    template_name = "core/auth/nova_senha_ok.html"


def conta(request):
    form = ContaForm(request.POST or None, usuario=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Dados atualizados.")
        return redirect("conta")
    return render(request, "core/conta.html", {"form": form, "perfil": getattr(request.user, "perfil", None)})


def alterar_senha(request):
    form = AlterarSenhaForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        update_session_auth_hash(request, form.save())  # não desloga quem trocou a senha
        messages.success(request, "Senha alterada com sucesso.")
        return redirect("conta")
    return render(request, "core/alterar_senha.html", {"form": form})
