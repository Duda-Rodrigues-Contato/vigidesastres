from datetime import date, datetime, timedelta

import pytest

from apps.alertas.models import AcaoResposta, Alerta
from apps.fontes.repositorios import conexao
from apps.relatorios import servicos

HOJE = date.today()


@pytest.fixture
def banco(cliente, monkeypatch):
    b = cliente["teste"]
    monkeypatch.setattr(conexao, "banco", lambda: b)
    ontem = datetime.combine(HOJE - timedelta(days=1), datetime.min.time())
    b["gold_chuva_distrito_hora"].insert_many([
        {"distrito_codigo": 1, "hora": ontem + timedelta(hours=15), "chuva_media_mm": 10.0},
        {"distrito_codigo": 1, "hora": ontem + timedelta(hours=16), "chuva_media_mm": 5.0},
        {"distrito_codigo": 3, "hora": ontem + timedelta(hours=15), "chuva_media_mm": 2.0}])
    b["gold_arbovirose_semana_cidade"].insert_one(
        {"se": 1, "semana": 1, "ano": HOJE.year, "inicio": datetime.combine(HOJE - timedelta(days=3), datetime.min.time()),
         "fim": datetime.combine(HOJE + timedelta(days=3), datetime.min.time()), "notificados": 40, "estimados": 55.4,
         "por_doenca": {"dengue": 50, "chikungunya": 5}, "nivel_nome": "Amarelo"})
    return b


def _alerta(distrito, nivel="ALTO", chave=None):
    return Alerta.objects.create(titulo=f"Chuva forte {distrito}", tipo="Chuva", nivel=nivel, distrito=distrito,
                                 motivo="teste", chave=chave or f"{distrito}-{nivel}")


@pytest.mark.django_db
def test_relatorio_conta_os_dados_reais_do_periodo(banco):
    _alerta("DS I"), _alerta("DS I", "MÉDIO"), _alerta("DS III")
    AcaoResposta.objects.create(nome="Vistoria", equipe="Vigilância", distrito="DS I", data=HOJE, status="concluida")
    AcaoResposta.objects.create(nome="Antiga", distrito="DS I", data=HOJE - timedelta(days=90))  # fora do período
    r = servicos.montar(HOJE - timedelta(days=6), HOJE, "Todos os distritos")
    assert r["alertas"]["total"] == 3 and r["alertas"]["alto"] == 2 and r["alertas"]["por_distrito"]["DS I"] == 2
    assert r["acoes"]["total"] == 1 and r["acoes"]["concluidas"] == 1 and r["acoes"]["equipes"] == 1
    assert r["casos"]["notificados"] == 40 and r["casos"]["estimados"] == 55 and list(r["casos"]["por_doenca"]) == ["dengue", "chikungunya"]
    assert r["chuva"]["por_distrito"]["DS I"] == 15.0 and r["chuva"]["maior_distrito"] == "DS I"
    assert r["chuva"]["por_distrito"]["DS VIII"] == 0 and "CEMADEN" in r["chuva"]["fonte"]


@pytest.mark.django_db
def test_relatorio_de_um_distrito_filtra_alertas_e_acoes(banco):
    _alerta("DS I"), _alerta("DS III")
    r = servicos.montar(HOJE - timedelta(days=6), HOJE, "DS III")
    assert r["distrito"] == "DS III" and r["alertas"]["total"] == 1 and r["alertas"]["recentes"][0]["distrito"] == "DS III"
    assert r["chuva"]["do_distrito"] == 2.0


@pytest.mark.django_db
def test_periodo_sem_dados_nao_quebra(banco):
    r = servicos.montar(date(2019, 1, 1), date(2019, 1, 7), "Todos os distritos")
    assert r["alertas"]["total"] == 0 and r["acoes"]["total"] == 0 and r["casos"] is None and r["chuva"] is None


def test_api_valida_o_periodo(client):
    assert client.get("/api/relatorio/?inicio=x&fim=y").status_code == 400
    assert client.get("/api/relatorio/?inicio=2026-05-10&fim=2026-05-01").status_code == 400
    futuro = (HOJE + timedelta(days=2)).isoformat()
    assert client.get(f"/api/relatorio/?inicio={HOJE.isoformat()}&fim={futuro}").status_code == 400
    assert client.get("/api/relatorio/?inicio=2020-01-01&fim=2022-01-01").status_code == 400


def test_api_devolve_o_relatorio(client, banco):
    _alerta("DS II")
    r = client.get(f"/api/relatorio/?inicio={(HOJE - timedelta(days=29)).isoformat()}&fim={HOJE.isoformat()}&distrito=DS II")
    assert r.status_code == 200 and r.json()["alertas"]["total"] == 1


def test_api_exige_login(anonimo):
    assert anonimo.get("/api/relatorio/?inicio=2026-01-01&fim=2026-01-02").status_code == 302


def test_tela_sem_numeros_fixos(client):
    html = client.get("/relatorios/").content.decode()
    assert f'value="{HOJE.isoformat()}"' in html and "DS VIII" in html and "sem fonte" in html
    assert ">142<" not in html and "relatorios/relatorios.js" in html
