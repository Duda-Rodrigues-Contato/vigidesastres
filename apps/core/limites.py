"""Limite de tentativas: login (no /entrar/ e no /admin/) e cadastro.

Contadores no cache do Django, que em produção fica no próprio banco (CACHES em settings.py):
assim todos os processos e instâncias (na Vercel, cada requisição pode cair numa diferente)
somam no mesmo contador.

O IP vem de REMOTE_ADDR. Atrás de um proxy (PROXY_HTTPS=1), todos chegariam com o IP do
proxy; então o IP é o último item do X-Forwarded-For, o que o próprio proxy acrescentou
(os da esquerda quem manda é o cliente e podem ser falsos).

A janela é fixa: o bloqueio acaba 15 minutos depois da primeira falha, mesmo que alguém
continue errando a senha. Um atacante ainda consegue bloquear uma conta por 15 minutos de
cada vez: é o preço do bloqueio por conta.
"""

import time

from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.dispatch import receiver

JANELA_SEGUNDOS = 15 * 60
MAX_FALHAS_POR_CONTA = 5
MAX_FALHAS_POR_IP = 30
MAX_CADASTROS_POR_IP = 5
JANELA_CADASTRO_SEGUNDOS = 60 * 60


def _ip(request):
    if request is None:
        return "?"
    if getattr(settings, "CONFIAR_X_FORWARDED_FOR", False):
        encaminhado = [p.strip() for p in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if p.strip()]
        if encaminhado:
            return encaminhado[-1]
    return request.META.get("REMOTE_ADDR") or "?"


def _chave_conta(identificador):
    return f"login:conta:{(identificador or '').strip().lower()}"


def _chave_ip(request):
    return f"login:ip:{_ip(request)}"


def _agora():
    return time.time()


def _contagem(chave):
    valor = cache.get(chave)
    if not valor or valor["ate"] <= _agora():
        return 0
    return valor["n"]


def _somar(chave, janela):
    # Janela fixa: o prazo ("ate") nasce na primeira falha e é regravado igual a cada soma.
    # (O incr do cache em banco regrava com o prazo padrão, por isso o contador guarda o próprio.)
    agora = _agora()
    valor = cache.get(chave)
    if not valor or valor["ate"] <= agora:
        valor = {"n": 0, "ate": agora + janela}
    valor["n"] += 1
    cache.set(chave, valor, max(1, int(valor["ate"] - agora) + 1))


def login_bloqueado(request, identificador):
    return (_contagem(_chave_conta(identificador)) >= MAX_FALHAS_POR_CONTA
            or _contagem(_chave_ip(request)) >= MAX_FALHAS_POR_IP)


def cadastro_bloqueado(request):
    return _contagem(f"cadastro:ip:{_ip(request)}") >= MAX_CADASTROS_POR_IP


def registrar_cadastro(request):
    _somar(f"cadastro:ip:{_ip(request)}", JANELA_CADASTRO_SEGUNDOS)


@receiver(user_login_failed)
def _contar_falha(sender, credentials, request=None, **kwargs):
    _somar(_chave_conta(credentials.get("username")), JANELA_SEGUNDOS)
    _somar(_chave_ip(request), JANELA_SEGUNDOS)


@receiver(user_logged_in)
def _zerar_conta(sender, request, user, **kwargs):
    cache.delete(_chave_conta(user.get_username()))


class BackendComLimite(ModelBackend):
    """ModelBackend que recusa a senha enquanto a conta ou o IP estiverem bloqueados.

    Vale para qualquer tela que chame authenticate(): o /entrar/ e o login do /admin/.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        nome = username if username is not None else kwargs.get(self._campo_usuario())
        if login_bloqueado(request, nome):
            return None
        return super().authenticate(request, username=username, password=password, **kwargs)

    @staticmethod
    def _campo_usuario():
        from django.contrib.auth import get_user_model
        return get_user_model().USERNAME_FIELD
