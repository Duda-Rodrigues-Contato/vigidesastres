"""Downloads do ETL: host permitido, redirecionamento conferido, tamanho e prazo limitados (sem rede)."""

import io
import zipfile

import pytest

from etl import config
from etl.comum import ckan, http, ibge


class RespostaFalsa:
    def __init__(self, corpo=b"", status=200, headers=None, pedacos=None):
        self.status_code, self.headers = status, headers or {}
        self._pedacos = pedacos if pedacos is not None else [corpo]
        self.fechada = False

    ok = property(lambda self: self.status_code < 400)
    is_redirect = property(lambda self: self.status_code in (301, 302, 303, 307, 308) and "Location" in self.headers)
    content = property(lambda self: self._content)

    def iter_content(self, chunk_size=1):
        yield from self._pedacos

    def raise_for_status(self):
        if not self.ok:
            import requests
            raise requests.HTTPError(f"{self.status_code}")

    def close(self):
        self.fechada = True


@pytest.fixture
def rede(monkeypatch):
    """Troca requests.get: respostas por URL e lista dos pedidos feitos."""
    respostas, pedidos = {}, []

    def get(url, **kwargs):
        pedidos.append((url, kwargs))
        return respostas[url]() if callable(respostas[url]) else respostas[url]

    monkeypatch.setattr(http.requests, "get", get)
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    return respostas, pedidos


def test_baixa_do_portal(rede):
    respostas, pedidos = rede
    respostas["https://dados.recife.pe.gov.br/x.csv"] = RespostaFalsa(b"a;b\n1;2")
    assert http.get_bytes("https://dados.recife.pe.gov.br/x.csv") == b"a;b\n1;2"
    assert pedidos[0][1]["allow_redirects"] is False and pedidos[0][1]["stream"] is True


@pytest.mark.parametrize("url", [
    "http://dados.recife.pe.gov.br/x.csv",          # sem TLS
    "https://169.254.169.254/latest/meta-data/",     # metadados da nuvem
    "https://localhost:8000/admin/",
    "https://dados.recife.pe.gov.br.evil.com/x",
    "file:///etc/passwd",
])
def test_recusa_url_fora_da_lista_sem_fazer_pedido(rede, url):
    _, pedidos = rede
    with pytest.raises(http.DownloadRecusado):
        http.get_bytes(url)
    assert pedidos == []


def test_redirecionamento_para_rede_interna_e_barrado_antes_do_pedido(rede):
    respostas, pedidos = rede
    respostas["https://dados.recife.pe.gov.br/x.csv"] = RespostaFalsa(
        status=302, headers={"Location": "http://10.0.0.5/interno"})
    with pytest.raises(http.DownloadRecusado):
        http.get_bytes("https://dados.recife.pe.gov.br/x.csv")
    assert [u for u, _ in pedidos] == ["https://dados.recife.pe.gov.br/x.csv"]


def test_redirecionamento_dentro_do_portal_e_seguido(rede):
    respostas, _ = rede
    respostas["https://dados.recife.pe.gov.br/x.csv"] = RespostaFalsa(status=302, headers={"Location": "/novo.csv"})
    respostas["https://dados.recife.pe.gov.br/novo.csv"] = RespostaFalsa(b"ok")
    assert http.get_bytes("https://dados.recife.pe.gov.br/x.csv") == b"ok"


def test_resposta_grande_demais_para_sem_tentar_de_novo(rede, monkeypatch):
    respostas, pedidos = rede
    monkeypatch.setattr(config, "LIMITE_DOWNLOAD_BYTES", 10)
    respostas["https://dados.recife.pe.gov.br/a"] = lambda: RespostaFalsa(pedacos=[b"123456", b"789012"])
    with pytest.raises(http.DownloadRecusado):
        http.get_bytes("https://dados.recife.pe.gov.br/a")
    respostas["https://dados.recife.pe.gov.br/b"] = lambda: RespostaFalsa(headers={"Content-Length": "999999"})
    with pytest.raises(http.DownloadRecusado):
        http.get_bytes("https://dados.recife.pe.gov.br/b")
    assert len(pedidos) == 2  # um pedido cada: limite estourado não é falha de rede


def test_download_lento_para_no_prazo_total(rede, monkeypatch):
    respostas, _ = rede
    relogio = iter(range(0, 10_000, 100))
    monkeypatch.setattr(http.time, "monotonic", lambda: next(relogio))
    monkeypatch.setattr(config, "PRAZO_MINIMO_SEGUNDOS", 250)
    respostas["https://dados.recife.pe.gov.br/a"] = RespostaFalsa(pedacos=[b"x"] * 50)
    with pytest.raises(http.DownloadRecusado, match="prazo"):
        http.get_bytes("https://dados.recife.pe.gov.br/a", timeout=1)


def test_datastore_para_no_teto_mesmo_se_o_servidor_mentir_o_total(monkeypatch):
    monkeypatch.setattr(config, "MAX_LINHAS_DATASTORE", 3000)
    monkeypatch.setattr(ckan, "get_json", lambda url, params: {
        "result": {"records": [{"i": 1}] * 1000, "total": 10**12}})
    with pytest.raises(ValueError, match="passou de"):
        ckan.ler_datastore("x")


def test_dataset_so_de_quem_publica(monkeypatch):
    resultados = [{"title": "Casos de Dengue (cópia)", "organization": {"name": "outro-publicador"}},
                  {"title": "Casos de Dengue", "organization": {"name": "secretaria-de-saude"}}]
    monkeypatch.setattr(ckan, "get_json", lambda url, params: {"result": {"results": resultados}})
    assert ckan.dataset_por_titulo("dengue", "casos de dengue", organizacoes={"secretaria-de-saude"}) is resultados[1]
    assert ckan.dataset_por_titulo("dengue", "casos de dengue", organizacoes={"ninguem"}) is None
    with pytest.raises(ValueError):
        ckan.dataset_por_titulo("dengue", "casos de dengue")


def test_zip_do_ibge_grande_demais_nao_e_descompactado(monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("bairros.csv", "0" * 5000)  # comprime para quase nada
    monkeypatch.setattr(ibge, "get_bytes", lambda url, **k: buf.getvalue())
    monkeypatch.setattr(ibge, "LIMITE_CSV_BYTES", 1000)
    with pytest.raises(ValueError, match="descompactado"):
        ibge.linhas_do_recife()
