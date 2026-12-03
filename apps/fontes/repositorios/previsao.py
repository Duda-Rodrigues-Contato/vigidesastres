"""Leituras da previsão (Open-Meteo, modelo) para as telas."""

from datetime import timezone

from . import conexao

GOLD = "gold_previsao_distrito"
SILVER = "silver_previsao_horaria"


def por_distrito():
    """Um documento por distrito: chuva prevista 24 h e 48 h, temperatura, coletado_em."""
    return list(conexao.banco()[GOLD].find({}, {"_id": 0}).sort("distrito_codigo", 1))


def serie_futura(distrito_codigo, inicio, fim):
    """Previsão hora a hora de um distrito entre `inicio` e `fim` (datas com fuso)."""
    def naive(dt):
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return list(conexao.banco()[SILVER].find(
        {"distrito_codigo": distrito_codigo, "hora": {"$gt": naive(inicio), "$lte": naive(fim)}},
        {"_id": 0, "hora": 1, "chuva_mm": 1}).sort("hora", 1))


def calor_futuro(inicio, fim):
    """Índice de calor por hora entre `inicio` e `fim`: o maior entre os distritos em cada hora."""
    def naive(dt):
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return list(conexao.banco()[SILVER].aggregate([
        {"$match": {"hora": {"$gt": naive(inicio), "$lte": naive(fim)}, "indice_calor_c": {"$ne": None}}},
        {"$group": {"_id": "$hora", "indice": {"$max": "$indice_calor_c"}, "temperatura": {"$max": "$temperatura_c"}}},
        {"$sort": {"_id": 1}}]))


def horarias(inicio, fim):
    """Previsão hora a hora de todos os distritos entre `inicio` e `fim`, com a hora em UTC (com fuso)."""
    def naive(dt):
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    linhas = conexao.banco()[SILVER].find(
        {"hora": {"$gt": naive(inicio), "$lte": naive(fim)}},
        {"_id": 0, "distrito": 1, "hora": 1, "chuva_mm": 1, "temperatura_c": 1, "umidade_pct": 1, "indice_calor_c": 1})
    return [{"distrito": l["distrito"], "hora": l["hora"].replace(tzinfo=timezone.utc), "chuva": l.get("chuva_mm"),
             "temperatura": l.get("temperatura_c"), "umidade": l.get("umidade_pct"), "indice": l.get("indice_calor_c")}
            for l in linhas]
