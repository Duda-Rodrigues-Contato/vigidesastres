"""Formulários de acesso: entrar, criar conta, recuperar senha e editar o perfil."""

from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
)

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
    }

    def clean(self):
        # Aceita o e-mail no lugar do usuário: no cadastro, o usuário é o próprio e-mail,
        # mas contas criadas pelo admin podem ter outro nome de usuário.
        identificador = (self.cleaned_data.get("username") or "").strip()
        if "@" in identificador:
            usuario = User.objects.filter(email__iexact=identificador).first()
            if usuario:
                self.cleaned_data["username"] = usuario.get_username()
        return super().clean()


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
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
            raise forms.ValidationError("Já existe uma conta com este e-mail. Tente entrar ou recuperar a senha.")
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
        d = self.cleaned_data
        primeiro, resto = _separar_nome(d["nome"])
        usuario = User.objects.create_user(username=d["email"], email=d["email"], password=d["senha1"],
                                           first_name=primeiro, last_name=resto)
        Perfil.objects.create(usuario=usuario, cargo=d["cargo"], unidade=d["unidade"], telefone=d["telefone"])
        return usuario


class ContaForm(EstiloCampos, forms.Form):
    nome = forms.CharField(label="Nome completo", max_length=150)
    email = forms.EmailField(label="E-mail")
    cargo = forms.ChoiceField(label="Cargo / função", choices=Perfil.Cargo.choices)
    unidade = forms.ChoiceField(label="Unidade de lotação", choices=Perfil.UNIDADES)
    telefone = forms.CharField(label="Telefone", required=False, max_length=20,
                               widget=forms.TextInput(attrs={"data-mascara": "telefone", "inputmode": "tel"}))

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
        if User.objects.filter(email__iexact=email).exclude(pk=self.usuario.pk).exists():
            raise forms.ValidationError("Este e-mail já está em uso por outra conta.")
        return email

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
