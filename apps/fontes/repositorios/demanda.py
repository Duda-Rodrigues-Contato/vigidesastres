"""Leitura da previsão de demanda da semana (gold, gravada por python -m ml.demanda --prever)."""

from . import conexao


def previsao():
    return list(conexao.banco()["gold_demanda_previsao"].find({}, {"_id": 0}).sort("distrito_codigo", 1))


def avaliacao():
    """Previsto x real x normal das semanas de teste (gravado por python -m ml.demanda --publicar-avaliacao)."""
    return list(conexao.banco()["gold_demanda_avaliacao"].find({}, {"_id": 0}).sort(
        [("inicio_semana", 1), ("distrito_codigo", 1)]))


def avaliacao_resumo():
    return conexao.banco()["gold_demanda_avaliacao_resumo"].find_one({}, {"_id": 0})
