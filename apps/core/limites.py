"""Limite de tentativas: login (no /entrar/ e no /admin/) e cadastro.

Contadores no cache do Django. Com um processo só (runserver) o cache em memória basta;
em produção com vários processos, configure um cache compartilhado (Redis, banco) em CACHES,
senão cada processo conta sozinho.

O IP vem de REMOTE_ADDR. Atrás de um proxy (PROXY_HTTPS=1), todos chegariam com o IP do
proxy; então o IP é o último item do X-Forwarded-For, o que o próprio proxy acrescentou
(os da esquerda quem manda é o cliente e podem ser falsos).

A janela é fixa: o bloqueio acaba 15 minutos depois da primeira falha, mesmo que alguém
continue errando a senha. Um atacante ainda consegue bloquear uma conta por 15 minutos de
cada vez: é o preço do bloqueio por conta.
"""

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


def _somar(chave, janela):
    # janela fixa: o add cria o contador com o prazo; o incr soma sem renovar o prazo
    if not cache.add(chave, 1, janela):
        try:
            cache.incr(chave)
        except ValueError:  # expirou entre o add e o incr
            cache.add(chave, 1, janela)


def login_bloqueado(request, identificador):
    return (cache.get(_chave_conta(identificador), 0) >= MAX_FALHAS_POR_CONTA
            or cache.get(_chave_ip(request), 0) >= MAX_FALHAS_POR_IP)


def cadastro_bloqueado(request):
    return cache.get(f"cadastro:ip:{_ip(request)}", 0) >= MAX_CADASTROS_POR_IP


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
