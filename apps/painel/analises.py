"""Dados dos gráficos da página Análises (/analises/): calor, chuva, arboviroses e resposta da equipe.

As funções de montagem recebem dados já lidos (fáceis de testar) e devolvem o que o Chart.js usa.
Gráfico com troca de distrito: {"opcoes": ["Todos", "DS I", ...], "series": {opção: dados}}.
"Todos" é sempre o PIOR valor entre os distritos (a pergunta é "onde está o problema?").
`todos()` lê o banco e monta cada gráfico à parte: se um falhar, ele some e os outros continuam.
"""

import logging
import statistics
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from dominio import calor as dom_calor
from dominio import limiares
from dominio.distritos import ROMANOS, nome_distrito

logger = logging.getLogger(__name__)

RECIFE = ZoneInfo("America/Recife")
TODOS = "Todos"
DISTRITOS = [nome_distrito(c) for c in range(1, len(ROMANOS) + 1)]
OPCOES = [TODOS] + DISTRITOS
JANELA_NORMAL_DIAS = 3      # a normal de um dia usa ±3 dias, para não oscilar demais
ANOS_HISTORICO = (2014, 2024)
NOITE_QUENTE_C = 26.0       # mínima noturna de referência (a validar com a Vigidesastres)
SEMANAS_RESPOSTA = 8
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
COR_CLASSE = {"Seco": "#cbd5e1", "Chuva muito fraca": "#bfdbfe", "Chuva fraca": "#93c5fd",
              "Chuva moderada": "#3b82f6", "Chuva forte": "#f97316", "Chuva muito forte": "#dc2626"}


def _local(h):
    return (h if h.tzinfo else h.replace(tzinfo=timezone.utc)).astimezone(RECIFE)


def _rotulo_hora(h):
    l = _local(h)
    return f"{DIAS_SEMANA[l.weekday()]} {l.hour}h"


# Calor nas próximas 48 h ---------------------------------------------------------------------
def calor_48h(linhas):
    """linhas: [{distrito, hora (UTC), indice, temperatura, umidade}] da previsão horária."""
    linhas = [l for l in linhas if l.get("indice") is not None]
    if not linhas:
        return None
    horas = sorted({l["hora"] for l in linhas})
    por = {(l["distrito"], l["hora"]): l for l in linhas}

    def serie(pontos):
        pico = max((p for p in pontos if p), key=lambda p: p["indice"], default=None)
        dias = [i for i, h in enumerate(horas) if i and _local(h).date() != _local(horas[i - 1]).date()]
        return {"rotulos": [_rotulo_hora(h) for h in horas],
                "indice": [p["indice"] if p else None for p in pontos],
                "temperatura": [p["temperatura"] if p else None for p in pontos],
                "umidade": [p.get("umidade") if p else None for p in pontos],
                "distrito": [p["distrito"] if p else None for p in pontos],
                "quebras_dia": dias,
                "pico": {"valor": pico["indice"], "rotulo": _rotulo_hora(pico["hora"]), "distrito": pico["distrito"],
                         "faixa": dom_calor.faixa(pico["indice"]), "pos": horas.index(pico["hora"])} if pico else None}

    series = {d: serie([por.get((d, h)) for h in horas]) for d in DISTRITOS}
    pior = []
    for h in horas:
        candidatos = [por[(d, h)] for d in DISTRITOS if (d, h) in por]
        pior.append(max(candidatos, key=lambda p: p["indice"]) if candidatos else None)
    series[TODOS] = serie(pior)
    return {"opcoes": OPCOES, "series": series,
            "faixas": {"cautela_extrema": dom_calor.CAUTELA_EXTREMA, "perigo": dom_calor.PERIGO}}


# Chuva prevista 24 h, por distrito (barras ordenadas) ------------------------------------------
def chuva_prevista_distritos(previsoes):
    docs = sorted((p for p in previsoes or [] if p.get("chuva_prox_24h_mm") is not None),
                  key=lambda p: -p["chuva_prox_24h_mm"])
    if not docs:
        return None
    classes = [limiares.classificar_chuva(p["chuva_prox_24h_mm"]) for p in docs]
    return {"distritos": [p["distrito"] for p in docs], "mm": [p["chuva_prox_24h_mm"] for p in docs],
            "classes": classes, "cores": [COR_CLASSE[c] for c in classes],
            "limiares": {"forte": limiares.CHUVA_FORTE, "muito_forte": limiares.CHUVA_MUITO_FORTE}}


# Chuva prevista para os próximos 3 dias -------------------------------------------------------
def chuva_3_dias(linhas, agora):
    """linhas: previsão horária {distrito, hora (UTC), chuva}. Soma por dia local, só o futuro."""
    hoje = _local(agora).date()
    dias = [hoje + timedelta(days=i) for i in range(3)]
    nomes = ["hoje (resto do dia)", "amanhã", f"{DIAS_SEMANA[dias[2].weekday()]} {dias[2]:%d/%m}"]
    soma = {}
    for l in linhas:
        h = l["hora"] if l["hora"].tzinfo else l["hora"].replace(tzinfo=timezone.utc)
        dia = (_local(h) - timedelta(minutes=1)).date()   # o valor da hora cheia é da hora anterior
        if h > agora and dia in dias:
            soma[(l["distrito"], dia)] = soma.get((l["distrito"], dia), 0.0) + (l.get("chuva") or 0.0)
    if not soma:
        return None
    series = {d: {"rotulos": nomes, "datasets": [{"nome": "Chuva prevista",
                                                  "valores": [round(soma.get((d, x), 0.0), 1) for x in dias]}]}
              for d in DISTRITOS}
    series[TODOS] = {"rotulos": DISTRITOS,
                     "datasets": [{"nome": n, "valores": [round(soma.get((d, x), 0.0), 1) for d in DISTRITOS]}
                                  for n, x in zip(nomes, dias)]}
    return {"opcoes": OPCOES, "series": series}


# Chuva dos últimos 30 dias: acumulada x normal acumulada --------------------------------------
def normal_por_dia_do_ano(chuva_diaria_historica):
    """{(mes, dia): média da chuva do dia}, com janela de ±3 dias."""
    por_dia = {}
    for data, mm in chuva_diaria_historica:
        if mm is not None:
            por_dia.setdefault((data.month, data.day), []).append(mm)
    normal = {}
    base = date(2001, 1, 1)  # ano não bissexto: 29/02 usa o valor de 28/02
    for i in range(365):
        d = base + timedelta(days=i)
        valores = []
        for k in range(-JANELA_NORMAL_DIAS, JANELA_NORMAL_DIAS + 1):
            v = base + timedelta(days=(i + k) % 365)
            valores += por_dia.get((v.month, v.day), [])
        if valores:
            normal[(d.month, d.day)] = sum(valores) / len(valores)
    normal[(2, 29)] = normal.get((2, 28))
    return normal


def chuva_30_dias(leituras, distrito_da_estacao, normais, hoje):
    """leituras: {codestacao, hora (UTC), chuva_mm}; normais: {opção: normal_por_dia_do_ano}.
    Por dia, vale o pior pluviômetro do distrito (ou da cidade, em "Todos")."""
    datas = [hoje - timedelta(days=29 - i) for i in range(30)]
    por_estacao_dia = {}
    for l in leituras:
        dia = (_local(l["hora"]) - timedelta(minutes=1)).date()
        if dia in datas:
            chave = (l["codestacao"], dia)
            por_estacao_dia[chave] = por_estacao_dia.get(chave, 0.0) + (l["chuva_mm"] or 0.0)
    if not por_estacao_dia:
        return None

    def serie(opcao):
        diario = []
        for d in datas:
            valores = [v for (e, dia), v in por_estacao_dia.items()
                       if dia == d and (opcao == TODOS or distrito_da_estacao.get(e) == opcao)]
            diario.append(max(valores) if valores else None)
        if all(v is None for v in diario):
            return None
        acumulado, normal_acum, forte, soma, soma_n = [], [], [], 0.0, 0.0
        for d, v in zip(datas, diario):
            soma += v or 0.0
            soma_n += normais.get(opcao, {}).get((d.month, d.day)) or 0.0
            acumulado.append(round(soma, 1))
            normal_acum.append(round(soma_n, 1))
            forte.append(round(soma, 1) if v is not None and v >= limiares.CHUVA_FORTE else None)
        return {"rotulos": [d.strftime("%d/%m") for d in datas], "acumulado": acumulado, "normal": normal_acum,
                "diario": [round(v, 1) if v is not None else None for v in diario], "fortes": forte,
                "total": round(soma, 1), "total_normal": round(soma_n, 1),
                "razao": round(soma / soma_n, 2) if soma_n else None}

    series = {o: s for o in OPCOES if (s := serie(o))}
    return {"opcoes": [o for o in OPCOES if o in series], "series": series} if series else None


# Arboviroses: canal endêmico ------------------------------------------------------------------
def canal_endemico(semanas_docs):
    """Método dos quartis (usado pelo Ministério da Saúde): para cada semana epidemiológica,
    Q1, mediana e Q3 dos anos anteriores. Zonas: sucesso (< Q1), segurança, alerta (> mediana)
    e epidemia (> Q3). O ano atual entra por cima."""
    if not semanas_docs:
        return None
    ano = max(d["ano"] for d in semanas_docs)
    anteriores = sorted({d["ano"] for d in semanas_docs if d["ano"] < ano})
    if len(anteriores) < 3:
        return None
    por_semana = {}
    for d in semanas_docs:
        if d["ano"] < ano and d.get("estimados") is not None:
            por_semana.setdefault(min(d["semana"], 52), []).append(d["estimados"])
    atual = {d["semana"]: d["estimados"] for d in semanas_docs if d["ano"] == ano}
    semanas = list(range(1, 53))
    q1, med, q3 = [], [], []
    for s in semanas:
        v = sorted(por_semana.get(s, []))
        if len(v) >= 3:
            a, b, c = statistics.quantiles(v, n=4)
            q1.append(round(a)), med.append(round(b)), q3.append(round(c))
        else:
            q1.append(None), med.append(None), q3.append(None)
    ultima = max(atual)
    valor, i = atual[ultima], min(ultima, 52) - 1
    zona = (None if q3[i] is None else "epidemia" if valor > q3[i] else "alerta" if valor > med[i]
            else "segurança" if valor >= q1[i] else "sucesso")
    return {"rotulos": [f"SE {s}" for s in semanas], "q1": q1, "mediana": med, "q3": q3,
            "atual": [atual.get(s) for s in semanas], "ano": ano,
            "anos_base": f"{anteriores[0]}–{anteriores[-1]}", "ultima_semana": ultima, "ultimo_valor": valor,
            "zona": zona}


# Alertas dos últimos 30 dias, por tipo, e as ações --------------------------------------------
TIPOS_ALERTA = [("Chuva", ("Deslizamento", "Alagamento")), ("Calor", ("Calor",)), ("INMET", ("Aviso INMET",))]


def _grupo(tipo):
    return next((g for g, tipos in TIPOS_ALERTA if tipo in tipos), "Outros")


def alertas_30_dias(alertas, acoes, hoje):
    """Alertas da cidade toda ("Recife", como os do INMET) aparecem em todos os distritos."""
    datas = [hoje - timedelta(days=29 - i) for i in range(30)]
    def dia(x):
        return _local(x).date() if isinstance(x, datetime) else x

    def serie(opcao):
        meus = [a for a in alertas if opcao == TODOS or a["distrito"] in (opcao, "Recife")]
        minhas = [a for a in acoes if opcao == TODOS or a["distrito"] == opcao]
        conta = {}
        for a in meus:
            conta[(dia(a["criado_em"]), _grupo(a["tipo"]))] = conta.get((dia(a["criado_em"]), _grupo(a["tipo"])), 0) + 1
        conta_acoes = {}
        for a in minhas:
            conta_acoes[dia(a["criado_em"])] = conta_acoes.get(dia(a["criado_em"]), 0) + 1
        grupos = [g for g, _ in TIPOS_ALERTA] + ["Outros"]
        return {"rotulos": [d.strftime("%d/%m") for d in datas],
                "datasets": [{"nome": g, "valores": [conta.get((d, g), 0) for d in datas]} for g in grupos
                             if any(conta.get((d, g)) for d in datas)],
                "acoes": [conta_acoes.get(d, 0) for d in datas], "total": len(meus)}
    return {"opcoes": OPCOES, "series": {o: serie(o) for o in OPCOES}}


# Noites quentes -------------------------------------------------------------------------------
def noites_quentes(linhas):
    """Mínima de cada noite (18h às 6h, hora local) pela previsão horária {distrito, hora, temperatura}."""
    por_noite = {}
    for l in linhas:
        if l.get("temperatura") is None:
            continue
        h = _local(l["hora"])
        if h.hour >= 18:
            noite = h.date()
        elif h.hour < 6:
            noite = h.date() - timedelta(days=1)
        else:
            continue
        chave = (l["distrito"], noite)
        por_noite[chave] = min(por_noite.get(chave, 99.0), l["temperatura"])
    noites = sorted({n for _, n in por_noite})
    if not noites:
        return None

    def serie(valores):
        return {"rotulos": [f"noite de {DIAS_SEMANA[n.weekday()]} {n:%d/%m}" for n in noites], "minima": valores}
    series = {d: serie([por_noite.get((d, n)) for n in noites]) for d in DISTRITOS}
    series[TODOS] = serie([max((v for (d, x), v in por_noite.items() if x == n), default=None) for n in noites])
    return {"opcoes": OPCOES, "series": series, "limiar": NOITE_QUENTE_C}


# Tempo de resposta ----------------------------------------------------------------------------
def tempo_resposta(alertas, hoje):
    """alertas: {distrito, criado_em, primeira_acao}. Por semana: mediana de horas até a primeira
    ação e quantos ficaram sem nenhuma ação."""
    inicio = hoje - timedelta(days=hoje.weekday()) - timedelta(weeks=SEMANAS_RESPOSTA - 1)
    semanas = [inicio + timedelta(weeks=i) for i in range(SEMANAS_RESPOSTA)]

    def serie(opcao):
        horas, sem = {s: [] for s in semanas}, {s: 0 for s in semanas}
        for a in alertas:
            if opcao != TODOS and a["distrito"] != opcao:
                continue
            d = _local(a["criado_em"]).date()
            s = d - timedelta(days=d.weekday())
            if s not in horas:
                continue
            if a.get("primeira_acao"):
                horas[s].append((a["primeira_acao"] - a["criado_em"]).total_seconds() / 3600)
            else:
                sem[s] += 1
        return {"rotulos": [f"{s:%d/%m}" for s in semanas],
                "mediana_h": [round(statistics.median(horas[s]), 1) if horas[s] else None for s in semanas],
                "sem_acao": [sem[s] for s in semanas]}
    return {"opcoes": OPCOES, "series": {o: serie(o) for o in OPCOES}}


# Números do topo e "atualizado às" ------------------------------------------------------------
def indicadores(meteo, alertas_abertos, sem_acao, arbo, previsoes=()):
    com_calor = [p for p in previsoes if p.get("indice_calor_max_24h_c") is not None]
    pior = max(com_calor, key=lambda p: p["indice_calor_max_24h_c"]) if com_calor else None
    return {"calor_max": pior["indice_calor_max_24h_c"] if pior else None,
            "calor_faixa": dom_calor.faixa(pior["indice_calor_max_24h_c"]) if pior else None,
            "calor_distrito": pior["distrito"] if pior else None,
            "chuva_24h": meteo.get("chuva_24h") if meteo else None,
            "chuva_24h_zona": meteo.get("chuva_24h_zona") if meteo else None,
            "previsao_24h": meteo.get("previsao_24h") if meteo else None,
            "previsao_24h_zona": meteo.get("previsao_24h_zona") if meteo else None,
            "alertas_abertos": alertas_abertos, "sem_acao": sem_acao,
            "arbo_estimados": arbo.get("estimados") if arbo else None,
            "arbo_nivel": arbo.get("nivel_nome") if arbo else None}


def atualizado(execucoes):
    """{fonte: "27/11 14h20"} da última coleta de cada fonte."""
    return {f: _local(r["quando"]).strftime("%d/%m %Hh%M") for f, r in execucoes.items() if r.get("quando")}


# Leitura do banco -----------------------------------------------------------------------------
def _bloco(nome, funcao):
    try:
        return funcao()
    except Exception:  # noqa: BLE001 - o gráfico que falha some; o dashboard continua
        logger.exception("Falha ao montar o gráfico %s do dashboard", nome)
        return None


def _normais_chuva(banco):
    """Normal diária por distrito e da cidade (pior distrito do dia), 2014-2024."""
    por_ds, cidade = {}, {}
    for d in banco["gold_ml_distrito_dia"].find(
            {"ano": {"$gte": ANOS_HISTORICO[0], "$lte": ANOS_HISTORICO[1]}, "chuva_dia_mm": {"$ne": None}},
            {"_id": 0, "distrito_codigo": 1, "data": 1, "chuva_dia_mm": 1}):
        por_ds.setdefault(nome_distrito(d["distrito_codigo"]), []).append((d["data"], d["chuva_dia_mm"]))
        cidade[d["data"]] = max(cidade.get(d["data"], 0.0), d["chuva_dia_mm"])
    normais = {ds: normal_por_dia_do_ano(v) for ds, v in por_ds.items()}
    normais[TODOS] = normal_por_dia_do_ano(cidade.items())
    return normais


def todos():
    """Os gráficos do dashboard: só os que têm dados atualizados."""
    from django.db.models import Count, Min

    from apps.alertas.models import AcaoResposta, Alerta
    from apps.fontes import painel_chuva
    from apps.fontes.repositorios import arboviroses as repo_arbo
    from apps.fontes.repositorios import chuva as repo_chuva
    from apps.fontes.repositorios import conexao, execucoes
    from apps.fontes.repositorios import previsao as repo_previsao

    hoje = datetime.now(RECIFE).date()
    agora = datetime.now(timezone.utc)
    banco = _bloco("banco", conexao.banco)
    previsoes = _bloco("previsão", repo_previsao.por_distrito) or []
    horarias = _bloco("previsão horária", lambda: repo_previsao.horarias(
        agora - timedelta(hours=24), agora + timedelta(hours=72))) or []
    futuras = [h for h in horarias if agora < h["hora"] <= agora + timedelta(hours=48)]
    abertos = Alerta.objects.exclude(status=Alerta.Status.ENCERRADO)
    sem_acao = _bloco("sem ação", lambda: abertos.annotate(n=Count("acoes")).filter(n=0).count())
    desde = agora - timedelta(days=30)

    def chuva30():
        distrito_da_estacao = {e["codestacao"]: nome_distrito(e.get("distrito_codigo"))
                               for e in repo_chuva.estacoes_ativas()}
        inicio = datetime.combine(hoje - timedelta(days=29), datetime.min.time(), RECIFE)
        return chuva_30_dias(repo_chuva.leituras_desde(inicio), distrito_da_estacao, _normais_chuva(banco), hoje)

    return {
        "indicadores": _bloco("indicadores", lambda: indicadores(
            painel_chuva.resumo_meteo(), abertos.count(), sem_acao, repo_arbo.resumo_semana_cidade(), previsoes)),
        "calor": _bloco("calor", lambda: calor_48h(futuras)),
        "noites": _bloco("noites quentes", lambda: noites_quentes(horarias)),
        "chuva_prevista": _bloco("chuva prevista", lambda: chuva_prevista_distritos(previsoes)),
        "chuva_3_dias": _bloco("chuva 3 dias", lambda: chuva_3_dias(horarias, agora)),
        "chuva_30": _bloco("chuva 30 dias", chuva30),
        "arbo": _bloco("arboviroses", lambda: canal_endemico(repo_arbo.todas_as_semanas())),
        "alertas": _bloco("alertas", lambda: alertas_30_dias(
            list(Alerta.objects.filter(criado_em__gte=desde).values("distrito", "tipo", "criado_em")),
            list(AcaoResposta.objects.filter(criado_em__gte=desde).values("distrito", "criado_em")), hoje)),
        "resposta": _bloco("tempo de resposta", lambda: tempo_resposta(
            list(Alerta.objects.filter(criado_em__gte=agora - timedelta(weeks=SEMANAS_RESPOSTA))
                 .annotate(primeira_acao=Min("acoes__criado_em")).values("distrito", "criado_em", "primeira_acao")),
            hoje)),
        "atualizado": _bloco("atualizado", lambda: atualizado(execucoes.ultimas(["previsao", "cemaden", "infodengue"]))) or {},
    }
