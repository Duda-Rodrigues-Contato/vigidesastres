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


def test_cadastro_cria_conta_inativa_e_nao_entra(anonimo):
    r = anonimo.post("/cadastro/", CADASTRO)
    assert r.status_code == 302 and r.url == "/entrar/"
    u = User.objects.get(email="maria.silva@recife.pe.gov.br")
    assert (u.first_name, u.last_name, u.perfil.cargo, u.perfil.unidade) == ("Maria", "da Silva", "tecnico", "ds3")
    assert not u.is_active and not u.is_staff and not u.is_superuser
    assert anonimo.get("/conta/").status_code == 302   # não ficou logada
    assert "aprovar" in anonimo.get("/entrar/").content.decode()


def test_cadastro_pendente_nao_entra_e_ve_o_motivo(anonimo):
    anonimo.post("/cadastro/", CADASTRO)
    r = anonimo.post("/entrar/", {"username": "maria.silva@recife.pe.gov.br", "password": "Chuva-Forte-2026"})
    assert r.status_code == 200 and "aguarda aprovação" in r.content.decode()
    assert anonimo.get("/dashboard/").status_code == 302


def test_cadastro_pendente_com_senha_errada_nao_revela_a_conta(anonimo):
    anonimo.post("/cadastro/", CADASTRO)
    r = anonimo.post("/entrar/", {"username": "maria.silva@recife.pe.gov.br", "password": "errada"})
    html = r.content.decode()
    assert "E-mail ou senha incorretos" in html and "aguarda aprovação" not in html


def test_cadastro_aprovado_no_admin_consegue_entrar(anonimo, admin_client):
    anonimo.post("/cadastro/", CADASTRO)
    u = User.objects.get(email="maria.silva@recife.pe.gov.br")
    admin_client.post("/admin/auth/user/", {"action": "aprovar_cadastros", "_selected_action": [u.pk]})
    u.refresh_from_db()
    assert u.is_active
    r = anonimo.post("/entrar/", {"username": "maria.silva@recife.pe.gov.br", "password": "Chuva-Forte-2026"})
    assert r.status_code == 302 and r.url == "/dashboard/"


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


def test_cadastro_com_email_repetido_responde_igual_e_nao_cria_conta(anonimo, maria):
    novo = anonimo.post("/cadastro/", CADASTRO)
    repetido = anonimo.post("/cadastro/", {**CADASTRO, "email": "MARIA@recife.pe.gov.br"})
    assert (repetido.status_code, repetido.url) == (novo.status_code, novo.url) == (302, "/entrar/")
    assert User.objects.filter(email__iexact="maria@recife.pe.gov.br").count() == 1
    maria.refresh_from_db()
    assert maria.check_password("Chuva-Forte-2026")  # a conta antiga não foi mexida


def test_cadastro_tem_limite_por_ip(anonimo):
    for i in range(5):
        anonimo.post("/cadastro/", {**CADASTRO, "email": f"pessoa{i}@recife.pe.gov.br"})
    r = anonimo.post("/cadastro/", {**CADASTRO, "email": "mais.uma@recife.pe.gov.br"})
    assert r.status_code == 429 and not User.objects.filter(email="mais.uma@recife.pe.gov.br").exists()


def test_login_bloqueia_depois_de_5_falhas_mesmo_com_a_senha_certa(anonimo, maria):
    for _ in range(5):
        anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "errada"})
    r = anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "Chuva-Forte-2026"})
    assert r.status_code == 200 and "Muitas tentativas" in r.content.decode()
    assert anonimo.get("/dashboard/").status_code == 302


def test_login_por_usuario_ou_email_conta_as_falhas_juntas(anonimo, maria):
    for i in range(5):
        anonimo.post("/entrar/", {"username": "MARIA@recife.pe.gov.br" if i % 2 else "maria@recife.pe.gov.br",
                                  "password": "errada"})
    r = anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "Chuva-Forte-2026"})
    assert "Muitas tentativas" in r.content.decode()


def test_login_certo_zera_as_falhas(anonimo, maria):
    for _ in range(4):
        anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "errada"})
    assert anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "Chuva-Forte-2026"}).status_code == 302
    anonimo.post("/sair/")
    anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "errada"})
    assert anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "Chuva-Forte-2026"}).status_code == 302


def test_login_do_admin_tambem_tem_limite(anonimo, django_user_model):
    django_user_model.objects.create_superuser("chefe", "chefe@recife.pe.gov.br", "Senha-Do-Chefe-2026")
    for _ in range(5):
        anonimo.post("/admin/login/", {"username": "chefe", "password": "errada"})
    r = anonimo.post("/admin/login/?next=/admin/", {"username": "chefe", "password": "Senha-Do-Chefe-2026",
                                                    "next": "/admin/"})
    assert r.status_code == 200 and "Muitas tentativas" in r.content.decode()
    assert anonimo.get("/admin/").status_code == 302


def test_email_de_outra_conta_igual_ao_usuario_nao_sequestra_o_login(anonimo, maria, django_user_model):
    # conta criada no admin com usuário em forma de e-mail diferente do e-mail atual
    joao = django_user_model.objects.create_user("joao@recife.pe.gov.br", "joao.novo@recife.pe.gov.br", "Senha-Do-Joao-2026")
    anonimo.force_login(maria)
    r = anonimo.post("/conta/", {"nome": "Maria Silva", "email": "joao@recife.pe.gov.br", "cargo": "gestor",
                                 "unidade": "sms", "telefone": "", "senha_atual": "Chuva-Forte-2026"})
    assert "email" in r.context["form"].errors
    anonimo.post("/sair/")
    # e mesmo que o e-mail de alguém coincida com o usuário de outro, o usuário exato vence
    django_user_model.objects.filter(pk=maria.pk).update(email="joao@recife.pe.gov.br")
    r = anonimo.post("/entrar/", {"username": "joao@recife.pe.gov.br", "password": "Senha-Do-Joao-2026"})
    assert r.status_code == 302 and int(anonimo.session["_auth_user_id"]) == joao.pk


def test_trocar_email_pede_a_senha_atual(anonimo, maria):
    anonimo.force_login(maria)
    dados = {"nome": "Maria Silva", "email": "maria.nova@recife.pe.gov.br", "cargo": "gestor", "unidade": "sms",
             "telefone": ""}
    r = anonimo.post("/conta/", dados)
    assert "senha_atual" in r.context["form"].errors
    r = anonimo.post("/conta/", {**dados, "senha_atual": "errada"})
    assert "senha_atual" in r.context["form"].errors
    maria.refresh_from_db()
    assert maria.email == "maria@recife.pe.gov.br"
    assert anonimo.post("/conta/", {**dados, "senha_atual": "Chuva-Forte-2026"}).url == "/conta/"
    maria.refresh_from_db()
    assert maria.email == "maria.nova@recife.pe.gov.br"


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


def test_bloqueio_acaba_15_minutos_depois_da_primeira_falha(anonimo, maria, monkeypatch):
    from apps.core import limites
    agora = [1_000_000.0]
    monkeypatch.setattr(limites, "_agora", lambda: agora[0])
    for _ in range(5):
        anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "errada"})
    agora[0] += 14 * 60  # continuar errando perto do fim não estica o bloqueio
    anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "errada"})
    agora[0] += 2 * 60
    r = anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "Chuva-Forte-2026"})
    assert r.status_code == 302


def test_ip_atras_de_proxy_vem_do_ultimo_x_forwarded_for(settings, rf):
    from apps.core import limites
    pedido = rf.get("/", REMOTE_ADDR="10.0.0.1", HTTP_X_FORWARDED_FOR="1.2.3.4, 200.1.1.1")
    assert limites._ip(pedido) == "10.0.0.1"
    settings.CONFIAR_X_FORWARDED_FOR = True
    assert limites._ip(pedido) == "200.1.1.1"


@pytest.mark.django_db(transaction=True)
def test_limite_funciona_com_o_cache_no_banco_de_producao(anonimo, maria, settings, monkeypatch):
    """Em produção o cache é o DatabaseCache: o bloqueio vale e a janela não renova a cada falha."""
    from django.core.cache import caches
    from django.core.management import call_command
    from apps.core import limites
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache",
                                   "LOCATION": "cache_teste"}}
    assert "DatabaseCache" in type(caches["default"]).__name__
    call_command("createcachetable", verbosity=0)
    agora = [1_000_000.0]
    monkeypatch.setattr(limites, "_agora", lambda: agora[0])
    for _ in range(5):
        anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "errada"})
    r = anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "Chuva-Forte-2026"})
    assert "Muitas tentativas" in r.content.decode()
    agora[0] += 16 * 60
    assert anonimo.post("/entrar/", {"username": "maria@recife.pe.gov.br", "password": "Chuva-Forte-2026"}).status_code == 302
