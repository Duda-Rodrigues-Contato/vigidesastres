"""Dashboard: situação do dia."""

import logging
from django.shortcuts import render
from pymongo.errors import PyMongoError
from dominio import limiares
import csv

from django.http import HttpResponse

# Células que o Excel/LibreOffice leriam como fórmula (=HYPERLINK, DDE...): ganham um apóstrofo na frente.
_INICIO_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _celula_segura(valor):
    """Neutraliza fórmula em célula de texto do CSV. Números ficam como estão (negativo continua número)."""
    if isinstance(valor, str) and valor.startswith(_INICIO_DE_FORMULA):
        return "'" + valor
    return valor


def _linha_segura(valores):
    return [_celula_segura(v) for v in valores]

from apps.alertas.models import AcaoResposta, Alerta
from apps.painel.saude import saude_dos_dados
from apps.painel.situacao import resumo_geral, situacao_por_distrito
from apps.fontes import painel_chuva
from apps.fontes.resumo_mare import resumo_mare
from apps.fontes.repositorios import arboviroses as repo_arboviroses
from apps.fontes.repositorios import referencia as repo_referencia
from apps.fontes.repositorios.conexao import BANCO, get_mongo_client

logger = logging.getLogger(__name__)


def dashboard(request):
    contexto = {
        "meteo": None,
        "chuva_diaria": None,
        "total_distritos": None,
        "total_unidades": None,
        "mare": None,
        "arboviroses": None,
        "alertas": None,
        "proximas_48h": None,
        "avisos": [],
        "erro_banco": False,
    }
    # A página inicial nunca pode cair por causa do banco: sem conexão,
    # abre com "--" e um aviso, em vez de erro 500.
    try:
        banco = get_mongo_client()[BANCO]
        contexto["meteo"] = painel_chuva.resumo_meteo()
        contexto["chuva_diaria"] = painel_chuva.chuva_diaria()
        if contexto["chuva_diaria"]:
            contexto["chuva_diaria"]["limiares"] = [
                {"nome": "Chuva forte", "mm": limiares.CHUVA_FORTE, "cor": "#f97316"},
                {"nome": "Chuva muito forte", "mm": limiares.CHUVA_MUITO_FORTE, "cor": "#dc2626"},
            ]
        contexto["avisos"] = painel_chuva.avisos_oficiais()
        contexto["arboviroses"] = repo_arboviroses.resumo_semana_cidade()

        mare = resumo_mare()
        distritos = painel_chuva.distritos_para_gatilhos()
        contexto["mare"] = mare
        # None = sem dado para avaliar; [] = avaliado e nenhum gatilho disparou
        contexto["alertas"] = limiares.avaliar_gatilhos(distritos, mare) if distritos else None
        contexto["alertas_altos"] = sum(
            1 for x in contexto["alertas"] or [] if x["nivel"] == "ALTO"
        )
        contexto["proximas_48h"] = painel_chuva.proximas_48h(distritos, mare)
        contexto["total_distritos"] = repo_referencia.total_distritos()
        contexto["total_unidades"] = repo_referencia.total_unidades()
    except PyMongoError:
        logger.exception("Falha ao consultar o MongoDB para o dashboard")
        contexto["erro_banco"] = True
    try:
        contexto["situacao"] = situacao_por_distrito()
        contexto["faixa"] = resumo_geral(contexto["situacao"], contexto.get("avisos") or [])
        contexto["saude"] = saude_dos_dados()
    except Exception:  # noqa: BLE001 - a faixa some, o resto do dashboard continua
        logger.exception("Falha ao montar a situação dos distritos")
    try:
        em_andamento = AcaoResposta.objects.filter(status=AcaoResposta.Status.ANDAMENTO)
        contexto["acoes_andamento"] = em_andamento.count()
        contexto["equipes_mobilizadas"] = em_andamento.values("equipe").distinct().count()
        contexto["alertas_status"] = {
            s.value: Alerta.objects.filter(status=s).count()
            for s in (Alerta.Status.ABERTO, Alerta.Status.MONITORANDO)
        }
    except Exception:  # noqa: BLE001 - o dashboard nunca cai por causa do PostgreSQL
        logger.exception("Falha ao consultar o PostgreSQL para o dashboard")

    _enriquecer_dashboard(contexto)
    return render(request, "painel/dashboard.html", contexto)


# ─── Apoio à leitura do dashboard ─────────────────────────────────────────────
# Tudo abaixo só reorganiza dados que o dashboard já tem (ou leituras baratas do
# gold) para que alguém que não conhece os limiares entenda a tela de relance.

ESCALA_CHUVA = [(0, "Seco"), (limiares.CLASSES_CHUVA[0][0], "Muito fraca"), (limiares.CHUVA_FRACA, "Fraca"),
                (limiares.CHUVA_MODERADA, "Moderada"), (limiares.CHUVA_FORTE, "Forte"),
                (limiares.CHUVA_MUITO_FORTE, "Muito forte")]


def posicao_na_escala(mm):
    """Posição (0-100 %) de `mm` numa régua com as 6 classes de chuva em faixas iguais.

    Faixas iguais (e não proporcionais aos mm) para que "seco" e "muito fraca"
    não sumam ao lado de "muito forte", que vai até o infinito.
    """
    if mm is None:
        return None
    n = len(ESCALA_CHUVA)
    for i, (inicio, _) in enumerate(ESCALA_CHUVA):
        fim = ESCALA_CHUVA[i + 1][0] if i + 1 < n else inicio * 2
        if mm < fim or i == n - 1:
            fracao = min(max((mm - inicio) / (fim - inicio), 0), 1)
            return round((i + fracao) / n * 100, 1)


def _posicao_mare(mare):
    """Onde a próxima maré cheia e o limiar de "maré alta" caem entre a menor e a maior maré prevista."""
    niveis = [d["nivel_m"] for d in mare.get("_serie", []) if d.get("nivel_m") is not None]
    if not niveis:
        return None
    baixo, alto = min(niveis + [mare["limiar_alta"]]), max(niveis + [mare["limiar_alta"]])
    faixa = (alto - baixo) or 1
    pos = lambda v: round((v - baixo) / faixa * 100, 1)
    return {"nivel": pos(mare["proxima_nivel"]), "limiar": pos(mare["limiar_alta"]),
            "min": round(baixo, 2), "max": round(alto, 2)}


def _enriquecer_dashboard(contexto):
    from datetime import date

    meteo, mare, arbo = contexto.get("meteo"), contexto.get("mare"), contexto.get("arboviroses")
    contexto["escala_chuva"] = [nome for _, nome in ESCALA_CHUVA]
    if meteo:
        meteo["chuva_24h_pos"] = posicao_na_escala(meteo.get("chuva_24h"))
        meteo["previsao_24h_pos"] = posicao_na_escala(meteo.get("previsao_24h"))
    if mare:
        mare["escala"] = _posicao_mare(mare)
    if arbo and arbo.get("ano_anterior"):
        arbo["variacao_pct"] = round(100 * (arbo["estimados"] - arbo["ano_anterior"]) / arbo["ano_anterior"])

    situacao = contexto.get("situacao") or []
    contagem = {n: sum(1 for d in situacao if d["nivel"] == n) for n in ("ALTO", "MÉDIO", "NORMAL", "SEM DADO")}
    contexto["contagem_niveis"] = [
        {"nivel": n, "rotulo": r, "qtd": contagem[n], "pct": round(100 * contagem[n] / len(situacao), 2) if situacao else 0}
        for n, r in (("ALTO", "Risco alto"), ("MÉDIO", "Atenção"), ("NORMAL", "Normal"), ("SEM DADO", "Sem dado"))
    ]

    painel = {
        "limiares": {"moderada": limiares.CHUVA_MODERADA, "forte": limiares.CHUVA_FORTE,
                     "muito_forte": limiares.CHUVA_MUITO_FORTE, "solo_encharcado": limiares.SOLO_ENCHARCADO_MM},
        "chuva_diaria": contexto.get("chuva_diaria"),
        "proximas_48h": contexto.get("proximas_48h"),
        "distritos": [],
        "arbo_semanas": None,
        "arbo_por_doenca": (arbo or {}).get("por_doenca"),
        "sazonalidade": None,
        "demanda": None,
    }

    extras_demanda, extras_sazonal = {}, {}
    try:
        demanda = _demanda_da_semana()
        if demanda:
            contexto["demanda"] = demanda
            painel["demanda"] = {
                "inicio": demanda["inicio"], "fim": demanda["fim"], "demonstracao": demanda["demonstracao"],
                "distritos": [{"nome": d["distrito"], "previsto": d.get("previsto"), "normal": d.get("normal"),
                               "variacao_pct": d.get("variacao_pct")} for d in demanda["distritos"]]}
            extras_demanda = {d["distrito"]: d for d in demanda["distritos"]}
    except PyMongoError:
        logger.exception("Falha ao ler a previsão de demanda para o dashboard")
    try:
        from apps.fontes.repositorios import calendario as repo_calendario
        mes_atual = date.today().month
        por_mes = repo_calendario.por_mes()
        if por_mes:
            cidade = [0.0] * 12
            for m in por_mes:
                cidade[m["mes"] - 1] += m.get("media_dia") or 0
                if m["mes"] == mes_atual:
                    extras_sazonal[m["distrito"]] = m
            painel["sazonalidade"] = {"meses": MESES_CURTOS, "valores": [round(v, 1) for v in cidade],
                                      "mes_atual": mes_atual}
            media = sum(cidade) / 12
            contexto["sazonal_mes"] = {"nome": MESES_CURTOS[mes_atual - 1],
                                       "indice": round(cidade[mes_atual - 1] / media, 2) if media else None}
    except PyMongoError:
        logger.exception("Falha ao ler o calendário de risco para o dashboard")
    try:
        if arbo:
            painel["arbo_semanas"] = repo_arboviroses.ultimas_semanas_cidade(16)
    except PyMongoError:
        logger.exception("Falha ao ler a série de arboviroses para o dashboard")

    for d in situacao:
        dem, saz = extras_demanda.get(d["nome"], {}), extras_sazonal.get(d["nome"], {})
        painel["distritos"].append({
            "codigo": d["codigo"], "nome": d["nome"], "nivel": d["nivel"], "motivos": d["motivos"],
            "chuva_24h_mm": d["chuva_24h_mm"], "estacao_24h": d["estacao_24h"],
            "chuva_72h_mm": d["chuva_72h_mm"], "previsao_24h_mm": d["previsao_24h_mm"],
            "alertas_abertos": d["alertas_abertos"],
            "demanda_prevista": dem.get("previsto"), "demanda_normal": dem.get("normal"),
            "demanda_variacao_pct": dem.get("variacao_pct"),
            "sazonal_indice": saz.get("indice"), "sazonal_media_dia": saz.get("media_dia"),
        })
    contexto["painel"] = painel


def situacao_csv(request):
    """A matriz dos distritos como planilha (requisito: exportar para planilha)."""
    try:
        situacao = situacao_por_distrito()
    except Exception:  # noqa: BLE001 - sem dados, a planilha avisa em vez de dar erro 500
        logger.exception("Falha ao montar a planilha da situação")
        return HttpResponse("Dados indisponíveis no momento.", status=503, content_type="text/plain; charset=utf-8")
    resposta = HttpResponse(content_type="text/csv; charset=utf-8")
    resposta["Content-Disposition"] = 'attachment; filename="situacao_distritos.csv"'
    resposta.write("\ufeff")  # BOM: o Excel abre os acentos certos
    w = csv.writer(resposta, delimiter=";")
    w.writerow(["Distrito", "Situação", "Chuva 24h (mm)", "Pluviômetro", "Chuva 72h (mm)",
                "Previsão 24h (mm)", "Alertas abertos", "Motivos"])
    for d in situacao:
        w.writerow(_linha_segura([d["nome"], d["nivel"], d["chuva_24h_mm"], d["estacao_24h"], d["chuva_72h_mm"],
                                  d["previsao_24h_mm"], d["alertas_abertos"], " | ".join(d["motivos"])]))
    return resposta


MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _tom(indice):
    """Cor da célula pelo índice (mês ÷ média do próprio distrito)."""
    if indice >= 2:
        return "muito_alto"
    if indice >= 1.5:
        return "alto"
    if indice >= 1:
        return "acima"
    return "abaixo" if indice >= 0.6 else "baixo"


MESES_NOMES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
               "outubro", "novembro", "dezembro"]
TONS = [("muito_alto", "Pico", "2× a média ou mais"), ("alto", "Bem acima", "1,5× a 2× a média"),
        ("acima", "Acima", "até 1,5× a média"), ("abaixo", "Abaixo", "60% a 100% da média"),
        ("baixo", "Bem abaixo", "menos de 60% da média")]


def _descrever_indice(indice):
    """0,64 -> '36% abaixo da média'; 1,8 -> '80% acima da média'."""
    if indice is None:
        return "sem dado"
    pct = round((indice - 1) * 100)
    if abs(pct) < 5:
        return "na média"
    return f"{abs(pct)}% {'acima' if pct > 0 else 'abaixo'} da média"


def _linha_calendario(celulas, resumo, mes_atual):
    criticos = set(resumo.get("meses_criticos") or [])
    maior = max((c["indice"] for c in celulas), default=1) or 1
    for c in celulas:
        c.update({
            "tom": _tom(c["indice"]), "rotulo": MESES_CURTOS[c["mes"] - 1], "nome_mes": MESES_NOMES[c["mes"] - 1],
            "atual": c["mes"] == mes_atual, "critico": c["mes"] in criticos,
            "altura": round(100 * c["indice"] / maior, 1), "descricao": _descrever_indice(c["indice"]),
        })
    atual = next((c for c in celulas if c["atual"]), None)
    return {"codigo": celulas[0]["distrito_codigo"], "nome": celulas[0]["distrito"], "celulas": celulas,
            "resumo": resumo, "atual": atual, "critico_agora": mes_atual in criticos}


def _resumo_demanda(demanda):
    """Totais da semana e a lista de distritos pronta para as barras (maior alta primeiro)."""
    distritos = [d for d in demanda["distritos"] if d.get("previsto") is not None]
    if not distritos:
        return None
    escala = max(max(d["previsto"], d.get("normal") or 0) for d in distritos) or 1
    lista = sorted(({**d, "barra_previsto": round(100 * d["previsto"] / escala, 1),
                     "barra_normal": round(100 * (d.get("normal") or 0) / escala, 1)} for d in distritos),
                   key=lambda d: d.get("variacao") or 0, reverse=True)
    previsto = sum(d["previsto"] for d in distritos)
    normal = sum(d.get("normal") or 0 for d in distritos)
    return {"previsto": round(previsto), "normal": round(normal),
            "variacao_pct": round(100 * (previsto - normal) / normal) if normal else None,
            "acima": [d["distrito"] for d in lista if (d.get("variacao") or 0) >= 0.2], "distritos": lista}


def calendario(request):
    """Calendário de risco: em que meses cada distrito mais precisa de equipe."""
    from datetime import date

    from apps.fontes.repositorios import calendario as repo_calendario
    from apps.painel import graficos

    mes_atual = date.today().month
    contexto = {"meses": MESES_CURTOS, "mes_atual": mes_atual, "mes_atual_nome": MESES_NOMES[mes_atual - 1],
                "tons": TONS, "erro": False, "linhas": [], "cidade": None, "demanda": None}
    try:
        contexto["demanda"] = _demanda_da_semana()
        meses, resumos = repo_calendario.por_mes(), {r["distrito_codigo"]: r for r in repo_calendario.por_distrito()}
        por_distrito = {}
        for m in meses:
            por_distrito.setdefault(m["distrito_codigo"], []).append(dict(m))
        for codigo, celulas in sorted(por_distrito.items()):
            celulas.sort(key=lambda c: c["mes"])
            linha = _linha_calendario(celulas, resumos.get(codigo, {}), mes_atual)
            # código 0 = a cidade inteira: vai numa linha à parte, acima dos distritos
            if codigo == 0:
                contexto["cidade"] = linha
            else:
                contexto["linhas"].append(linha)
    except PyMongoError:
        logger.exception("Falha ao ler o calendário de risco")
        contexto["erro"] = True

    linhas, cidade = contexto["linhas"], contexto["cidade"]
    contexto["criticos_agora"] = [l["nome"] for l in linhas if l["critico_agora"]]
    contexto["mais_intenso_agora"] = max(linhas, key=lambda l: l["atual"]["indice"] if l["atual"] else 0,
                                         default=None)
    if contexto["demanda"]:
        contexto["resumo_demanda"] = _resumo_demanda(contexto["demanda"])
    if cidade and cidade["atual"]:
        contexto["cidade_agora"] = {"indice": cidade["atual"]["indice"], "tom": cidade["atual"]["tom"],
                                    "descricao": cidade["atual"]["descricao"],
                                    "media_dia": cidade["atual"]["media_dia"]}
    contexto["graficos_demanda"] = graficos.demanda_calendario()
    return render(request, "painel/calendario.html", contexto)


def _demanda_da_semana():
    """Previsão de atendimentos da semana por distrito (ml.demanda), pronta para a tela."""
    from datetime import date
    from apps.fontes.repositorios import demanda as repo_demanda
    docs = repo_demanda.previsao()
    if not docs:
        return None
    for d in docs:
        v = d.get("variacao")
        d["tom"] = ("muito_alto" if v is not None and v >= 0.5 else "alto" if v is not None and v >= 0.2
                    else "abaixo" if v is not None and v <= -0.2 else "normal")
        d["variacao_pct"] = None if v is None else round(100 * v)
    primeiro = docs[0]
    data = lambda iso: date.fromisoformat(iso[:10]).strftime("%d/%m/%Y") if iso else "?"
    return {"distritos": docs, "inicio": data(primeiro["inicio_semana"]), "fim": data(primeiro["fim_semana"]),
            "completa": all(d.get("completa") for d in docs), "dados_ate": data(primeiro.get("dados_ate")),
            "demonstracao": primeiro.get("demonstracao", False)}


def calendario_csv(request):
    from apps.fontes.repositorios import calendario as repo_calendario
    try:
        meses = repo_calendario.por_mes()
    except PyMongoError:
        logger.exception("Falha ao ler o calendário de risco para a planilha")
        return HttpResponse("Dados indisponíveis no momento.", status=503, content_type="text/plain; charset=utf-8")
    resposta = HttpResponse(content_type="text/csv; charset=utf-8")
    resposta["Content-Disposition"] = 'attachment; filename="calendario_risco.csv"'
    resposta.write("\ufeff")
    w = csv.writer(resposta, delimiter=";")
    w.writerow(["Distrito", "Mês", "Atendimentos reativos por dia (média 2014-2024)", "Índice (mês / média do distrito)",
                "Ano mais calmo", "Média no ano mais calmo", "Ano mais intenso", "Média no ano mais intenso"])
    for m in meses:
        w.writerow(_linha_segura([m["distrito"], m["mes"], m["media_dia"], m["indice"], m["ano_calmo"],
                                  m["media_ano_calmo"], m["ano_intenso"], m["media_ano_intenso"]]))
    return resposta


def analises(request):
    """Página Análises: os gráficos com troca de distrito (dados em apps/painel/analises.py)."""
    from apps.painel import analises as dados_analises

    try:
        saude = saude_dos_dados()
    except Exception:  # noqa: BLE001
        logger.exception("Falha ao ler a saúde dos dados")
        saude = None
    contexto = {"saude": saude, **dados_analises.todos()}
    contexto["erro_banco"] = not any(contexto.get(k) for k in ("calor", "chuva_prevista", "chuva_30", "arbo"))
    return render(request, "painel/analises.html", contexto)
