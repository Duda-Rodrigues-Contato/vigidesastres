"""Leituras de arboviroses para as telas."""

from . import conexao

GOLD_SEMANA_CIDADE = "gold_arbovirose_semana_cidade"


def resumo_semana_cidade():
    """A semana epidemiológica mais recente, já agregada pelo ETL.

    Devolve None se o ETL ainda não rodou.
    """
    doc = conexao.banco()[GOLD_SEMANA_CIDADE].find_one({}, {"_id": 0}, sort=[("se", -1)])
    if not doc:
        return None
    # semana epidemiológica é DATA, não horário: o valor gravado é meia-noite
    # UTC e converter para o fuso local faria a semana começar no dia anterior
    doc["inicio"] = doc["inicio"].date()
    doc["fim"] = doc["fim"].date()
    return doc


def ultimas_semanas_cidade(n=16):
    """As `n` semanas epidemiológicas mais recentes, da mais antiga à mais nova."""
    docs = list(conexao.banco()[GOLD_SEMANA_CIDADE].find(
        {}, {"_id": 0, "se": 1, "semana": 1, "ano": 1, "inicio": 1, "estimados": 1, "notificados": 1,
             "nivel": 1, "por_doenca": 1},
        sort=[("se", -1)]).limit(n))
    for d in docs:
        d["inicio"] = d["inicio"].date().isoformat() if d.get("inicio") else None
    return docs[::-1]


SILVER_BAIRRO_ANO = "silver_arboviroses_bairro_ano"


def anos_por_bairro():
    """Anos com dados por bairro (histórico do SINAN), em ordem."""
    return sorted(conexao.banco()[SILVER_BAIRRO_ANO].distinct("ano"))


def por_bairro(ano, doencas):
    """Casos prováveis por bairro e doença num ano."""
    return list(conexao.banco()[SILVER_BAIRRO_ANO].find(
        {"ano": ano, "doenca": {"$in": list(doencas)}},
        {"_id": 0, "chave": 1, "doenca": 1, "provaveis": 1, "populacao": 1}))


def semanas_dois_anos():
    """Todas as semanas do ano mais recente e do anterior, para comparar ano a ano."""
    colecao = conexao.banco()[GOLD_SEMANA_CIDADE]
    ultimo = colecao.find_one({}, {"ano": 1}, sort=[("se", -1)])
    if not ultimo:
        return []
    return list(colecao.find({"ano": {"$gte": ultimo["ano"] - 1}},
                             {"_id": 0, "ano": 1, "semana": 1, "estimados": 1, "nivel": 1}).sort("se", 1))


def todas_as_semanas():
    """Todas as semanas da cidade desde o início do histórico (para o canal endêmico)."""
    return list(conexao.banco()[GOLD_SEMANA_CIDADE].find(
        {}, {"_id": 0, "ano": 1, "semana": 1, "estimados": 1}).sort("se", 1))
