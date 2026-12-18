# Vigidesastres

Painel de vigilância de desastres e arboviroses do Recife (Django + MongoDB + PostgreSQL).

## Rodar localmente

```bash
python -m venv .venv
source .venv/Scripts/activate        # Windows (Git Bash). Linux/Mac: source .venv/bin/activate
pip install -r requirements-dev.txt  # tudo: site + ETL/ML + testes
cp .env.example .env                 # preencha MONGO_URI (sem ele, mapa e dashboard ficam sem dados)
python manage.py migrate
python -m etl --listar               # fontes de dados disponíveis
python -m etl mare cemaden previsao avisos_inmet infodengue
python manage.py gerar_alertas
python manage.py runserver
```

Atalho: `bash iniciar.sh` faz tudo isso (menos criar o ambiente e o `.env`).

## Testes

```bash
python -m pytest -q
```

Os testes usam MongoDB em memória (mongomock) e SQLite: não tocam no Atlas nem no Neon.

## Mais

Decisões de arquitetura em `docs/decisoes/`.

## Deploy na Vercel

Só o site Django vai para a Vercel; ETL e painel de ML rodam fora dela.

- `requirements.txt` tem só o que o site usa (versões fixas). ETL/ML: `requirements-etl.txt`. Testes: `requirements-dev.txt`.
- A Vercel acha o Django pelo `manage.py`, roda o `collectstatic` (porque há `STATIC_ROOT`) e serve os estáticos pelo CDN.
- Python: `.python-version`. Arquivos fora do pacote: `.vercelignore`.

Variáveis em Settings › Environment Variables (Production **e** Preview; o build também lê):
`SECRET_KEY` (longa e nova, não a do desenvolvimento), `DATABASE_URL`, `MONGO_URI`, `MONGO_BANCO`.
Deixe ligado "Enable access to System Environment Variables" (o site usa `VERCEL` e `VERCEL_URL`).
Domínio próprio: acrescente em `ALLOWED_HOSTS` (e em `CSRF_TRUSTED_ORIGINS` com `https://`).

A Vercel não roda migração: antes de cada deploy que traga migração nova, rode
`python manage.py migrate` apontando para o banco de produção (cria também a tabela de cache).
