"""Configuração de produção (Vercel): sobe segura ou não sobe. Cada caso num processo novo,
porque o settings só é lido uma vez por processo."""

import json
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CHAVE = "k" * 60
BANCO = "postgres://usuario:senha@exemplo.neon.tech/banco"
LER = ("import json, django; from django.conf import settings as s; django.setup(); print(json.dumps({"
       "'debug': s.DEBUG, 'hosts': s.ALLOWED_HOSTS, 'proxy': getattr(s, 'SECURE_PROXY_SSL_HEADER', None), "
       "'xff': s.CONFIAR_X_FORWARDED_FOR, 'cache': s.CACHES['default']['BACKEND'], "
       "'cookie_seguro': getattr(s, 'SESSION_COOKIE_SECURE', False), 'banco': s.DATABASES['default']['ENGINE']}))")


def _settings(**env):
    # variáveis vazias de propósito: o load_dotenv não preenche o que já existe (nem que seja vazio)
    base = {k: v for k, v in os.environ.items() if k not in ("PYTEST_VERSION", "DEBUG", "VERCEL")}
    base.update({"DJANGO_SETTINGS_MODULE": "vigidesastre.settings", "SECRET_KEY": "", "DATABASE_URL": "",
                 "ALLOWED_HOSTS": "", "VERCEL_URL": "", "VERCEL_BRANCH_URL": "", "VERCEL_PROJECT_PRODUCTION_URL": ""})
    base.update(env)
    r = subprocess.run([sys.executable, "-c", LER], cwd=RAIZ, env=base, capture_output=True, text=True)
    return (json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else None), r.stderr


def test_na_vercel_sem_secret_key_nao_sobe():
    cfg, erro = _settings(VERCEL="1", DATABASE_URL=BANCO, VERCEL_URL="x.vercel.app")
    assert cfg is None and "SECRET_KEY" in erro


def test_na_vercel_com_a_chave_de_desenvolvimento_nao_sobe():
    cfg, erro = _settings(VERCEL="1", SECRET_KEY="django-insecure-dev-only", DATABASE_URL=BANCO,
                          VERCEL_URL="x.vercel.app")
    assert cfg is None and "SECRET_KEY" in erro


def test_na_vercel_sem_banco_nao_sobe():
    cfg, erro = _settings(VERCEL="1", SECRET_KEY=CHAVE, VERCEL_URL="x.vercel.app")
    assert cfg is None and "DATABASE_URL" in erro


def test_na_vercel_configurada_sobe_segura():
    cfg, erro = _settings(VERCEL="1", SECRET_KEY=CHAVE, DATABASE_URL=BANCO, VERCEL_URL="x-abc.vercel.app",
                          VERCEL_PROJECT_PRODUCTION_URL="sentinela.vercel.app")
    assert cfg is not None, erro
    assert cfg["debug"] is False and cfg["cookie_seguro"] is True
    assert cfg["proxy"] == ["HTTP_X_FORWARDED_PROTO", "https"]   # sem isso, loop de redirecionamento
    assert cfg["xff"] is True
    assert {"x-abc.vercel.app", "sentinela.vercel.app"} <= set(cfg["hosts"])
    assert cfg["cache"].endswith("DatabaseCache") and cfg["banco"].endswith("postgresql")


def test_local_continua_em_modo_de_desenvolvimento():
    cfg, erro = _settings()
    assert cfg is not None, erro
    assert cfg["debug"] is True and cfg["proxy"] is None
