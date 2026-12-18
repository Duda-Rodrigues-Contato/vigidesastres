"""Avisos meteorológicos oficiais do INMET: o que vale para o Recife e quão grave é."""

from etl.comum.texto import normalizar

# a escala do INMET, do mais leve ao mais grave
NIVEL_SEVERIDADE = {"PERIGO POTENCIAL": 1, "PERIGO": 2, "GRANDE PERIGO": 3}


def nivel(severidade):
    return NIVEL_SEVERIDADE.get(normalizar(severidade or ""))


def vale_para_recife(areas):
    """O INMET avisa por mesorregião; o Recife fica na Metropolitana (de/do) Recife."""
    return any("METROPOLITANA" in a and "RECIFE" in a for a in (normalizar(x) for x in areas))


def link_seguro(link):
    """O link do aviso só se for http(s); qualquer outro esquema (javascript:, data:...) vira None.

    O link vem do feed e vai para um href na tela: o autoescape do Django não barra javascript:.
    """
    from urllib.parse import urlparse

    link = (link or "").strip()
    try:
        partes = urlparse(link)
    except ValueError:
        return None
    return link if partes.scheme.lower() in ("http", "https") and partes.netloc else None
