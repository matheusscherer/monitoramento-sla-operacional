import sqlite3
import pandas as pd
import plotly.express as px
import streamlit as st

from src.database import inicializar_banco
from src.queries import executar_consulta

st.set_page_config(
    page_title="Torre de Controle | Monitoramento de SLA & OTIF",
    page_icon="📊",
    layout="wide",
)

# Identidade Visual: Preto (#14151A) e Dourado (#D4AF37)
st.markdown(
    """
    <style>
        .stApp {
            background-color: #14151A;
            color: #F5F5F7;
        }
        [data-testid="stSidebar"] {
            background-color: #1B1D24;
            border-right: 1px solid #2C2F3A;
        }
        [data-testid="stMetric"] {
            background-color: #1B1D24;
            border: 1px solid #2C2F3A;
            border-left: 4px solid #D4AF37;
            padding: 16px;
            border-radius: 6px;
        }
        [data-testid="stMetricLabel"] {
            color: #A0A4B8 !important;
            font-size: 0.85rem;
        }
        [data-testid="stMetricValue"] {
            color: #D4AF37 !important;
            font-weight: 700;
        }
        h1, h2, h3 {
            color: #F5F5F7 !important;
        }
        .gold-accent {
            color: #D4AF37;
            font-weight: 600;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def main() -> None:
    db_path = inicializar_banco()

    with sqlite3.connect(db_path) as conn:
        hubs_disponiveis = pd.read_sql_query(
            "SELECT DISTINCT hub_origem FROM entregas ORDER BY hub_origem", conn
        )["hub_origem"].tolist()
        transp_disponiveis = pd.read_sql_query(
            "SELECT DISTINCT transportadora FROM entregas ORDER BY transportadora", conn
        )["transportadora"].tolist()

    # Barra Lateral de Filtros
    st.sidebar.markdown("## Filtros Operacionais")
    hubs_selecionados = st.sidebar.multiselect(
        "Hubs de Origem",
        options=hubs_disponiveis,
        default=hubs_disponiveis,
    )
    transp_selecionadas = st.sidebar.multiselect(
        "Transportadoras",
        options=transp_disponiveis,
        default=transp_disponiveis,
    )

    if not hubs_selecionados or not transp_selecionadas:
        st.warning("Selecione pelo menos um Hub e uma Transportadora para visualizar os indicadores.")
        return

    # Cabeçalho Executivo
    st.title("Torre de Controle — Monitoramento de SLA & OTIF")
    st.markdown(
        "Diagnóstico de eficiência logística, gargalos operacionais por hub e "
        "<span class='gold-accent'>impacto financeiro por quebra de SLA</span>.",
        unsafe_allow_html=True,
    )
    st.divider()

    # KPIs Executivos via SQL CTE
    df_kpis, sql_kpis = executar_consulta(db_path, "kpis_gerais", hubs_selecionados, transp_selecionadas)
    kpi = df_kpis.iloc[0]

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Volume Total", f"{int(kpi['total_pedidos']):,}".replace(",", "."))
    col2.metric("SLA Cumprido", f"{kpi['taxa_sla_pct']:.1f}%")
    col3.metric("OTIF (On-Time In-Full)", f"{kpi['taxa_otif_pct']:.1f}%")
    col4.metric("Atraso Médio (Quebras)", f"+{kpi['atraso_medio_horas']:.1f}h")
    col5.metric(
        "Perda Financeira (Multas)",
        f"R$ {kpi['perda_financeira_total']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
    )

    st.divider()

    # Linha 1 de Análises: Ranking de Hubs + Pareto de Ocorrências
    df_hubs, sql_hubs = executar_consulta(db_path, "ranking_hubs", hubs_selecionados, transp_selecionadas)
    df_pareto, sql_pareto = executar_consulta(
        db_path, "pareto_ocorrencias", hubs_selecionados, transp_selecionadas
    )

    graf_col1, graf_col2 = st.columns(2)

    with graf_col1:
        st.subheader("Impacto Financeiro por Hub (Window Function)")
        fig_hub = px.bar(
            df_hubs,
            x="hub_origem",
            y="impacto_financeiro",
            text="share_perda_pct",
            color_discrete_sequence=["#D4AF37"],
            labels={"hub_origem": "Hub", "impacto_financeiro": "Multas (R$)"},
        )
        fig_hub.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
        fig_hub.update_layout(
            plot_bgcolor="#14151A",
            paper_bgcolor="#14151A",
            font_color="#F5F5F7",
            yaxis_gridcolor="#2C2F3A",
        )
        st.plotly_chart(fig_hub, use_container_width=True)

    with graf_col2:
        st.subheader("Pareto de Causas de Quebra de SLA")
        fig_pareto = px.bar(
            df_pareto,
            x="custo_associado",
            y="motivo_ocorrencia",
            orientation="h",
            text="acumulado_pareto_pct",
            color_discrete_sequence=["#B8962E"],
            labels={"custo_associado": "Custo Acumulado (R$)", "motivo_ocorrencia": "Motivo"},
        )
        fig_pareto.update_traces(texttemplate="Acum: %{text:.1f}%", textposition="outside")
        fig_pareto.update_layout(
            plot_bgcolor="#14151A",
            paper_bgcolor="#14151A",
            font_color="#F5F5F7",
            xaxis_gridcolor="#2C2F3A",
            yaxis={"categoryorder": "total ascending"},
        )
        st.plotly_chart(fig_pareto, use_container_width=True)

    # Linha 2: Evolução Temporal com LAG()
    df_semanal, sql_semanal = executar_consulta(
        db_path, "evolucao_semanal", hubs_selecionados, transp_selecionadas
    )
    st.subheader("Evolução Semanal de SLA (%)")
    fig_linha = px.line(
        df_semanal,
        x="semana",
        y="sla_pct",
        markers=True,
        color_discrete_sequence=["#D4AF37"],
        labels={"semana": "Semana", "sla_pct": "SLA (%)"},
    )
    fig_linha.update_layout(
        plot_bgcolor="#14151A",
        paper_bgcolor="#14151A",
        font_color="#F5F5F7",
        yaxis_gridcolor="#2C2F3A",
        xaxis_gridcolor="#2C2F3A",
    )
    st.plotly_chart(fig_linha, use_container_width=True)

    # Auditoria Técnica: Exibição das Queries SQL Executadas
    with st.expander("Inspecionar Queries SQL Analíticas (CTEs & Window Functions)"):
        tab1, tab2, tab3, tab4 = st.tabs(
            ["KPIs Gerais (CTE)", "Ranking Hubs (RANK/OVER)", "Pareto (SUM OVER)", "Série Temporal (LAG)"]
        )
        with tab1:
            st.code(sql_kpis, language="sql")
        with tab2:
            st.code(sql_hubs, language="sql")
            st.dataframe(df_hubs, use_container_width=True, hide_index=True)
        with tab3:
            st.code(sql_pareto, language="sql")
            st.dataframe(df_pareto, use_container_width=True, hide_index=True)
        with tab4:
            st.code(sql_semanal, language="sql")
            st.dataframe(df_semanal, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
