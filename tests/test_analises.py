from datetime import date, datetime, timedelta, timezone

import pytest

from apps.painel import analises

UTC = timezone.utc


def _hora(h):
    return datetime(2026, 11, 27, 12, tzinfo=UTC) + timedelta(hours=h)


def test_chuva_prevista_ordena_da_maior_para_a_menor():
    g = analises.chuva_prevista_distritos([{"distrito_codigo": 2, "distrito": "DS II", "chuva_prox_24h_mm": 60},
                                           {"distrito_codigo": 1, "distrito": "DS I", "chuva_prox_24h_mm": 1},
                                           {"distrito_codigo": 3, "distrito": "DS III", "chuva_prox_24h_mm": None}])
    assert g["distritos"] == ["DS II", "DS I"] and g["classes"] == ["Chuva muito forte", "Seco"]
    assert g["limiares"]["forte"] == 18.6 and analises.chuva_prevista_distritos([]) is None


def _hora(h):
    return datetime(2026, 11, 27, 12, tzinfo=UTC) + timedelta(hours=h)


def test_calor_todos_e_o_pior_distrito_com_pico_e_virada_de_dia():
    linhas = [{"distrito": d, "hora": _hora(h), "indice": i + h, "temperatura": 30, "umidade": 60}
              for d, i in (("DS I", 30), ("DS VI", 33)) for h in range(20)]
    g = analises.calor_48h(linhas)
    assert g["opcoes"][0] == "Todos" and len(g["series"]) == 9
    todos = g["series"]["Todos"]
    assert todos["indice"][0] == 33 and todos["distrito"][0] == "DS VI"
    assert todos["pico"]["valor"] == 52 and todos["pico"]["distrito"] == "DS VI"
    assert todos["quebras_dia"] == [15]                       # 12h UTC + 15 h = meia-noite em Recife
    assert g["series"]["DS II"]["pico"] is None


def test_chuva_3_dias_soma_por_dia_local():
    agora = datetime(2026, 11, 27, 12, tzinfo=UTC)          # 9h em Recife
    linhas = [{"distrito": "DS I", "hora": agora + timedelta(hours=h), "chuva": 1.0} for h in range(1, 40)]
    g = analises.chuva_3_dias(linhas, agora)
    hoje, amanha, depois = g["series"]["DS I"]["datasets"][0]["valores"]
    assert hoje == 15 and amanha == 24 and depois == 0       # 10h a 0h de hoje, 24 h de amanhã
    assert g["series"]["Todos"]["rotulos"][0] == "DS I" and len(g["series"]["Todos"]["datasets"]) == 3


def test_chuva_30_acumula_por_distrito_e_compara_com_o_normal():
    hoje = date(2026, 11, 27)
    leituras = [{"codestacao": "A", "hora": datetime(2026, 11, 20, 15), "chuva_mm": 25.0},
                {"codestacao": "B", "hora": datetime(2026, 11, 21, 15), "chuva_mm": 5.0}]
    normal = {(11, d): 1.0 for d in range(1, 31)} | {(10, d): 1.0 for d in range(1, 32)}
    g = analises.chuva_30_dias(leituras, {"A": "DS I", "B": "DS II"}, {"Todos": normal, "DS I": normal}, hoje)
    assert g["opcoes"] == ["Todos", "DS I", "DS II"]
    t = g["series"]["Todos"]
    assert t["total"] == 30.0 and t["total_normal"] == 30.0 and t["razao"] == 1.0
    assert t["fortes"].count(None) == 29                     # só o dia de 25 mm é chuva forte
    assert g["series"]["DS I"]["total"] == 25.0 and g["series"]["DS II"]["razao"] is None


def test_canal_endemico_quartis_e_zona_da_semana_atual():
    docs = [{"ano": a, "semana": s, "estimados": v} for a, v in ((2022, 10), (2023, 20), (2024, 30), (2025, 40))
            for s in range(1, 53)] + [{"ano": 2026, "semana": 1, "estimados": 100}]
    g = analises.canal_endemico(docs)
    assert g["mediana"][0] == 25 and g["q3"][0] < 100 and g["zona"] == "epidemia" and g["anos_base"] == "2022–2025"
    assert analises.canal_endemico(docs[:52] + docs[-1:]) is None   # menos de 3 anos de base


def test_alertas_por_tipo_filtram_por_distrito_e_incluem_os_da_cidade():
    hoje = date(2026, 11, 27)
    al = [{"distrito": "DS VII", "tipo": "Alagamento", "criado_em": datetime(2026, 11, 27, 13, tzinfo=UTC)},
          {"distrito": "DS II", "tipo": "Calor", "criado_em": datetime(2026, 11, 27, 13, tzinfo=UTC)},
          {"distrito": "Recife", "tipo": "Aviso INMET", "criado_em": datetime(2026, 11, 26, 13, tzinfo=UTC)}]
    ac = [{"distrito": "DS VII", "criado_em": datetime(2026, 11, 27, 15, tzinfo=UTC)}]
    g = analises.alertas_30_dias(al, ac, hoje)
    assert g["series"]["Todos"]["total"] == 3 and g["series"]["DS VII"]["total"] == 2
    nomes = {d["nome"]: d["valores"][-1] for d in g["series"]["DS VII"]["datasets"]}
    assert nomes == {"Chuva": 1, "INMET": 0} and g["series"]["DS VII"]["acoes"][-1] == 1


def test_noites_quentes_pegam_a_minima_entre_18h_e_6h():
    linhas = [{"distrito": "DS I", "hora": datetime(2026, 11, 27, 21, tzinfo=UTC) + timedelta(hours=h), "temperatura": 28 - h} for h in range(6)]
    g = analises.noites_quentes(linhas)     # 18h a 23h de 27/11 em Recife
    assert g["series"]["DS I"]["minima"] == [23] and g["series"]["Todos"]["minima"] == [23] and g["limiar"] == 26


def test_tempo_de_resposta_mediana_e_sem_acao():
    hoje = date(2026, 11, 27)
    base = datetime(2026, 11, 25, 12, tzinfo=UTC)
    al = [{"distrito": "DS I", "criado_em": base, "primeira_acao": base + timedelta(hours=2)},
          {"distrito": "DS I", "criado_em": base, "primeira_acao": base + timedelta(hours=6)},
          {"distrito": "DS II", "criado_em": base, "primeira_acao": None}]
    g = analises.tempo_resposta(al, hoje)
    assert g["series"]["Todos"]["mediana_h"][-1] == 4.0 and g["series"]["Todos"]["sem_acao"][-1] == 1
    assert g["series"]["DS II"]["mediana_h"][-1] is None


def test_indicadores_pegam_o_distrito_mais_quente():
    i = analises.indicadores(None, 2, 0, None, [{"distrito": "DS I", "indice_calor_max_24h_c": 34},
                                                 {"distrito": "DS VI", "indice_calor_max_24h_c": 42}])
    assert i["calor_max"] == 42 and i["calor_faixa"] == "Perigo" and i["calor_distrito"] == "DS VI"


@pytest.mark.django_db
def test_pagina_analises_tem_seletor_de_distrito(client, monkeypatch):
    calor = analises.calor_48h([{"distrito": "DS VI", "hora": _hora(0), "indice": 35.1, "temperatura": 31, "umidade": 60}])
    monkeypatch.setattr(analises, "todos", lambda: {
        "indicadores": analises.indicadores({"chuva_24h": 12.5}, 3, 1, None, [{"distrito": "DS VI", "indice_calor_max_24h_c": 36}]),
        "calor": calor, "noites": None, "chuva_prevista": None, "chuva_3_dias": None, "chuva_30": None, "arbo": None,
        "alertas": analises.alertas_30_dias([], [], date.today()), "resposta": None, "atualizado": {"previsao": "27/11 14h20"}})
    html = client.get("/analises/").content.decode()
    for trecho in ['select data-grafico="calor"', 'select data-grafico="alertas"', 'id="d-calor"',
                   "atualizado 27/11 14h20", "Cautela extrema · DS VI", "1 sem ação registrada"]:
        assert trecho in html, trecho

