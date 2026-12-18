"""Configuração central do ETL. Credenciais vêm do .env, nunca do código."""

import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

# Destino das camadas. Hoje tudo vai para o MongoDB; quando o Postgres
# (Neon) for ativado, silver e gold passam para lá trocando esta variável.
DESTINO = os.getenv("ETL_DESTINO", "mongo")  # "mongo" | "postgres" (futuro)

MONGO_URI = os.getenv("MONGO_URI")
MONGO_BANCO = os.getenv("MONGO_BANCO", "Recife")
DATABASE_URL = os.getenv("DATABASE_URL")  # Postgres/Neon, ainda não usado

HEADERS = {"User-Agent": "Vigidesastres/0.1 (projeto academico CESAR School)"}
TIMEOUT = 60
TENTATIVAS = 3

CKAN_RECIFE = "https://dados.recife.pe.gov.br/api/3/action"

# Limites dos downloads (etl/comum/http.py): nenhuma fonte de verdade chega perto deles.
LIMITE_DOWNLOAD_BYTES = 500 * 1024 * 1024   # get_bytes (o maior é o histórico anual do INMET)
LIMITE_JSON_BYTES = 100 * 1024 * 1024       # get_json
PRAZO_MINIMO_SEGUNDOS = 300                  # prazo total do download: max(5 x timeout, isto)
MAX_REDIRECIONAMENTOS = 5
# get_bytes só baixa https destes hosts (URLs de recurso vêm dos metadados do portal)
HOSTS_DOWNLOAD = {
    "dados.recife.pe.gov.br",   # portal de dados abertos (CKAN)
    "ckan-storage-download.app.emprel.gov.br",  # para onde o portal redireciona os arquivos (Emprel)
    "ftp.ibge.gov.br",          # censo por bairro
    "apiprevmet3.inmet.gov.br", # avisos do INMET
    "portal.inmet.gov.br",      # histórico das estações do INMET
}
# Teto da leitura paginada do datastore do CKAN (as tabelas de verdade têm poucas dezenas de milhares)
MAX_LINHAS_DATASTORE = 1_000_000
DIR_REFERENCIA = RAIZ / "data" / "referencia"
