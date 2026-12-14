"""Demonstração local em terminal do fluxo analítico de SLA & OTIF.

Executa geração de dados simulados em banco SQLite temporário, roda as 4 consultas
analíticas (CTEs e Window Functions) de ``src.queries`` e destaca gargalos operacionais,
quedas semanais e validação de consulta não mapeada.
"""

from __future__ import annotations

import argparse
import contextlib
import gc
import sqlite3
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.database import gerar_dados_operacionais
from src.queries import executar_consulta, obter_query_sql


def _preparar_banco_temporario(db_path: Path, qtd_registros: int, seed: int) -> pd.DataFrame:
    """Gera dados fictícios seguros e popula um banco SQLite temporário com índices."""
    df = gerar_dados_operacionais(qtd_registros=qtd_registros, seed=seed)
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        with conn:
            df.to_sql("entregas", conn, if_exists="replace", index=False)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_entregas_data ON entregas(data_pedido);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_entregas_hub ON entregas(hub_origem);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_entregas_transp ON entregas(transportadora);")
    return df


def _formatar_moeda_brl(valor: float) -> str:
    """Formata valores numéricos no padrão monetário brasileiro."""
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _imprimir_cabecalho(titulo: str) -> None:
    print()
    print("=" * 78)
    print(titulo)
    print("=" * 78)


def _executar_demo(qtd_registros: int, seed: int) -> None:
    """Executa o fluxo completo e imprime o diagnóstico operacional no terminal."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    _imprimir_cabecalho("TORRE DE CONTROLE SLA & OTIF — DEMONSTRAÇÃO LOCAL (DADOS SIMULADOS)")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
        db_path = Path(tmp_dir) / "demo_operacoes_sla.db"
        df_bruto = _preparar_banco_temporario(db_path, qtd_registros=qtd_registros, seed=seed)

        hubs = sorted(df_bruto["hub_origem"].unique().tolist())
        transportadoras = sorted(df_bruto["transportadora"].unique().tolist())

        print(f"[1/5] Base carregada em SQLite temporário: {len(df_bruto)} entregas (seed={seed})")
        print(f"      Hubs monitorados ({len(hubs)}): {', '.join(hubs)}")
        print(f"      Transportadoras  ({len(transportadoras)}): {', '.join(transportadoras)}")

        # 2. KPIs Gerais
        df_kpis, _ = executar_consulta(db_path, "kpis_gerais", hubs, transportadoras)
        kpi = df_kpis.iloc[0]

        _imprimir_cabecalho("[2/5] INDICADORES EXECUTIVOS (CTE: kpis_gerais)")
        print(f"  Volume Total          : {int(kpi['total_pedidos'])}")
        print(f"  SLA Cumprido          : {kpi['taxa_sla_pct']:.2f}%")
        print(f"  OTIF (On-Time In-Full): {kpi['taxa_otif_pct']:.2f}%")
        print(f"  Quebras de SLA        : {int(kpi['total_quebras'])}")
        print(f"  Atraso Médio (Quebra) : +{kpi['atraso_medio_horas']:.1f}h")
        print(f"  Perda com Penalidades : {_formatar_moeda_brl(float(kpi['perda_financeira_total']))}")

        # 3. Ranking de Hubs e Detecção de Gargalo
        df_hubs, _ = executar_consulta(db_path, "ranking_hubs", hubs, transportadoras)
        _imprimir_cabecalho("[3/5] RANKING DE CRITICIDADE POR HUB (RANK / SUM OVER)")
        for _, row in df_hubs.iterrows():
            alerta = " <-- GARGALO PRINCIPAL" if int(row["ranking_criticidade"]) == 1 else ""
            print(
                f"  #{int(row['ranking_criticidade'])} {row['hub_origem']:<15} | "
                f"Pedidos: {int(row['volume_pedidos']):>4} | "
                f"Quebras: {int(row['quebras_sla']):>4} | "
                f"SLA: {row['sla_pct']:>5.2f}% | "
                f"Multas: {_formatar_moeda_brl(float(row['impacto_financeiro'])):>12} "
                f"({row['share_perda_pct']:>5.2f}%){alerta}"
            )

        # Verificação específica de anomalia combinando hub crítico x SLA médio
        hub_critico = df_hubs.iloc[0]
        pior_sla_hub = df_hubs.sort_values("sla_pct").iloc[0]
        print()
        print(
            f"  [ANOMALIA DETECTADA] Maior impacto financeiro em {hub_critico['hub_origem']} "
            f"({hub_critico['share_perda_pct']:.2f}% das multas) | "
            f"Menor SLA em {pior_sla_hub['hub_origem']} ({pior_sla_hub['sla_pct']:.2f}%)."
        )

        # 4. Pareto de Ocorrências & Evolução Semanal
        df_pareto, _ = executar_consulta(db_path, "pareto_ocorrencias", hubs, transportadoras)
        _imprimir_cabecalho("[4/5] PARETO DE CAUSAS DE QUEBRA DE SLA (SUM OVER ORDER BY)")
        for _, row in df_pareto.iterrows():
            print(
                f"  - {row['motivo_ocorrencia']:<25} | "
                f"Ocorrências: {int(row['ocorrencias']):>4} | "
                f"Custo: {_formatar_moeda_brl(float(row['custo_associado'])):>12} | "
                f"Acumulado: {row['acumulado_pareto_pct']:>6.2f}%"
            )

        df_semanal, _ = executar_consulta(db_path, "evolucao_semanal", hubs, transportadoras)
        quedas = df_semanal.dropna(subset=["variacao_pp"]).sort_values("variacao_pp")
        if not quedas.empty:
            pior_semana = quedas.iloc[0]
            print()
            print(
                f"  [VARIAÇÃO SEMANAL (LAG)] Maior queda em {pior_semana['semana']}: "
                f"{pior_semana['variacao_pp']:+.2f} p.p. "
                f"(de {pior_semana['sla_semana_anterior']:.2f}% para {pior_semana['sla_pct']:.2f}%)."
            )

        # 5. Validação / Bloqueio de Consulta Não Mapeada
        _imprimir_cabecalho("[5/5] VALIDAÇÃO DEFENSIVA (WHITELIST DE CONSULTAS)")
        try:
            obter_query_sql("consulta_inexistente")
        except ValueError as exc:
            print(f"  [BLOQUEIO OK] Consulta inválida rejeitada com ValueError: {exc}")

        gc.collect()

    print()
    print("Demonstração concluída sem alterações permanentes no disco.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Executa demonstração local em terminal da Torre de Controle SLA & OTIF.",
    )
    parser.add_argument(
        "--registros",
        type=int,
        default=10000,
        help="Quantidade de entregas simuladas para a demonstração (padrão: 10000).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Semente determinística do gerador (padrão: 42).",
    )
    args = parser.parse_args()
    _executar_demo(qtd_registros=args.registros, seed=args.seed)


if __name__ == "__main__":
    main()
