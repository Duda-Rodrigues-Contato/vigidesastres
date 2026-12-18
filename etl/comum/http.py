"""Requisições com tempo limite, nova tentativa e User-Agent.

Antes, cada conector tinha a sua cópia desta lógica. Agora uma correção
aqui vale para todos.

Proteções (auditoria de segurança):
- tamanho máximo da resposta e prazo total do download: um servidor que manda
  arquivo enorme não estoura a memória do ETL. O prazo total é conferido a cada
  pedaço de 64 KB; quem segura um pedaço parado é o timeout de cada leitura
  (config.TIMEOUT). Um servidor que pinga 1 byte por vez, logo abaixo desse
  timeout, ainda consegue alongar o download: o tamanho máximo limita o estrago;
- get_bytes só baixa https de hosts conhecidos (config.HOSTS_DOWNLOAD) e confere
  cada redirecionamento antes de segui-lo: uma URL vinda dos metadados do portal
  não faz o ETL buscar endereço interno da rede.
"""

import time
from urllib.parse import urljoin, urlparse

import requests

from etl import config


class DownloadRecusado(Exception):
    """Download barrado por regra (host, tamanho, prazo). Não é falha de rede: não tenta de novo."""


def _com_tentativas(fazer, descricao):
    for tentativa in range(1, config.TENTATIVAS + 1):
        try:
            resposta = fazer()
            resposta.raise_for_status()
            return resposta
        except requests.RequestException as erro:
            if tentativa == config.TENTATIVAS:
                raise
            espera = 2**tentativa
            print(f"  falha em {descricao} ({erro}); nova tentativa em {espera}s")
            time.sleep(espera)


def conferir_url(url):
    """Erro se a URL não for https num host de config.HOSTS_DOWNLOAD."""
    partes = urlparse(url)
    host = (partes.hostname or "").lower()
    if partes.scheme != "https" or host not in config.HOSTS_DOWNLOAD:
        raise DownloadRecusado(f"download recusado: {url!r} não é https num host permitido "
                               f"({', '.join(sorted(config.HOSTS_DOWNLOAD))})")
    return url


def _ler_corpo(resposta, limite_bytes, prazo):
    """Lê o corpo aos pedaços, parando se passar do tamanho ou do prazo total."""
    declarado = resposta.headers.get("Content-Length")
    if declarado and declarado.isdigit() and int(declarado) > limite_bytes:
        resposta.close()
        raise DownloadRecusado(f"resposta de {int(declarado):,} bytes passa do limite de {limite_bytes:,}")
    partes, total = [], 0
    for pedaco in resposta.iter_content(chunk_size=64 * 1024):
        total += len(pedaco)
        if total > limite_bytes:
            resposta.close()
            raise DownloadRecusado(f"resposta passou do limite de {limite_bytes:,} bytes")
        if time.monotonic() > prazo:
            resposta.close()
            raise DownloadRecusado("download passou do prazo total")
        partes.append(pedaco)
    resposta._content = b"".join(partes)  # .content/.json() passam a ler o que já foi baixado
    return resposta


def _baixar(url, params, timeout, limite_bytes, prazo_segundos, conferir_hosts):
    prazo = time.monotonic() + prazo_segundos
    for _ in range(config.MAX_REDIRECIONAMENTOS + 1):
        if conferir_hosts:
            conferir_url(url)
        resposta = requests.get(url, params=params, headers=config.HEADERS, timeout=timeout,
                                allow_redirects=not conferir_hosts, stream=True)
        if conferir_hosts and resposta.is_redirect:
            # segue o redirecionamento só depois de conferir o destino
            url, params = urljoin(url, resposta.headers["Location"]), None
            resposta.close()
            continue
        if not resposta.ok:
            return resposta  # _com_tentativas decide (raise_for_status)
        return _ler_corpo(resposta, limite_bytes, prazo)
    raise DownloadRecusado(f"redirecionamentos demais a partir de {url}")


def get_json(url, params=None, timeout=None, limite_bytes=None):
    timeout = timeout or config.TIMEOUT
    return _com_tentativas(
        lambda: _baixar(url, params, timeout, limite_bytes or config.LIMITE_JSON_BYTES,
                        max(timeout * 5, config.PRAZO_MINIMO_SEGUNDOS), conferir_hosts=False),
        url,
    ).json()


def get_bytes(url, params=None, timeout=None, limite_bytes=None):
    timeout = timeout or config.TIMEOUT
    return _com_tentativas(
        lambda: _baixar(url, params, timeout, limite_bytes or config.LIMITE_DOWNLOAD_BYTES,
                        max(timeout * 5, config.PRAZO_MINIMO_SEGUNDOS), conferir_hosts=True),
        url,
    ).content
