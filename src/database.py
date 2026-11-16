import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd

DB_PATH = Path("data/operacoes_sla.db")


def gerar_dados_operacionais(qtd_registros: int = 10000, seed: int = 42) -> pd.DataFrame:
    """Gera base simulada realista de entregas logísticas com gargalos por hub e transportadora."""
    rng = np.random.default_rng(seed)

    hubs = ["HUB-POA-01", "HUB-CANOAS-02", "HUB-NSR-03", "HUB-GRAVATAI-04", "HUB-GUAIBA-05"]
    transportadoras = ["LogSul Express", "TransRápido RS", "VeloCargo", "SulLine Logística"]
    categorias = ["Eletrônicos", "Linha Branca", "Moda & Acessórios", "Automotivo", "Casa & Construção"]
    motivos_atraso = [
        "Congestionamento Urbano",
        "Falha na Triagem de Hub",
        "Avaria / Reembalagem",
        "Ausência no Destinatário",
        "Atraso de Linehaul",
    ]

    datas_pedido = pd.to_datetime("2026-07-01") + pd.to_timedelta(
        rng.integers(0, 120, size=qtd_registros), unit="D"
    )

    hub_col = rng.choice(hubs, size=qtd_registros, p=[0.30, 0.25, 0.20, 0.15, 0.10])
    transp_col = rng.choice(transportadoras, size=qtd_registros, p=[0.35, 0.25, 0.25, 0.15])
    cat_col = rng.choice(categorias, size=qtd_registros)

    valor_pedido = np.round(rng.lognormal(mean=5.4, sigma=0.75, size=qtd_registros), 2)
    sla_contratado_horas = rng.choice([24, 48, 72], size=qtd_registros, p=[0.30, 0.50, 0.20])

    # Simula gargalos reais: HUB-NSR-03 e TransRápido RS possuem maior variância de atraso
    fator_atraso = np.where(hub_col == "HUB-NSR-03", 1.28, 1.0) * np.where(
        transp_col == "TransRápido RS", 1.25, 1.0
    )

    tempo_real_horas = np.round(
        sla_contratado_horas * rng.normal(loc=0.82, scale=0.28, size=qtd_registros) * fator_atraso,
        1,
    )
    tempo_real_horas = np.clip(tempo_real_horas, 4.0, 240.0)

    desvio_horas = np.round(tempo_real_horas - sla_contratado_horas, 1)
    status_sla = np.where(desvio_horas <= 0, "DENTRO_SLA", "QUEBRA_SLA")

    # Multa contratual: R$ 15 fixo + 4% do valor do pedido quando há quebra de SLA
    custo_penalidade = np.where(
        status_sla == "QUEBRA_SLA",
        np.round(15.0 + (valor_pedido * 0.04), 2),
        0.0,
    )

    # Entrega completa (In-Full): 97% dentro do SLA vs 88% quando atrasa
    in_full = np.where(
        status_sla == "DENTRO_SLA",
        rng.choice([1, 0], size=qtd_registros, p=[0.97, 0.03]),
        rng.choice([1, 0], size=qtd_registros, p=[0.88, 0.12]),
    )

    motivo_col = np.where(
        status_sla == "QUEBRA_SLA",
        rng.choice(motivos_atraso, size=qtd_registros, p=[0.22, 0.34, 0.12, 0.14, 0.18]),
        "Sem Ocorrência",
    )

    return pd.DataFrame(
        {
            "pedido_id": [f"PED-{100000 + i}" for i in range(qtd_registros)],
            "data_pedido": datas_pedido.strftime("%Y-%m-%d"),
            "hub_origem": hub_col,
            "transportadora": transp_col,
            "categoria": cat_col,
            "valor_pedido": valor_pedido,
            "sla_contratado_horas": sla_contratado_horas,
            "tempo_real_horas": tempo_real_horas,
            "desvio_horas": desvio_horas,
            "status_sla": status_sla,
            "in_full": in_full,
            "custo_penalidade": custo_penalidade,
            "motivo_ocorrencia": motivo_col,
        }
    )


def inicializar_banco(forcar_recriacao: bool = False) -> Path:
    """Cria o banco SQLite e índices analíticos caso ainda não existam."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    if DB_PATH.exists() and not forcar_recriacao:
        return DB_PATH

    df = gerar_dados_operacionais()

    with sqlite3.connect(DB_PATH) as conn:
        df.to_sql("entregas", conn, if_exists="replace", index=False)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_entregas_data ON entregas(data_pedido);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_entregas_hub ON entregas(hub_origem);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_entregas_transp ON entregas(transportadora);")
        conn.commit()

    return DB_PATH
