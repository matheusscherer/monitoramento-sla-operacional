"""Testes unitários e de integração local para geração de dados e consultas SQL."""

from __future__ import annotations

import contextlib
import gc
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.database import gerar_dados_operacionais
from src.queries import executar_consulta, obter_query_sql

COLUNAS_ESPERADAS = {
    "pedido_id",
    "data_pedido",
    "hub_origem",
    "transportadora",
    "categoria",
    "valor_pedido",
    "sla_contratado_horas",
    "tempo_real_horas",
    "desvio_horas",
    "status_sla",
    "in_full",
    "custo_penalidade",
    "motivo_ocorrencia",
}

CONSULTAS_COLUNAS_ESPERADAS = {
    "kpis_gerais": {
        "total_pedidos",
        "taxa_sla_pct",
        "taxa_otif_pct",
        "total_quebras",
        "perda_financeira_total",
        "atraso_medio_horas",
    },
    "ranking_hubs": {
        "ranking_criticidade",
        "hub_origem",
        "volume_pedidos",
        "quebras_sla",
        "sla_pct",
        "impacto_financeiro",
        "share_perda_pct",
    },
    "evolucao_semanal": {
        "semana",
        "pedidos",
        "sla_pct",
        "sla_semana_anterior",
        "variacao_pp",
        "multa_semanal",
    },
    "pareto_ocorrencias": {
        "motivo_ocorrencia",
        "ocorrencias",
        "custo_associado",
        "acumulado_pareto_pct",
    },
}


@pytest.fixture()
def banco_sqlite_temporario(tmp_path: Path) -> tuple[Path, list[str], list[str]]:
    """Cria um banco SQLite temporário populado com dados simulados para testes."""
    df = gerar_dados_operacionais(qtd_registros=300, seed=42)
    db_path = tmp_path / "test_operacoes_sla.db"

    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        with conn:
            df.to_sql("entregas", conn, if_exists="replace", index=False)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_entregas_data ON entregas(data_pedido);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_entregas_hub ON entregas(hub_origem);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_entregas_transp ON entregas(transportadora);")

    hubs = sorted(df["hub_origem"].unique().tolist())
    transportadoras = sorted(df["transportadora"].unique().tolist())

    yield db_path, hubs, transportadoras

    gc.collect()


def test_gerar_dados_operacionais_estrutura_basica() -> None:
    """Garante que o gerador retorna DataFrame não vazio com as colunas esperadas."""
    df = gerar_dados_operacionais(qtd_registros=200, seed=42)

    assert isinstance(df, pd.DataFrame)
    assert not df.empty
    assert len(df) == 200
    assert COLUNAS_ESPERADAS.issubset(df.columns)
    assert set(df["status_sla"].unique()).issubset({"DENTRO_SLA", "QUEBRA_SLA"})


@pytest.mark.parametrize("nome_consulta", list(CONSULTAS_COLUNAS_ESPERADAS.keys()))
def test_obter_query_sql_retorna_template_valido(nome_consulta: str) -> None:
    """Verifica se cada consulta mapeada retorna SQL com placeholders de filtro."""
    sql = obter_query_sql(nome_consulta)

    assert isinstance(sql, str)
    assert sql.strip()
    assert "{hubs}" in sql
    assert "{transportadoras}" in sql


def test_obter_query_sql_inexistente_levanta_value_error() -> None:
    """Garante bloqueio via ValueError quando uma consulta não existe no mapeamento."""
    with pytest.raises(ValueError, match="Consulta SQL não mapeada"):
        obter_query_sql("consulta_inexistente")


@pytest.mark.parametrize("nome_consulta,colunas_esperadas", CONSULTAS_COLUNAS_ESPERADAS.items())
def test_executar_consulta_em_sqlite_temporario(
    banco_sqlite_temporario: tuple[Path, list[str], list[str]],
    nome_consulta: str,
    colunas_esperadas: set[str],
) -> None:
    """Executa as 4 consultas analíticas no SQLite temporário e valida o schema retornado."""
    db_path, hubs, transportadoras = banco_sqlite_temporario

    df_resultado, sql_exibicao = executar_consulta(
        db_path=db_path,
        nome_consulta=nome_consulta,
        hubs=hubs,
        transportadoras=transportadoras,
    )

    assert isinstance(df_resultado, pd.DataFrame)
    assert not df_resultado.empty
    assert colunas_esperadas.issubset(df_resultado.columns)
    assert "?" not in sql_exibicao
    assert hubs[0] in sql_exibicao
