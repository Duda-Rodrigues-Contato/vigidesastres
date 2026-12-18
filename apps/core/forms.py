"""Formulários de acesso: entrar, criar conta, recuperar senha e editar o perfil."""

from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
)

from . import limites
from .models import Perfil

User = get_user_model()


class EstiloCampos:
    """Aplica a classe visual `campo` a todos os widgets (o CSS fica em core/auth.css)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            if not isinstance(campo.widget, forms.CheckboxInput):
                campo.widget.attrs.setdefault("class", "campo")


def _separar_nome(nome):
    partes = nome.split(maxsplit=1) or [""]
    return partes[0], (partes[1] if len(partes) > 1 else "")


MSG_MUITAS_TENTATIVAS = ("Muitas tentativas de entrar sem sucesso. Aguarde 15 minutos e tente de novo, "
                         "ou use \"Esqueci a senha\".")


def _resolver_identificador(identificador):
    """O nome de usuário a partir do que foi digitado: primeiro o usuário exato, depois o e-mail.

    Nessa ordem, ninguém consegue "sequestrar" o login de outra conta pondo no próprio e-mail
    o nome de usuário dela.
    """
    identificador = (identificador or "").strip()
    usuario = User.objects.filter(**{f"{User.USERNAME_FIELD}__iexact": identificador}).first()
    if usuario is None and "@" in identificador:
        usuario = User.objects.filter(email__iexact=identificador).first()
    return usuario.get_username() if usuario else identificador


class AdminEntrarForm(AdminAuthenticationForm):
    """Login do /admin/ com o mesmo limite de tentativas do /entrar/."""

    def clean(self):
        if limites.login_bloqueado(self.request, self.cleaned_data.get("username")):
            raise forms.ValidationError(MSG_MUITAS_TENTATIVAS, code="bloqueado")
        return super().clean()


class EntrarForm(EstiloCampos, AuthenticationForm):
    username = forms.CharField(
        label="E-mail ou usuário",
        widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username",
                                      "placeholder": "seu.nome@recife.pe.gov.br"}),
    )
    password = forms.CharField(
        label="Senha", strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password", "placeholder": "••••••••"}),
    )
    lembrar = forms.BooleanField(label="Manter conectado", required=False, initial=True)

    error_messages = {
        "invalid_login": "E-mail ou senha incorretos. Confira e tente de novo.",
        "inactive": "Esta conta está desativada. Fale com a coordenação.",
        "pendente": "Seu cadastro ainda aguarda aprovação da coordenação. Você poderá entrar assim que ele for aprovado.",
    }

    def clean(self):
        # Aceita o e-mail no lugar do usuário: no cadastro, o usuário é o próprio e-mail,
        # mas contas criadas pelo admin podem ter outro nome de usuário.
        if self.cleaned_data.get("username"):
            self.cleaned_data["username"] = _resolver_identificador(self.cleaned_data["username"])
        if limites.login_bloqueado(self.request, self.cleaned_data.get("username")):
            raise forms.ValidationError(MSG_MUITAS_TENTATIVAS, code="bloqueado")
        try:
            return super().clean()
        except forms.ValidationError:
            self._avisar_se_pendente()
            raise

    def _avisar_se_pendente(self):
        # O ModelBackend recusa conta inativa como se a senha estivesse errada. Para quem acertou
        # a senha de um cadastro ainda não aprovado, explica o motivo. Só com a senha certa, para
        # não revelar quais e-mails têm conta.
        nome = self.cleaned_data.get("username")
        senha = self.cleaned_data.get("password")
        usuario = User.objects.filter(**{User.USERNAME_FIELD: nome}).first() if nome else None
        if usuario and not usuario.is_active and senha and usuario.check_password(senha):
            raise forms.ValidationError(self.error_messages["pendente"], code="pendente")


class CadastroForm(EstiloCampos, forms.Form):
    nome = forms.CharField(label="Nome completo", max_length=150,
                           widget=forms.TextInput(attrs={"autocomplete": "name", "placeholder": "Maria da Silva"}))
    email = forms.EmailField(label="E-mail institucional",
                             widget=forms.EmailInput(attrs={"autocomplete": "email",
                                                            "placeholder": "maria.silva@recife.pe.gov.br"}))
    cargo = forms.ChoiceField(label="Cargo / função", choices=[("", "Selecione…"), *Perfil.Cargo.choices])
    unidade = forms.ChoiceField(label="Unidade de lotação", choices=[("", "Selecione…"), *Perfil.UNIDADES])
    telefone = forms.CharField(label="Telefone (opcional)", required=False, max_length=20,
                               widget=forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel",
                                                             "placeholder": "(81) 99999-9999", "data-mascara": "telefone"}))
    senha1 = forms.CharField(label="Senha", strip=False,
                             widget=forms.PasswordInput(attrs={"autocomplete": "new-password", "data-forca": "1",
                                                               "placeholder": "Mínimo de 8 caracteres"}))
    senha2 = forms.CharField(label="Confirme a senha", strip=False,
                             widget=forms.PasswordInput(attrs={"autocomplete": "new-password", "data-confirma": "id_senha1",
                                                               "placeholder": "Repita a senha"}))
    termos = forms.BooleanField(label="Li e aceito os termos de uso",
                                error_messages={"required": "É preciso aceitar os termos de uso para criar a conta."})

    def clean_nome(self):
        nome = " ".join(self.cleaned_data["nome"].split())
        if len(nome.split()) < 2:
            raise forms.ValidationError("Informe nome e sobrenome.")
        return nome

    def clean_email(self):
        # E-mail já cadastrado não vira erro na tela: a resposta é a mesma de um cadastro novo,
        # para o formulário não servir para descobrir quem tem conta. A view só não cria nada.
        email = self.cleaned_data["email"].strip().lower()
        self.email_ja_existe = (User.objects.filter(email__iexact=email).exists()
                                or User.objects.filter(username__iexact=email).exists())
        return email

    def clean(self):
        dados = super().clean()
        senha1, senha2 = dados.get("senha1"), dados.get("senha2")
        if senha1 and senha2 and senha1 != senha2:
            self.add_error("senha2", "As senhas não conferem.")
        elif senha1:
            primeiro, resto = _separar_nome(dados.get("nome") or "")
            provisorio = User(username=dados.get("email") or "", email=dados.get("email") or "",
                              first_name=primeiro, last_name=resto)
            try:
                password_validation.validate_password(senha1, provisorio)
            except forms.ValidationError as erro:
                self.add_error("senha1", erro)
        return dados

    def save(self):
        # A conta nasce inativa: só entra depois que um administrador aprovar no /admin/.
        d = self.cleaned_data
        primeiro, resto = _separar_nome(d["nome"])
        usuario = User.objects.create_user(username=d["email"], email=d["email"], password=d["senha1"],
                                           first_name=primeiro, last_name=resto, is_active=False)
        Perfil.objects.create(usuario=usuario, cargo=d["cargo"], unidade=d["unidade"], telefone=d["telefone"])
        return usuario


class ContaForm(EstiloCampos, forms.Form):
    nome = forms.CharField(label="Nome completo", max_length=150)
    email = forms.EmailField(label="E-mail")
    cargo = forms.ChoiceField(label="Cargo / função", choices=Perfil.Cargo.choices)
    unidade = forms.ChoiceField(label="Unidade de lotação", choices=Perfil.UNIDADES)
    telefone = forms.CharField(label="Telefone", required=False, max_length=20,
                               widget=forms.TextInput(attrs={"data-mascara": "telefone", "inputmode": "tel"}))
    senha_atual = forms.CharField(label="Senha atual (só para trocar o e-mail)", required=False, strip=False,
                                  widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def __init__(self, *args, usuario, **kwargs):
        self.usuario = usuario
        perfil = getattr(usuario, "perfil", None)
        kwargs.setdefault("initial", {
            "nome": usuario.get_full_name(), "email": usuario.email,
            "cargo": perfil.cargo if perfil else Perfil.Cargo.OUTRO,
            "unidade": perfil.unidade if perfil else "sms",
            "telefone": perfil.telefone if perfil else "",
        })
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        outros = User.objects.exclude(pk=self.usuario.pk)
        if outros.filter(email__iexact=email).exists() or outros.filter(username__iexact=email).exists():
            raise forms.ValidationError("Este e-mail já está em uso por outra conta.")
        return email

    def clean(self):
        # Trocar o e-mail muda para onde vai a recuperação de senha: pede a senha atual,
        # para uma sessão esquecida aberta não virar a conta de outra pessoa.
        dados = super().clean()
        email = dados.get("email")
        if email and email != (self.usuario.email or "").lower():
            if not self.usuario.check_password(dados.get("senha_atual") or ""):
                self.add_error("senha_atual", "Para trocar o e-mail, informe a sua senha atual.")
        return dados

    def save(self):
        d, u = self.cleaned_data, self.usuario
        u.first_name, u.last_name = _separar_nome(d["nome"])
        u.email = d["email"]
        u.save(update_fields=["first_name", "last_name", "email"])
        Perfil.objects.update_or_create(usuario=u, defaults={
            "cargo": d["cargo"], "unidade": d["unidade"], "telefone": d["telefone"]})
        return u


class RecuperarSenhaForm(EstiloCampos, PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].label = "E-mail cadastrado"
        self.fields["email"].widget.attrs["placeholder"] = "seu.nome@recife.pe.gov.br"


class NovaSenhaForm(EstiloCampos, SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].widget.attrs["data-forca"] = "1"
        self.fields["new_password2"].widget.attrs["data-confirma"] = "id_new_password1"


class AlterarSenhaForm(EstiloCampos, PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].widget.attrs["data-forca"] = "1"
        self.fields["new_password2"].widget.attrs["data-confirma"] = "id_new_password1"
