import re

import pytest
from django.contrib.auth import get_user_model
from django.core import mail

from apps.core.models import Perfil

User = get_user_model()

CADASTRO = {"nome": "Maria da Silva", "email": "Maria.Silva@recife.pe.gov.br", "cargo": "tecnico", "unidade": "ds3",
            "telefone": "(81) 99999-0000", "senha1": "Chuva-Forte-2026", "senha2": "Chuva-Forte-2026", "termos": "on"}


@pytest.fixture
def maria(db):
    u = User.objects.create_user("maria@recife.pe.gov.br", "maria@recife.pe.gov.br", "Chuva-Forte-2026", first_name="Maria")
    Perfil.objects.create(usuario=u, cargo="gestor", unidade="sms")
    return u


def test_quem_nao_entrou_vai_para_o_login(anonimo):
    for url in ["/", "/dashboard/", "/mapa/", "/api/distritos/", "/conta/"]:
        r = anonimo.get(url)
        assert r.status_code == 302 and r.url.startswith("/entrar/?next="), url


def test_telas_publicas_abrem_sem_login(anonimo):
    for url, trecho in [("/entrar/", "Bem-vindo(a) de volta"), ("/cadastro/", "Crie sua conta"),
                        ("/recuperar-senha/", "Esqueceu a senha?"), ("/recuperar-senha/enviado/", "Verifique seu e-mail")]:
        r = anonimo.get(url)
        assert r.status_code == 200 and trecho in r.content.decode(), url


def test_cadastro_cria_usuario_perfil_e_ja_entra(anonimo):
    r = anonimo.post("/cadastro/", CADASTRO)
    assert r.status_code == 302 and r.url == "/dashboard/"
    u = User.objects.get(email="maria.silva@recife.pe.gov.br")
    assert (u.first_name, u.last_name, u.perfil.cargo, u.perfil.unidade) == ("Maria", "da Silva", "tecnico", "ds3")
    assert anonimo.get("/conta/").status_code == 200


@pytest.mark.parametrize("mudanca, campo", [
    ({"senha2": "outra-senha-qualquer"}, "senha2"),
    ({"senha1": "123", "senha2": "123"}, "senha1"),
    ({"nome": "Maria"}, "nome"),
    ({"termos": ""}, "termos"),
    ({"cargo": ""}, "cargo"),
])
def test_cadastro_recusa_dados_invalidos(anonimo, mudanca, campo):
    r = anonimo.post("/cadastro/", {**CADASTRO, **mudanca})
    assert r.status_code == 200 and campo in r.context["form"].errors
    assert not User.objects.exists()


def test_cadastro_recusa_email_repetido(anonimo, maria):
    r = anonimo.post("/cadastro/", {**CADASTRO, "email": "MARIA@recife.pe.gov.br"})
    assert "email" in r.context["form"].errors


def test_entra_com_email_em_qualquer_caixa(anonimo, maria):
    r = anonimo.post("/entrar/", {"username": "Maria@Recife.pe.gov.br", "password": "Chuva-Forte-2026", "lembrar": "on"})
    assert r.status_code == 302 and r.url == "/dashboard/"
    assert not anonimo.session.get_expire_at_browser_close()
    assert "Bem-vindo(a), Maria!" in anonimo.get("/dashboard/").content.decode()


def test_sem_lembrar_a_sessao_acaba_ao_fechar_o_navegador(anonimo, maria):
    anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "Chuva-Forte-2026"})
    assert anonimo.session.get_expire_at_browser_close()


def test_senha_errada_mostra_aviso(anonimo, maria):
    r = anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "errada"})
    assert r.status_code == 200 and "E-mail ou senha incorretos" in r.content.decode()


def test_volta_para_a_pagina_pedida_depois_do_login(anonimo, maria):
    r = anonimo.post("/entrar/?next=/mapa/", {"username": "maria@recife.pe.gov.br", "password": "Chuva-Forte-2026",
                                              "next": "/mapa/"})
    assert r.url == "/mapa/"


def test_sair_encerra_a_sessao(anonimo, maria):
    anonimo.force_login(maria)
    r = anonimo.post("/sair/")
    assert r.url == "/entrar/"
    assert anonimo.get("/dashboard/").status_code == 302


def test_recuperar_senha_ponta_a_ponta(anonimo, maria):
    anonimo.post("/recuperar-senha/", {"email": "maria@recife.pe.gov.br"})
    assert len(mail.outbox) == 1 and "Redefinição de senha" in mail.outbox[0].subject
    link = re.search(r"http://testserver(\S+)", mail.outbox[0].body).group(1)
    r = anonimo.get(link)  # o Django troca o token da URL pela sessão e redireciona
    r = anonimo.post(r.url, {"new_password1": "Mare-Alta-2026!", "new_password2": "Mare-Alta-2026!"})
    assert r.url == "/recuperar-senha/concluido/"
    maria.refresh_from_db()
    assert maria.check_password("Mare-Alta-2026!")


def test_minha_conta_edita_perfil(anonimo, maria):
    anonimo.force_login(maria)
    r = anonimo.post("/conta/", {"nome": "Maria José Souza", "email": "maria@recife.pe.gov.br", "cargo": "coordenador",
                                 "unidade": "ds5", "telefone": ""})
    assert r.url == "/conta/"
    maria.refresh_from_db()
    assert maria.get_full_name() == "Maria José Souza" and maria.perfil.unidade == "ds5"
    html = anonimo.get("/conta/").content.decode()
    assert "MS" in html and "Coordenador(a) de distrito" in html


def test_alterar_senha_mantem_logado(anonimo, maria):
    anonimo.force_login(maria)
    r = anonimo.post("/conta/senha/", {"old_password": "Chuva-Forte-2026", "new_password1": "Mare-Alta-2026!",
                                       "new_password2": "Mare-Alta-2026!"})
    assert r.url == "/conta/" and anonimo.get("/dashboard/").status_code == 200
