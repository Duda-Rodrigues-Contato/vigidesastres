"""Monta os números do relatório a partir dos dados reais.

  alertas e ações  -> PostgreSQL (apps.alertas)
  casos            -> InfoDengue, por semana epidemiológica (só existe para a cidade inteira)
  chuva            -> CEMADEN por distrito e hora (desde out/2026); antes disso, o histórico
                      diário por distrito (2014-2024) do gold_ml_distrito_dia

Cada bloco é montado à parte: se o MongoDB cair, alertas e ações ainda saem.
"""

import logging
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from django.db.models import Count

from apps.alertas.models import AcaoResposta, Alerta
from apps.fontes.repositorios import conexao
from dominio.distritos import ROMANOS, nome_distrito

logger = logging.getLogger(__name__)
RECIFE = ZoneInfo("America/Recife")
DISTRITOS = [f"DS {r}" for r in ROMANOS]


def _limites_utc(inicio, fim):
    """Dias locais (Recife) [inicio, fim] -> instantes UTC [de, ate)."""
    de = datetime.combine(inicio, time.min, RECIFE).astimezone(timezone.utc)
    ate = datetime.combine(fim + timedelta(days=1), time.min, RECIFE).astimezone(timezone.utc)
    return de, ate


def _codigo(distrito):
    """'DS III' -> 3; 'Todos os distritos' -> None."""
    return DISTRITOS.index(distrito) + 1 if distrito in DISTRITOS else None


def alertas(inicio, fim, distrito=None):
    de, ate = _limites_utc(inicio, fim)
    qs = Alerta.objects.filter(criado_em__gte=de, criado_em__lt=ate)
    if distrito:
        qs = qs.filter(distrito=distrito)
    por_nivel = dict(qs.values_list("nivel").annotate(n=Count("id")))
    por_status = dict(qs.values_list("status").annotate(n=Count("id")))
    por_distrito = dict(qs.values_list("distrito").annotate(n=Count("id")))
    return {
        "total": qs.count(),
        "alto": por_nivel.get(Alerta.Nivel.ALTO, 0), "medio": por_nivel.get(Alerta.Nivel.MEDIO, 0),
        "abertos": por_status.get(Alerta.Status.ABERTO, 0) + por_status.get(Alerta.Status.MONITORANDO, 0),
        "encerrados": por_status.get(Alerta.Status.ENCERRADO, 0),
        "por_distrito": {d: por_distrito.get(d, 0) for d in DISTRITOS},
        "recentes": [{"titulo": a.titulo, "nivel": a.nivel, "distrito": a.distrito, "status": a.get_status_display(),
                      "data": a.criado_em.astimezone(RECIFE).strftime("%d/%m/%Y")} for a in qs[:8]],
    }


def acoes(inicio, fim, distrito=None):
    qs = AcaoResposta.objects.filter(data__gte=inicio, data__lte=fim)
    if distrito:
        qs = qs.filter(distrito=distrito)
    por_status = dict(qs.values_list("status").annotate(n=Count("id")))
    por_distrito = dict(qs.values_list("distrito").annotate(n=Count("id")))
    return {
        "total": qs.count(),
        "andamento": por_status.get(AcaoResposta.Status.ANDAMENTO, 0),
        "concluidas": por_status.get(AcaoResposta.Status.CONCLUIDA, 0),
        "equipes": qs.values("equipe").distinct().count(),
        "por_distrito": {d: por_distrito.get(d, 0) for d in DISTRITOS},
        "recentes": [{"nome": a.nome, "equipe": a.equipe, "distrito": a.distrito, "status": a.get_status_display(),
                      "data": a.data.strftime("%d/%m/%Y")} for a in qs[:8]],
    }


def casos(inicio, fim):
    """Semanas epidemiológicas que tocam o período (InfoDengue, cidade inteira)."""
    semanas = list(conexao.banco()["gold_arbovirose_semana_cidade"].find(
        {"inicio": {"$gte": datetime.combine(inicio - timedelta(days=6), time.min),
                    "$lte": datetime.combine(fim, time.min)}},
        {"_id": 0, "semana": 1, "ano": 1, "inicio": 1, "fim": 1, "notificados": 1, "estimados": 1,
         "por_doenca": 1, "nivel_nome": 1}).sort("se", 1))
    if not semanas:
        return None
    por_doenca = {}
    for s in semanas:
        for doenca, n in (s.get("por_doenca") or {}).items():
            por_doenca[doenca] = por_doenca.get(doenca, 0) + (n or 0)
    return {
        "notificados": sum(s.get("notificados") or 0 for s in semanas),
        "estimados": round(sum(s.get("estimados") or 0 for s in semanas)),
        "por_doenca": dict(sorted(por_doenca.items(), key=lambda p: -p[1])),
        "semanas": len(semanas),
        "de": semanas[0]["inicio"].strftime("%d/%m/%Y"), "ate": semanas[-1]["fim"].strftime("%d/%m/%Y"),
        "nivel_ultima": semanas[-1].get("nivel_nome"),
    }


def chuva(inicio, fim):
    """Chuva acumulada no período por distrito (média dos pluviômetros do distrito)."""
    de, ate = _limites_utc(inicio, fim)
    banco = conexao.banco()
    total, fonte = {}, None
    for g in banco["gold_chuva_distrito_hora"].aggregate([
            {"$match": {"hora": {"$gte": de.replace(tzinfo=None), "$lt": ate.replace(tzinfo=None)}}},
            {"$group": {"_id": "$distrito_codigo", "mm": {"$sum": "$chuva_media_mm"}, "horas": {"$sum": 1}}}]):
        total[g["_id"]] = g["mm"]
        fonte = "CEMADEN (pluviômetros)"
    if not total:  # período antigo: histórico diário por distrito
        for g in banco["gold_ml_distrito_dia"].aggregate([
                {"$match": {"data": {"$gte": datetime.combine(inicio, time.min), "$lte": datetime.combine(fim, time.min)},
                            "chuva_dia_mm": {"$ne": None}}},
                {"$group": {"_id": "$distrito_codigo", "mm": {"$sum": "$chuva_dia_mm"}}}]):
            total[g["_id"]] = g["mm"]
            fonte = "histórico diário por distrito (INMET/CEMADEN, 2014–2024)"
    if not total:
        return None
    por_distrito = {nome_distrito(c): round(total.get(c, 0), 1) for c in range(1, len(ROMANOS) + 1)}
    maior = max(por_distrito, key=por_distrito.get)
    return {"por_distrito": por_distrito, "media": round(sum(por_distrito.values()) / len(por_distrito), 1),
            "maior_distrito": maior, "maior_mm": por_distrito[maior], "fonte": fonte}


def _bloco(nome, funcao):
    try:
        return funcao()
    except Exception:  # noqa: BLE001 - um bloco sem dado não derruba o relatório
        logger.exception("Falha ao montar o bloco %s do relatório", nome)
        return None


def montar(inicio, fim, distrito_nome):
    distrito = distrito_nome if distrito_nome in DISTRITOS else None
    codigo = _codigo(distrito_nome)
    relatorio = {
        "periodo": {"inicio": inicio.strftime("%d/%m/%Y"), "fim": fim.strftime("%d/%m/%Y"),
                    "dias": (fim - inicio).days + 1},
        "distrito": distrito or "Todos os distritos",
        "distritos": DISTRITOS,
        "alertas": _bloco("alertas", lambda: alertas(inicio, fim, distrito)),
        "acoes": _bloco("ações", lambda: acoes(inicio, fim, distrito)),
        "casos": _bloco("casos", lambda: casos(inicio, fim)),
        "chuva": _bloco("chuva", lambda: chuva(inicio, fim)),
        "gerado_em": datetime.now(RECIFE).strftime("%d/%m/%Y às %H:%M"),
    }
    chuva_ = relatorio["chuva"]
    if chuva_ and codigo:
        chuva_["do_distrito"] = chuva_["por_distrito"].get(distrito)
    return relatorio
