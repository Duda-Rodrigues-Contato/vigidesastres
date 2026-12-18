"""Scripts e folhas de estilo de terceiros só com versão fixa e hash de integridade (SRI),
e o painel Streamlit preso ao localhost. Não acessa a rede."""

import re
import tomllib
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
TEMPLATES = [p for pasta in ("apps", "vigidesastre") for p in (RAIZ / pasta).rglob("*.html")]
TAG_EXTERNA = re.compile(r"<(script|link)\b[^>]*\b(?:src|href)=\"(https?:)?//[^\"]+\"[^>]*>", re.I)


def _tags_externas():
    for arquivo in TEMPLATES:
        for m in TAG_EXTERNA.finditer(arquivo.read_text(encoding="utf-8")):
            tag = m.group(0)
            if m.group(1).lower() == "link" and 'rel="stylesheet"' not in tag:
                continue  # preconnect, ícone etc. não executam nada
            if "fonts.googleapis.com" in tag:
                continue  # o CSS do Google Fonts muda por navegador e não aceita SRI (só fontes, sem script)
            yield arquivo.relative_to(RAIZ), tag


def test_ha_templates_para_checar():
    assert len(TEMPLATES) > 10


@pytest.mark.parametrize("arquivo, tag", list(_tags_externas()))
def test_recurso_externo_tem_versao_fixa_e_sri(arquivo, tag):
    assert re.search(r'integrity="sha(384|512)-[A-Za-z0-9+/=]+"', tag), f"{arquivo}: sem integrity em {tag}"
    assert 'crossorigin="anonymous"' in tag, f"{arquivo}: sem crossorigin em {tag}"
    assert "@latest" not in tag and re.search(r"\d+\.\d+\.\d+", tag), f"{arquivo}: versão não fixada em {tag}"


def test_streamlit_so_escuta_no_localhost():
    config = tomllib.loads((RAIZ / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert config["server"]["address"] == "127.0.0.1"
