"""Planilhas exportadas não executam fórmula vinda dos dados (nome de pluviômetro etc.)."""

import csv
import io

import pytest

from apps.painel import views


@pytest.mark.parametrize("valor, esperado", [
    ("=HYPERLINK(\"http://x\",\"clique\")", "'=HYPERLINK(\"http://x\",\"clique\")"),
    ("+1+1", "'+1+1"), ("-2+3", "'-2+3"), ("@SOMA(A1)", "'@SOMA(A1)"), ("\tx", "'\tx"), ("\rx", "'\rx"),
    ("Pluviômetro Ibura", "Pluviômetro Ibura"), (-3.5, -3.5), (0, 0), (None, None),
])
def test_celula_segura(valor, esperado):
    assert views._celula_segura(valor) == esperado


def test_csv_da_situacao_neutraliza_nome_de_estacao(client, monkeypatch):
    monkeypatch.setattr(views, "situacao_por_distrito", lambda: [{
        "nome": "DS I", "nivel": "ALTO", "chuva_24h_mm": 10.0, "estacao_24h": "=cmd|' /C calc'!A0",
        "chuva_72h_mm": -1, "previsao_24h_mm": 0, "alertas_abertos": 1, "motivos": ["chuva"]}])
    from django.urls import reverse
    r = client.get(reverse("situacao_csv"))
    linhas = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))
    assert linhas[1][3] == "'=cmd|' /C calc'!A0"
    assert linhas[1][4] == "-1"  # número negativo continua número
