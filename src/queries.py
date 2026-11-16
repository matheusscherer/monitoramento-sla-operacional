import sqlite3
from pathlib import Path
import pandas as pd


def obter_query_sql(nome_consulta: str) -> str:
    """Retorna a query SQL analítica correspondente usando CTEs e Window Functions."""
    match nome_consulta:
        case "kpis_gerais":
            return """
            WITH base_metricas AS (
                SELECT
                    COUNT(*) AS total_pedidos,
                    SUM(CASE WHEN status_sla = 'DENTRO_SLA' THEN 1 ELSE 0 END) AS pedidos_no_prazo,
                    SUM(CASE WHEN status_sla = 'DENTRO_SLA' AND in_full = 1 THEN 1 ELSE 0 END) AS pedidos_otif,
                    SUM(CASE WHEN status_sla = 'QUEBRA_SLA' THEN 1 ELSE 0 END) AS total_quebras,
                    SUM(custo_penalidade) AS perda_financeira_total,
                    AVG(CASE WHEN status_sla = 'QUEBRA_SLA' THEN desvio_horas END) AS atraso_medio_horas
                FROM entregas
                WHERE hub_origem IN ({hubs})
                  AND transportadora IN ({transportadoras})
            )
            SELECT
                total_pedidos,
                ROUND((pedidos_no_prazo * 100.0) / NULLIF(total_pedidos, 0), 2) AS taxa_sla_pct,
                ROUND((pedidos_otif * 100.0) / NULLIF(total_pedidos, 0), 2) AS taxa_otif_pct,
                total_quebras,
                ROUND(perda_financeira_total, 2) AS perda_financeira_total,
                ROUND(COALESCE(atraso_medio_horas, 0), 1) AS atraso_medio_horas
            FROM base_metricas;
            """

        case "ranking_hubs":
            return """
            WITH metricas_hub AS (
                SELECT
                    hub_origem,
                    COUNT(*) AS volume_pedidos,
                    SUM(CASE WHEN status_sla = 'QUEBRA_SLA' THEN 1 ELSE 0 END) AS quebras_sla,
                    ROUND(
                        SUM(CASE WHEN status_sla = 'DENTRO_SLA' THEN 1 ELSE 0 END) * 100.0 / COUNT(*),
                        2
                    ) AS sla_pct,
                    ROUND(SUM(custo_penalidade), 2) AS impacto_financeiro
                FROM entregas
                WHERE hub_origem IN ({hubs})
                  AND transportadora IN ({transportadoras})
                GROUP BY hub_origem
            )
            SELECT
                RANK() OVER (ORDER BY impacto_financeiro DESC) AS ranking_criticidade,
                hub_origem,
                volume_pedidos,
                quebras_sla,
                sla_pct,
                impacto_financeiro,
                ROUND(
                    impacto_financeiro * 100.0 / SUM(impacto_financeiro) OVER (),
                    2
                ) AS share_perda_pct
            FROM metricas_hub
            ORDER BY ranking_criticidade;
            """

        case "evolucao_semanal":
            return """
            WITH serie_semanal AS (
                SELECT
                    strftime('%Y-W%W', data_pedido) AS semana,
                    COUNT(*) AS pedidos,
                    ROUND(
                        SUM(CASE WHEN status_sla = 'DENTRO_SLA' THEN 1 ELSE 0 END) * 100.0 / COUNT(*),
                        2
                    ) AS sla_pct,
                    ROUND(SUM(custo_penalidade), 2) AS multa_semanal
                FROM entregas
                WHERE hub_origem IN ({hubs})
                  AND transportadora IN ({transportadoras})
                GROUP BY strftime('%Y-W%W', data_pedido)
            )
            SELECT
                semana,
                pedidos,
                sla_pct,
                LAG(sla_pct) OVER (ORDER BY semana) AS sla_semana_anterior,
                ROUND(sla_pct - LAG(sla_pct) OVER (ORDER BY semana), 2) AS variacao_pp,
                multa_semanal
            FROM serie_semanal
            ORDER BY semana;
            """

        case "pareto_ocorrencias":
            return """
            WITH causas AS (
                SELECT
                    motivo_ocorrencia,
                    COUNT(*) AS ocorrencias,
                    ROUND(SUM(custo_penalidade), 2) AS custo_associado
                FROM entregas
                WHERE status_sla = 'QUEBRA_SLA'
                  AND hub_origem IN ({hubs})
                  AND transportadora IN ({transportadoras})
                GROUP BY motivo_ocorrencia
            )
            SELECT
                motivo_ocorrencia,
                ocorrencias,
                custo_associado,
                ROUND(
                    SUM(custo_associado) OVER (ORDER BY custo_associado DESC) * 100.0
                    / SUM(custo_associado) OVER (),
                    2
                ) AS acumulado_pareto_pct
            FROM causas
            ORDER BY custo_associado DESC;
            """

        case _:
            raise ValueError(f"Consulta SQL não mapeada: {nome_consulta}")


def executar_consulta(
    db_path: Path,
    nome_consulta: str,
    hubs: list[str],
    transportadoras: list[str],
) -> tuple[pd.DataFrame, str]:
    """Executa a query parametrizada de forma segura e retorna o DataFrame e o SQL formatado."""
    query_template = obter_query_sql(nome_consulta)

    placeholders_hubs = ",".join("?" for _ in hubs)
    placeholders_transp = ",".join("?" for _ in transportadoras)

    sql_executavel = query_template.format(
        hubs=placeholders_hubs,
        transportadoras=placeholders_transp,
    )

    sql_exibicao = query_template.format(
        hubs=", ".join(f"'{h}'" for h in hubs),
        transportadoras=", ".join(f"'{t}'" for t in transportadoras),
    )

    params = [*hubs, *transportadoras]

    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(sql_executavel, conn, params=params)

    return df, sql_exibicao.strip()
