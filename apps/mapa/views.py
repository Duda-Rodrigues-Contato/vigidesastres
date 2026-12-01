"""Mapa e APIs GeoJSON que ele consome."""

import logging
from functools import wraps

from pymongo.errors import PyMongoError

from apps.painel.situacao import situacao_por_distrito

from django.http import JsonResponse
from django.shortcuts import redirect, render
from apps.fontes import painel_chuva
from apps.fontes.repositorios import arboviroses as repo_arboviroses
from apps.fontes.repositorios import referencia as repo_referencia
from dominio.distritos import nome_distrito


logger = logging.getLogger(__name__)


def _tolera_falha_mongo(view):
    """Mongo fora do ar vira 503 em JSON (o mapa mostra aviso), não erro 500."""
    @wraps(view)
    def interna(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except PyMongoError:
            logger.exception("Falha ao consultar o MongoDB em %s", view.__name__)
            return JsonResponse({"erro": "Banco de dados indisponível no momento."}, status=503)
    return interna


def mapa_view(request):
    return render(request, "mapa/mapa.html")


@_tolera_falha_mongo
def get_distritos_geojson(request):
    """Distritos sanitários do Recife (8, desde a reorganização de 2014).

    O GeoJSON do portal da prefeitura traz apenas o campo numérico
    `cdistscodi` (1 a 8); a conversão para "DS I"..."DS VIII" é feita
    no front-end.
    """
    from shapely.geometry import shape

    features = repo_referencia.distritos_features()
    for f in features:
        props = f.setdefault("properties", {})
        props["nome"] = nome_distrito(props.get("cdistscodi"))
        # ponto garantidamente dentro do polígono, para o rótulo "DS I" no mapa
        rotulo = shape(f["geometry"]).representative_point()
        props["ponto_rotulo"] = [round(rotulo.x, 5), round(rotulo.y, 5)]
    return JsonResponse({"type": "FeatureCollection", "features": features})


def _arredondar(coords, casas=5):
    """Coordenadas com 5 casas (~1 m): o GeoJSON fica bem menor sem perda visível."""
    if isinstance(coords, (list, tuple)) and coords and isinstance(coords[0], (int, float)):
        return [round(c, casas) for c in coords]
    return [_arredondar(c, casas) for c in coords]


@_tolera_falha_mongo
def get_bairros_geojson(request):
    """Os 94 bairros, leves (contorno simplificado), para a busca e os cards do mapa.

    O limite original pesa ~2 MB; simplificado com tolerância de ~20 m fica
    uma fração disso e continua fiel na escala da cidade.
    """
    from shapely.geometry import mapping, shape

    features = []
    for b in repo_referencia.bairros():
        geometria = shape(b["geometria"])
        simples = geometria.simplify(0.0002, preserve_topology=True)
        centro = geometria.representative_point()
        g = mapping(simples)
        features.append({
            "type": "Feature",
            "geometry": {"type": g["type"], "coordinates": _arredondar(g["coordinates"])},
            "properties": {
                "nome": b["nome"],
                "distrito_codigo": b.get("distrito_codigo"),
                "distrito": nome_distrito(b.get("distrito_codigo")),
                "populacao": b.get("populacao"),
                "area_km2": b.get("area_km2"),
                "centro": [round(centro.x, 5), round(centro.y, 5)],
            },
        })
    features.sort(key=lambda f: f["properties"]["nome"])
    return JsonResponse({"type": "FeatureCollection", "features": features,
                         "fonte": "Limites: Prefeitura do Recife · população: IBGE, Censo 2022"})


@_tolera_falha_mongo
def get_unidades_geojson(request):
    """Unidades de saúde como GeoJSON, prontas para o Leaflet.

    Aceita ?tipo=2 (ou repetido) para filtrar por código de tipo CNES.
    Unidades sem coordenada ficam de fora: quebrariam a camada do mapa.
    """
    try:
        tipos = [int(t) for t in request.GET.getlist("tipo")]
    except ValueError:
        return JsonResponse({"erro": "parâmetro 'tipo' deve ser numérico"}, status=400)

    features = [
        {
            "type": "Feature",
            "geometry": u["localizacao"],
            "properties": {
                "nome": u.get("nome"),
                "tipo": u.get("tipo"),
                "codigo_tipo": u.get("codigo_tipo"),
                "bairro": u.get("bairro"),
                "turno": u.get("turno"),
            },
        }
        for u in repo_referencia.unidades_saude(tipos)
    ]

    return JsonResponse({"type": "FeatureCollection", "features": features})


@_tolera_falha_mongo
def get_chuva_distritos_geojson(request):
    """Distritos coloridos pela chuva medida em 24 h (pior pluviômetro do distrito)."""
    return JsonResponse(painel_chuva.chuva_por_distrito_geojson(repo_referencia.distritos_features()))


@_tolera_falha_mongo
def get_estacoes_chuva_geojson(request):
    """Pluviômetros do CEMADEN como pontos, com a chuva das últimas 24 h."""
    return JsonResponse(painel_chuva.estacoes_geojson())


@_tolera_falha_mongo
def get_areas_risco_geojson(request):
    """Bairros que contêm áreas de risco alto ou muito alto (R3/R4).

    Fonte: Plano de Contingência 2024 da Defesa Civil do Recife. O plano
    identifica comunidades DENTRO dos bairros; o bairro na camada indica que
    ele contém essas áreas, não que esteja todo em risco.
    """
    features = [
        {
            "type": "Feature",
            "geometry": a["geometria"],
            "properties": {
                "bairro": a["bairro"],
                "tipos": a["tipos"],
                "alagamento": a["alagamento"],
                "deslizamento": a["deslizamento"],
                "total_areas": a["total_areas"],
                "nivel": a["nivel"],
                "fonte": a["fonte"],
            },
        }
        for a in repo_referencia.areas_risco()
    ]
    return JsonResponse({"type": "FeatureCollection", "features": features})


DOENCAS_ARBO = ("dengue", "chikungunya", "zika")


@_tolera_falha_mongo
def get_arboviroses_bairros_geojson(request):
    """Casos prováveis e incidência por bairro, num ano. Histórico: o arquivo
    mais recente da prefeitura é de 2025; a semana atual vem do InfoDengue.

    ?ano=2025 (padrão: o mais recente)  ?doenca=dengue|chikungunya|zika|todas
    """
    anos = repo_arboviroses.anos_por_bairro()
    if not anos:
        return JsonResponse({"type": "FeatureCollection", "features": [], "anos": []})

    try:
        ano = int(request.GET.get("ano", anos[-1]))
    except ValueError:
        return JsonResponse({"erro": "ano inválido"}, status=400)
    doenca = request.GET.get("doenca", "todas")
    doencas = DOENCAS_ARBO if doenca == "todas" else (doenca,)
    if not set(doencas) <= set(DOENCAS_ARBO):
        return JsonResponse({"erro": "doença inválida"}, status=400)

    por_bairro = {}
    for r in repo_arboviroses.por_bairro(ano, doencas):
        b = por_bairro.setdefault(r["chave"], {"populacao": r["populacao"], "por_doenca": {}})
        b["por_doenca"][r["doenca"]] = r["provaveis"]

    features = []
    for bairro in repo_referencia.bairros():
        dados = por_bairro.get(bairro["chave"])
        if not dados:
            continue
        provaveis = sum(dados["por_doenca"].values())
        populacao = dados["populacao"]
        features.append({
            "type": "Feature",
            "geometry": bairro["geometria"],
            "properties": {
                "bairro": bairro["nome"],
                "populacao": populacao,
                "provaveis": provaveis,
                "por_doenca": dados["por_doenca"],
                "incidencia_10k": round(provaveis / populacao * 10_000, 1) if populacao else None,
            },
        })

    return JsonResponse({
        "type": "FeatureCollection",
        "ano": ano, "anos": anos, "doenca": doenca,
        "fonte": "SINAN, via Portal de Dados Abertos do Recife; população: IBGE, Censo 2022",
        "features": features,
    })


@_tolera_falha_mongo
def get_arboviroses_resumo(request):
    """Situação da semana na cidade (InfoDengue), para o painel do mapa."""
    resumo = repo_arboviroses.resumo_semana_cidade()
    return JsonResponse({"resumo": resumo})


INDICADORES_COMUNIDADE = {"alagamento": "IND_ALAGAM", "deslizamento": "DENS_ESCOR", "indice": "Indice_COM"}


@_tolera_falha_mongo
def get_comunidades_geojson(request):
    """Comunidades de Interesse Social (levantamento de 2014).

    ?indicador=alagamento|deslizamento|indice. Notas de 0 a 10; maior = pior,
    conferido contra o Plano de Contingência 2024 (analises/comunidades/conferir_escalas.py).
    """
    campo = INDICADORES_COMUNIDADE.get(request.GET.get("indicador", "alagamento"))
    if not campo:
        return JsonResponse({"erro": "indicador inválido"}, status=400)
    features = [
        {
            "type": "Feature",
            "geometry": c["geometria"],
            "properties": {
                "nome": c["nome"], "bairro": c["bairro"],
                "populacao_2014": c.get("populacao_2014"), "precariedade": c.get("precariedade"),
                "valor": c["indicadores"].get(campo), "indicadores": c["indicadores"],
            },
        }
        for c in repo_referencia.comunidades()
    ]
    return JsonResponse({"type": "FeatureCollection", "features": features})


TIPOS_REDE = ("abrigo", "escola", "cras")


@_tolera_falha_mongo
def get_rede_apoio_geojson(request):
    """Abrigos, escolas e CRAS como pontos. ?tipo=abrigo|escola|cras (opcional)."""
    tipo = request.GET.get("tipo")
    if tipo and tipo not in TIPOS_REDE:
        return JsonResponse({"erro": "tipo inválido"}, status=400)
    features = [
        {
            "type": "Feature",
            "geometry": p["localizacao"],
            "properties": {
                "tipo": p["tipo"],
                "nome": p["nome"],
                "bairro": p["bairro"],
                "endereco": p["endereco"],
                "detalhe": p.get("detalhe", {}),
                "fonte": p["fonte"],
            },
        }
        for p in repo_referencia.rede_apoio(tipo)
    ]
    return JsonResponse({"type": "FeatureCollection", "features": features})


@_tolera_falha_mongo
def get_situacao_distritos(request):
    """Nível de cada distrito (gatilhos reais), chuva, previsão e alertas abertos."""
    return JsonResponse({"distritos": situacao_por_distrito()})


@_tolera_falha_mongo
def get_vulnerabilidade_geojson(request):
    """Bairros com o índice de vulnerabilidade (estrutural, histórico e geral)."""
    indices = {v["chave"]: v for v in repo_referencia.vulnerabilidade()}
    features = [{"type": "Feature", "geometry": b["geometria"], "properties": {**indices[b["chave"]], "nome": b["nome"]}}
                for b in repo_referencia.bairros() if b["chave"] in indices]
    return JsonResponse({"type": "FeatureCollection", "features": features,
                         "fonte": "Comunidades (2014), Plano de Contingência 2024, Defesa Civil 2015-2024, IBGE 2022"})


def get_perfis_geojson(request):
    """Bairros com o perfil de risco (agrupamento K-means)."""
    perfis = {p["chave"]: p for p in repo_referencia.perfis()}
    features = [{"type": "Feature", "geometry": b["geometria"], "properties": {**perfis[b["chave"]], "nome": b["nome"]}}
                for b in repo_referencia.bairros() if b["chave"] in perfis]
    return JsonResponse({"type": "FeatureCollection", "features": features})

