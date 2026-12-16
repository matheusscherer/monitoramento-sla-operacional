# Torre de Controle — Monitoramento de SLA & OTIF

[![CI](https://github.com/matheusscherer/monitoramento-sla-operacional/actions/workflows/ci.yml/badge.svg)](https://github.com/matheusscherer/monitoramento-sla-operacional/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-%3E%3D1.38.0-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-%3E%3D2.2.0-150458?style=flat-square&logo=pandas&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-%3E%3D5.24.0-3F4F75?style=flat-square&logo=plotly&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-CTEs%20%26%20Window%20Functions-003B57?style=flat-square&logo=sqlite&logoColor=white)
![Pytest](https://img.shields.io/badge/Tests-Pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white)
![Modo](https://img.shields.io/badge/Execu%C3%A7%C3%A3o-100%25%20Local%20Offline-2EA043?style=flat-square)

Aplicação analítica local para monitoramento de eficiência logística, cálculo de **SLA** (*Service Level Agreement*), **OTIF** (*On-Time In-Full*), ranking de criticidade por hub, Pareto de causas de atraso e impacto financeiro de multas contratuais sobre uma base SQLite indexada.

---

## Problema Real Resolvido

Operações logísticas frequentemente sabem o volume total de entregas, mas não enxergam com rapidez **onde** o SLA está quebrando, **qual motivo** concentra a maior parte das penalidades financeiras e **como** o desempenho evolui semana a semana.

Este projeto resolve essa visibilidade com:
- **Identificação de gargalos operacionais** por hub de origem e transportadora (com desvio simulado concentrado em `HUB-NSR-03` e `TransRápido RS`);
- **Cálculo auditável de multas por quebra de SLA** (`R$ 15,00` fixo + `4%` sobre o valor do pedido);
- **Consultas SQL analíticas explícitas** usando **CTEs** e **Window Functions** (`RANK() OVER`, `SUM() OVER`, `LAG() OVER`), com inspetor SQL direto no dashboard.

---

## Arquitetura e Fluxo de Dados

![Arquitetura da Torre de Controle SLA e OTIF](assets/architecture.svg)

### Estrutura do Projeto

```text
monitoramento-sla-operacional/
├── .github/
│   └── workflows/
│       └── ci.yml           # Pipeline GitHub Actions (instalação + python -m pytest -v)
├── app.py                   # Dashboard Streamlit (filtros, KPIs, gráficos Plotly e auditoria SQL)
├── requirements.txt         # Dependências Python (streamlit, pandas, numpy, plotly, pytest)
├── assets/
│   └── architecture.svg     # Diagrama visual da arquitetura e validações
├── scripts/
│   └── demo_run.py          # Demonstração local em terminal (dados temporários + alertas)
├── src/
│   ├── __init__.py
│   ├── database.py          # Gerador determinístico (seed=42) e inicialização do SQLite + índices
│   └── queries.py           # Consultas SQL (CTEs / Window Functions) com binding parametrizado (?)
└── tests/
    └── test_sla_queries.py  # Testes Pytest (gerador, 4 consultas SQLite e ValueError)
```

> **Nota sobre estado local:** ao executar `app.py`, o banco `data/operacoes_sla.db` é criado automaticamente (ignorado no `.gitignore`).

<!-- Evidência visual: arraste seu .mp4 no editor do GitHub ou salve um GIF em assets/demo.gif e adicione:
![Demonstração](assets/demo.gif)
-->

---

## Como Rodar Localmente

### 1. Pré-requisitos e instalação

```bash
git clone https://github.com/matheusscherer/monitoramento-sla-operacional.git
cd monitoramento-sla-operacional
python -m venv .venv
```

No Windows (PowerShell):

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

No Linux/macOS:

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Demonstração rápida no terminal (sem alterar o disco)

Ideal para validar o motor analítico, ver o ranking de gargalos e checar o bloqueio de consulta inválida:

```bash
python scripts/demo_run.py
```

Parâmetros opcionais:

```bash
python scripts/demo_run.py --registros 5000 --seed 42
```

### 3. Executar o Dashboard Streamlit

```bash
streamlit run app.py
```

O script `inicializar_banco()` cria `data/operacoes_sla.db` automaticamente na primeira execução com 10.000 registros simulados e 3 índices (`data_pedido`, `hub_origem`, `transportadora`).

---

## Testes (`pytest`) e Integração Contínua (CI)

A suíte automatizada em [`tests/test_sla_queries.py`](tests/test_sla_queries.py) valida:
1. **`gerar_dados_operacionais()`**: retorno de `DataFrame` não vazio, contagem de linhas, colunas esperadas e valores válidos de `status_sla`.
2. **`obter_query_sql()`**: validação dos templates das 4 consultas (`kpis_gerais`, `ranking_hubs`, `evolucao_semanal`, `pareto_ocorrencias`) e rejeição via `ValueError` para nomes não mapeados.
3. **`executar_consulta()`**: execução das 4 consultas sobre um banco SQLite temporário (`tmp_path`), verificando schema de saída e ausência de placeholders `?` no SQL de auditoria.

Para rodar os testes localmente:

```bash
python -m pytest -v
```

### GitHub Actions

O workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) é executado automaticamente em eventos de `push` e `pull_request` na branch `main`, instalando as dependências de `requirements.txt` e rodando `python -m pytest -v` em Python 3.12.
