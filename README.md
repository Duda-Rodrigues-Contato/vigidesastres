# Sentinela · Vigidesastres

Painel de vigilância em saúde e risco de desastres para a Vigidesastres, da Secretaria de Saúde do Recife.
Projeto acadêmico da CESAR School.

O Sentinela junta, num só lugar, os dados públicos que a equipe consultava em sites e planilhas separados:
chuva, maré, avisos do INMET, arboviroses, áreas de risco, rede de apoio e unidades de saúde. Com esses dados,
gera alertas por distrito sanitário e registra as ações de resposta da equipe.

## O que tem no site

| Tela | Para que serve |
|---|---|
| Painel | Situação de cada distrito: chuva de 24 h e 72 h, previsão, maré, avisos do INMET, alertas abertos. Exporta planilha. |
| Mapa | Distritos, bairros, áreas de risco R3/R4, comunidades, pluviômetros, unidades de saúde, abrigos e escolas. |
| Alertas e Ações | Alertas do sistema e do INMET, com status; ações de resposta registradas pela equipe. |
| Calendário | Risco de cada mês por distrito (atendimentos da Defesa Civil, 2014–2024). Exporta planilha. |
| Análises | Gráficos de calor, chuva, arboviroses e resposta por distrito. |
| Relatórios | Relatório pronto para imprimir ou salvar em PDF. |

## Como funciona

```
Fontes públicas ──coleta──> ETL (python -m etl) ──grava──> MongoDB Atlas (dados das fontes)
                                  │                               │ lê
                                  └─gera alertas──> PostgreSQL <──┴── Site Django <── equipe
                                                    (contas, alertas, ações)
```

- **`etl/`**: coleta das 13 fontes. Cada fonte grava em camadas bronze (bruto), silver (limpo) e gold (pronto para
  as telas). Uma fonte que falha não derruba as outras. Lista: `python -m etl --listar`.
- **`dominio/`**: regras de negócio sem acesso a banco, como os limiares de alerta (`dominio/limiares.py`).
- **`apps/`** e **`vigidesastre/`**: o site Django. Lê as fontes no MongoDB e guarda contas, alertas e ações no
  PostgreSQL (Neon).
- **`ml/`** e **`app_ml.py`**: modelo de demanda da Defesa Civil e painel de demonstração em Streamlit.
- **`docs/`**: entendimento do negócio e dos dados, e as decisões de projeto numeradas em `docs/decisoes/`.

Tecnologias: Python 3.14, Django 6.1, MongoDB Atlas, PostgreSQL (Neon), Tailwind, Leaflet, Chart.js.

## Rodar localmente

```bash
python -m venv .venv
source .venv/Scripts/activate        # Windows (Git Bash). Linux/Mac: source .venv/bin/activate
pip install -r requirements-dev.txt  # tudo: site + ETL/ML + testes
cp .env.example .env                 # preencha MONGO_URI e DATABASE_URL (veja os comentários no arquivo)
python manage.py migrate
python manage.py createsuperuser     # conta de administrador, para aprovar cadastros
python manage.py runserver           # http://127.0.0.1:8000
```

Rotina diária: `./iniciar.sh` atualiza o código, coleta as fontes diárias, aplica migrações, gera os alertas do
dia, calcula a previsão de demanda e abre o site local. O CEMADEN leva cerca de 3 minutos.

| Para | Comando |
|---|---|
| Coletar todas as fontes | `python -m etl` |
| Coletar algumas | `python -m etl mare cemaden` |
| Coletar por frequência | `python -m etl --frequencia diaria` |
| Gerar os alertas do dia | `python manage.py gerar_alertas` |
| Painel de ML (só neste computador) | `streamlit run app_ml.py --server.address 127.0.0.1` |

### Dependências

| Arquivo | Conteúdo |
|---|---|
| `requirements.txt` | Só o site, com versões fixas. É o que o servidor do site instala. |
| `requirements-etl.txt` | Site + coletas, análises e ML. |
| `requirements-dev.txt` | Tudo + ferramentas de teste. |

## Acesso e permissões

- Todo o site exige login. Qualquer pessoa pode se cadastrar em `/cadastro/`, mas a conta nasce desativada.
- O administrador aprova em `/admin/` › Usuários › ação **Aprovar cadastros selecionados**.
- Conta aprovada só consulta. Para mudar status de alertas e registrar ações, a conta precisa estar no grupo
  **Equipe de resposta** (ação **Incluir na Equipe de resposta** no mesmo lugar).
- Login no site e no admin: 5 tentativas erradas bloqueiam a conta por 15 minutos.

## Testes

```bash
python -m pytest -q
```

Os testes usam MongoDB em memória (mongomock) e SQLite: não tocam no Atlas nem no Neon. O GitHub Actions roda a
suíte a cada push (`.github/workflows/testes.yml`).

## Segurança e LGPD

- Fontes com dados pessoais (SINAN, Defesa Civil) são lidas só nos campos necessários e gravadas apenas como
  totais por bairro, ano ou semana (`docs/decisoes/001-lgpd-minimizacao.md`).
- Bibliotecas de CDN com versão fixa e verificação de integridade (SRI); Tailwind servido pelo próprio site.
- Downloads do ETL só por HTTPS e de hosts conhecidos, com limite de tamanho e de tempo.
- Em produção: cookies só por HTTPS, redirecionamento para HTTPS e HSTS.
- O painel de ML não tem login: só escuta em `127.0.0.1` (`.streamlit/config.toml`). Rode a partir da raiz do
  repositório.
