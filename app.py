"""Zippto Night Owl — Executive Analytics Dashboard (Light Indigo Design System).

Polished responsive layout matching the light-indigo reference aesthetic:
- Cool off-white canvas (#F5F7FC), crisp white rounded cards (#FFFFFF)
- Vibrant periwinkle-indigo gradient hero KPI cards (#5664F5 -> #8377F9)
- Compact left sidebar navigation (248px) with active pill highlight
- Balanced fluid layout (zero overflow, matched card heights, clip-safe chart labels)
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "outputs"

st.set_page_config(
    page_title="Zippto Night Owl — Business Dashboard",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Design Tokens
PAL = {
    "canvas": "#F5F7FC",
    "card": "#FFFFFF",
    "navy": "#141D3D",
    "muted": "#7B849E",
    "border": "#E8ECF6",
    "indigo": "#5B68F4",
    "violet": "#8377F9",
    "periwinkle": "#CFD5FC",
    "emerald": "#10B981",
    "amber": "#F59E0B",
    "coral": "#F43F5E",
    "slate": "#94A3B8",
}


def style_fig(
    fig: go.Figure,
    height: int = 310,
    show_legend: bool = True,
    top_margin: int = 52,
    bottom_margin: int = 34,
) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        autosize=True,
        paper_bgcolor="rgba(255,255,255,0)",
        plot_bgcolor="rgba(255,255,255,0)",
        font=dict(
            family="Plus Jakarta Sans, Inter, -apple-system, BlinkMacSystemFont, sans-serif",
            color=PAL["navy"],
            size=12,
        ),
        title=dict(font=dict(size=14, color=PAL["navy"]), x=0.01, y=0.96, xanchor="left"),
        showlegend=show_legend,
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            orientation="h",
            yanchor="top",
            y=-0.16,
            xanchor="center",
            x=0.5,
            font=dict(size=11, color=PAL["muted"]),
        ),
        margin=dict(l=16, r=20, t=top_margin, b=bottom_margin + (22 if show_legend else 0)),
    )
    fig.update_xaxes(showgrid=False, linecolor=PAL["border"], tickfont=dict(size=11, color=PAL["muted"]))
    fig.update_yaxes(gridcolor="#EEF1F8", zerolinecolor=PAL["border"], tickfont=dict(size=11, color=PAL["muted"]))
    return fig


st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    }
    .stApp {
        background: #F5F7FC;
        color: #141D3D;
    }
    /* Remove excess top whitespace while keeping sidebar toggle button usable */
    header[data-testid="stHeader"] {
        background: rgba(245, 247, 252, 0.85);
        backdrop-filter: blur(8px);
        height: 2.6rem;
    }
    .block-container {
        padding-top: 2.8rem !important;
        padding-bottom: 1.8rem !important;
        padding-left: 1.8rem !important;
        padding-right: 1.8rem !important;
        max-width: 100% !important;
    }
    /* Hide Streamlit footer badge cleanly */
    footer { visibility: hidden; height: 0; }

    /* Compact sleek sidebar */
    section[data-testid="stSidebar"] {
        background: #FFFFFF;
        border-right: 1px solid #EAEFF8;
        box-shadow: 4px 0 24px rgba(20, 29, 61, 0.03);
        min-width: 235px !important;
        max-width: 255px !important;
    }
    section[data-testid="stSidebar"] > div:first-child {
        padding-top: 1.2rem;
        padding-left: 0.9rem;
        padding-right: 0.9rem;
    }
    /* Clean vertical nav pills */
    section[data-testid="stSidebar"] div[role="radiogroup"] {
        display: flex;
        flex-direction: column;
        gap: 4px;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] label {
        width: 100%;
        padding: 9px 12px !important;
        margin: 0 !important;
        border-radius: 11px;
        transition: background 0.15s ease, color 0.15s ease;
        cursor: pointer;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
        background: #F5F7FC;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] label p {
        font-size: 13px !important;
        font-weight: 600 !important;
        color: #6B7490 !important;
        margin: 0 !important;
        white-space: nowrap;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
        background: #EEF0FE !important;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p {
        color: #5B68F4 !important;
        font-weight: 700 !important;
    }
    /* Hide radio circle dot cleanly */
    section[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child {
        display: none !important;
    }

    /* Brand mark */
    .brand-row {
        display: flex;
        align-items: center;
        gap: 11px;
        padding: 0 2px 14px 2px;
        margin-bottom: 10px;
        border-bottom: 1px solid #F0F3FA;
    }
    .brand-icon {
        width: 38px;
        height: 38px;
        flex-shrink: 0;
        border-radius: 12px;
        background: linear-gradient(135deg, #5664F5 0%, #8377F9 100%);
        color: #FFFFFF;
        box-shadow: 0 6px 16px rgba(91, 104, 244, 0.25);
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 19px;
    }
    .brand-title { font-weight: 800; font-size: 14px; color: #141D3D; line-height: 1.15; }
    .brand-sub { font-size: 10px; font-weight: 600; color: #8E97B0; letter-spacing: 0.06em; text-transform: uppercase; }

    /* Page header */
    .page-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 8px;
        margin-bottom: 14px;
    }
    .page-title {
        font-size: clamp(20px, 1.8vw, 25px);
        font-weight: 800;
        color: #141D3D;
        letter-spacing: -0.02em;
        line-height: 1.15;
    }
    .page-subtitle { font-size: 12.5px; color: #7B849E; margin-top: 2px; }
    .status-pill {
        background: #FFFFFF;
        border: 1px solid #E8ECF6;
        border-radius: 999px;
        padding: 6px 13px;
        font-size: 11.5px;
        font-weight: 600;
        color: #4A5472;
        box-shadow: 0 3px 10px rgba(20, 29, 61, 0.04);
        white-space: nowrap;
    }

    /* Hero Gradient KPI Cards */
    .hero-kpi {
        background: linear-gradient(135deg, #5664F5 0%, #8377F9 100%);
        border-radius: 15px;
        padding: 15px 17px;
        color: #FFFFFF;
        position: relative;
        overflow: hidden;
        box-shadow: 0 10px 22px rgba(91, 104, 244, 0.22);
        min-height: 98px;
        display: flex;
        flex-direction: column;
        justify-content: center;
        margin-bottom: 10px;
    }
    .hero-kpi-label {
        font-size: 10.5px;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        opacity: 0.88;
        margin-bottom: 4px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .hero-kpi-value {
        font-size: clamp(19px, 1.55vw, 24px);
        font-weight: 800;
        letter-spacing: -0.02em;
        line-height: 1.15;
        white-space: nowrap;
    }
    .hero-kpi-sub {
        font-size: 11px;
        opacity: 0.88;
        margin-top: 4px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .hero-kpi-badge {
        position: absolute;
        right: 8px;
        bottom: -6px;
        font-size: 46px;
        opacity: 0.18;
        line-height: 1;
        pointer-events: none;
    }

    /* Clean white bordered Streamlit containers */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: #FFFFFF;
        border: 1px solid #EAEFF8 !important;
        border-radius: 16px !important;
        box-shadow: 0 8px 24px rgba(20, 29, 61, 0.04);
        padding: 4px 8px !important;
    }

    /* Target card matched to chart height */
    .target-card {
        background: #FFFFFF;
        border: 1px solid #EAEFF8;
        border-radius: 16px;
        padding: 18px 14px;
        text-align: center;
        box-shadow: 0 8px 24px rgba(20, 29, 61, 0.04);
        height: 274px;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
    }
    .target-pill {
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 0.06em;
        color: #5B68F4;
        background: #EEF0FE;
        border-radius: 999px;
        padding: 4px 11px;
        text-transform: uppercase;
        margin-bottom: 10px;
    }
    .target-ring {
        width: 58px;
        height: 58px;
        border-radius: 50%;
        border: 4px solid #EEF0FE;
        border-top-color: #5B68F4;
        border-right-color: #8377F9;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 24px;
        margin-bottom: 10px;
    }
    .target-title { font-size: 20px; font-weight: 800; color: #141D3D; letter-spacing: -0.01em; }
    .target-desc { font-size: 12px; color: #7B849E; line-height: 1.4; margin: 6px 0 12px 0; max-width: 210px; }
    .target-badge {
        background: #E6F7F0;
        color: #0E9F6E;
        font-weight: 700;
        font-size: 12px;
        border-radius: 10px;
        padding: 6px 12px;
        white-space: nowrap;
    }

    /* Right summary panel */
    .balance-card {
        background: #FFFFFF;
        border: 1px solid #EAEFF8;
        border-radius: 18px;
        padding: 18px 18px;
        box-shadow: 0 8px 24px rgba(20, 29, 61, 0.045);
        position: relative;
        margin-bottom: 14px;
    }
    .balance-top {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 10px;
    }
    .balance-label { font-size: 11.5px; font-weight: 600; color: #7B849E; }
    .balance-val {
        font-size: clamp(22px, 1.8vw, 27px);
        font-weight: 800;
        color: #141D3D;
        letter-spacing: -0.02em;
        margin: 4px 0 8px 0;
        line-height: 1.15;
    }
    .balance-dot {
        width: 34px;
        height: 34px;
        flex-shrink: 0;
        border-radius: 50%;
        background: #F43F5E;
        color: #FFFFFF;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 700;
        font-size: 18px;
        box-shadow: 0 5px 14px rgba(244, 63, 94, 0.32);
    }
    .delta-row { display: flex; flex-wrap: wrap; gap: 10px; font-size: 11.5px; font-weight: 700; }
    .delta-up { color: #0E9F6E; white-space: nowrap; }
    .delta-down { color: #E11D48; white-space: nowrap; }

    /* Activity list card */
    .ui-card {
        background: #FFFFFF;
        border: 1px solid #EAEFF8;
        border-radius: 16px;
        padding: 8px 14px;
        box-shadow: 0 8px 24px rgba(20, 29, 61, 0.04);
        margin-bottom: 12px;
    }
    .act-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 8px;
        padding: 9px 0;
        border-bottom: 1px solid #F2F5FC;
    }
    .act-row:last-child { border-bottom: none; }
    .act-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .act-icon {
        width: 32px;
        height: 32px;
        flex-shrink: 0;
        border-radius: 10px;
        background: linear-gradient(135deg, #5664F5 0%, #8377F9 100%);
        color: #FFFFFF;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 14px;
    }
    .act-name { font-size: 12.5px; font-weight: 700; color: #141D3D; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .act-meta { font-size: 10.5px; color: #8E97B0; margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .act-val { font-size: 12.5px; font-weight: 700; color: #141D3D; white-space: nowrap; flex-shrink: 0; }
    .act-val-neg { color: #E11D48; }
    .act-val-pos { color: #0E9F6E; }

    /* Pastel Category Tiles */
    .cat-tile {
        border-radius: 14px;
        padding: 12px 12px;
        min-height: 92px;
        display: flex;
        flex-direction: column;
        justify-content: center;
    }
    .cat-amber { background: #FFF6DB; }
    .cat-mint { background: #E6F7F0; }
    .cat-rose { background: #FFE7EC; }
    .cat-indigo { background: #EEF0FE; }
    .cat-icon { font-size: 18px; margin-bottom: 4px; }
    .cat-title { font-size: 12.5px; font-weight: 700; color: #141D3D; line-height: 1.2; }
    .cat-sub { font-size: 11px; color: #5B6582; font-weight: 500; margin-top: 3px; line-height: 1.35; }

    /* Section heading */
    .section-heading {
        font-size: 15px;
        font-weight: 700;
        color: #141D3D;
        margin: 12px 0 8px 0;
        letter-spacing: -0.01em;
    }

    /* Native metric cards (Simulator etc.) */
    div[data-testid="stMetric"] {
        background: #FFFFFF;
        border: 1px solid #EAEFF8;
        border-radius: 14px;
        padding: 12px 15px;
        box-shadow: 0 6px 18px rgba(20, 29, 61, 0.035);
    }
    div[data-testid="stMetricLabel"] { color: #7B849E; font-weight: 600; font-size: 11.5px; }
    div[data-testid="stMetricValue"] { color: #141D3D; font-weight: 800; font-size: 22px; }

    /* Sidebar profile card */
    .profile-card {
        margin-top: 14px;
        background: #F7F9FE;
        border: 1px solid #EBF0FA;
        border-radius: 14px;
        padding: 12px 10px;
        text-align: center;
    }
    .profile-badge {
        display: inline-block;
        margin-top: 6px;
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 0.05em;
        color: #E11D48;
        background: #FFE7EC;
        border-radius: 999px;
        padding: 3px 10px;
    }

    /* Buttons & inputs */
    .stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #5664F5 0%, #8377F9 100%);
        border: none;
        border-radius: 11px;
        color: #FFFFFF;
        font-weight: 600;
        padding: 0.48rem 1.2rem;
        box-shadow: 0 6px 14px rgba(91, 104, 244, 0.24);
    }
    div[data-testid="stDataFrame"] {
        border-radius: 13px;
        overflow: hidden;
        border: 1px solid #EAEFF8;
        background: #FFFFFF;
    }
    /* Tighter vertical gaps inside columns */
    div[data-testid="stVerticalBlock"] { gap: 0.65rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def load_tables() -> dict:
    return {
        "audit": pd.read_csv(OUT_DIR / "m1_data_quality_audit.csv"),
        "city_map": pd.read_csv(OUT_DIR / "m1_city_spelling_map.csv"),
        "ue_daypart": pd.read_csv(OUT_DIR / "m2_unit_economics_daypart.csv"),
        "ue_city": pd.read_csv(OUT_DIR / "m2_unit_economics_city.csv"),
        "ue_hour": pd.read_csv(OUT_DIR / "m2_unit_economics_hour_band.csv"),
        "ue_store": pd.read_csv(OUT_DIR / "m2_store_level_night_econ.csv"),
        "ue_weekly": pd.read_csv(OUT_DIR / "m2_night_economics_weekly.csv"),
        "breakeven": pd.read_csv(OUT_DIR / "m2_breakeven_by_group.csv"),
        "counterfactual": pd.read_csv(OUT_DIR / "m2_city_counterfactuals.csv"),
        "answers": pd.read_csv(OUT_DIR / "answers_table.csv"),
        "balance": pd.read_csv(OUT_DIR / "m4_balance_and_srm.csv"),
        "itt": pd.read_csv(OUT_DIR / "m4_experiment_itt_results.csv"),
        "cuped": pd.read_csv(OUT_DIR / "m4_cuped_and_spillover.csv"),
        "exp_city": pd.read_csv(OUT_DIR / "m4_experiment_by_city.csv"),
        "decay": pd.read_csv(OUT_DIR / "m4_weekly_novelty_decay.csv"),
        "bt": pd.read_csv(OUT_DIR / "bonus_forecast_backtest.csv"),
        "fc_daily": pd.read_csv(OUT_DIR / "bonus_night_demand_forecast_4w.csv"),
        "fc_weekly": pd.read_csv(OUT_DIR / "bonus_night_demand_forecast_weekly.csv"),
        "exp_meta": json.loads((OUT_DIR / "m4_experiment_summary.json").read_text(encoding="utf-8")),
    }


DATA = load_tables()


@st.cache_resource
def build_ask_db() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    mapping = {
        "data_quality_audit": "audit",
        "city_spelling_map": "city_map",
        "unit_economics_daypart": "ue_daypart",
        "unit_economics_city": "ue_city",
        "unit_economics_hour_band": "ue_hour",
        "store_night_economics": "ue_store",
        "night_economics_weekly": "ue_weekly",
        "answers_q1_q12": "answers",
        "experiment_itt": "itt",
        "experiment_weekly_decay": "decay",
        "experiment_by_city": "exp_city",
        "forecast_weekly": "fc_weekly",
        "forecast_backtest": "bt",
    }
    for sql_name, key in mapping.items():
        con.register(sql_name, DATA[key])
    return con


def hero_card(label: str, value: str, sub: str, icon: str) -> str:
    return (
        f'<div class="hero-kpi">'
        f'<div class="hero-kpi-label">{label}</div>'
        f'<div class="hero-kpi-value">{value}</div>'
        f'<div class="hero-kpi-sub">{sub}</div>'
        f'<div class="hero-kpi-badge">{icon}</div>'
        f'</div>'
    )


def page_header(title: str, subtitle: str, pill: str = "16w · IST Normalized") -> None:
    st.markdown(
        f'<div class="page-header">'
        f'<div><div class="page-title">{title}</div><div class="page-subtitle">{subtitle}</div></div>'
        f'<div class="status-pill">📅 {pill}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


# ------------------------------------------------------------------
# SIDEBAR NAVIGATION
# ------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        """
        <div class="brand-row">
            <div class="brand-icon">🦉</div>
            <div>
                <div class="brand-title">ZIPPTO</div>
                <div class="brand-sub">Night Owl v1.1</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    page = st.radio(
        "Navigation",
        [
            "◔  Summary",
            "⇄  Data Quality (M1)",
            "↗  Unit Economics (M2)",
            "⊞  Experiment (M4)",
            "◷  Forecast & Spillover",
            "✦  Ask the Data",
        ],
        label_visibility="collapsed",
    )

    st.markdown("<hr style='margin:12px 0;border:none;border-top:1px solid #EEF1F8;'/>", unsafe_allow_html=True)
    selected_cities = st.multiselect(
        "Filter Cities",
        options=sorted(DATA["ue_store"]["city"].unique()),
        default=sorted(DATA["ue_store"]["city"].unique()),
    )
    if not selected_cities:
        selected_cities = sorted(DATA["ue_store"]["city"].unique())

    st.markdown(
        """
        <div class="profile-card">
            <div style="font-size:20px;">📊</div>
            <div style="font-size:12.5px;font-weight:700;color:#141D3D;margin-top:3px;">Principal Analytics</div>
            <div style="font-size:10.5px;color:#7B849E;">DuckDB · 316,981 orders</div>
            <div class="profile-badge">TARGET DECISION</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ==================================================================
# PAGE 1: SUMMARY
# ==================================================================
if page == "◔  Summary":
    main_col, rail_col = st.columns([2.55, 1.0], gap="medium")

    with main_col:
        page_header("Business Dashboard", "Zippto Night Owl post-launch review · 28 Sep – 22 Nov 2026 IST")

        k1, k2, k3 = st.columns(3, gap="small")
        k1.markdown(hero_card("Delivered Orders", "316,981", "173,726 post-launch", "🛒"), unsafe_allow_html=True)
        k2.markdown(hero_card("Net GMV (Since Launch)", "₹95.12M", "₹13.56M Night · ₹81.56M Day", "₹"), unsafe_allow_html=True)
        k3.markdown(hero_card("Night Order Share", "16.89%", "29,343 orders · 85.7% repeat", "🌙"), unsafe_allow_html=True)

        st.markdown('<div class="section-heading">Night Owl Marketplace</div>', unsafe_allow_html=True)
        m_left, m_right = st.columns([1.75, 1.0], gap="small")

        with m_left:
            wk = DATA["ue_weekly"].copy()
            fig_flow = px.bar(
                wk,
                x="post_launch_week",
                y="night_orders",
                text="night_orders",
                title="Weekly Night Order Flow (W1–W8)",
                labels={"post_launch_week": "", "night_orders": "Orders"},
            )
            bar_colors = [PAL["indigo"] if w in (1, 8) else "#CFD5FC" for w in wk["post_launch_week"]]
            fig_flow.update_traces(
                marker_color=bar_colors,
                texttemplate="%{text:,}",
                textposition="outside",
                cliponaxis=False,
                marker_line_width=0,
                textfont=dict(size=10, color=PAL["navy"]),
            )
            ymax = float(wk["night_orders"].max())
            fig_flow.update_xaxes(tickprefix="W", dtick=1)
            fig_flow.update_yaxes(visible=False, range=[0, ymax * 1.24])
            with st.container(border=True):
                st.plotly_chart(style_fig(fig_flow, height=260, show_legend=False, top_margin=42, bottom_margin=24), width="stretch")

        with m_right:
            st.markdown(
                """
                <div class="target-card">
                    <div class="target-pill">CFO Recommendation</div>
                    <div class="target-ring">🎯</div>
                    <div class="target-title">TARGET</div>
                    <div class="target-desc">
                        End free delivery (₹25 fee) &amp; consolidate Hyd + Gur from <b>4 → 2 stores</b>.
                    </div>
                    <div class="target-badge">+₹5.06M / yr CM Swing</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        c1, c2 = st.columns(2, gap="small")
        with c1:
            city_gmv = (
                DATA["ue_city"][DATA["ue_city"]["city"].isin(selected_cities)]
                .groupby(["city", "daypart"], as_index=False)["net_gmv"]
                .sum()
            )
            fig_gmv = px.bar(
                city_gmv, x="city", y="net_gmv", color="daypart", barmode="stack",
                title="Net GMV by City & Daypart",
                color_discrete_map={"Day": PAL["indigo"], "Night": PAL["amber"]},
                labels={"net_gmv": "Net GMV (₹)", "city": "", "daypart": ""},
            )
            fig_gmv.update_yaxes(tickformat=".2s")
            with st.container(border=True):
                st.plotly_chart(style_fig(fig_gmv, height=265, show_legend=True, top_margin=42, bottom_margin=16), width="stretch")

        with c2:
            city_night = DATA["ue_city"][
                (DATA["ue_city"]["daypart"] == "Night") & (DATA["ue_city"]["city"].isin(selected_cities))
            ].sort_values("cm_per_order")
            fig_cm = px.bar(
                city_night, x="city", y="cm_per_order", text="cm_per_order",
                title="Night CM / Order by City (₹)",
                color="cm_per_order",
                color_continuous_scale=[PAL["coral"], "#FCD34D", PAL["emerald"]],
                color_continuous_midpoint=0,
                labels={"cm_per_order": "₹ / Order", "city": ""},
            )
            ymin = float(city_night["cm_per_order"].min())
            fig_cm.update_traces(texttemplate="₹%{text:.1f}", textposition="outside", cliponaxis=False, textfont=dict(size=10))
            fig_cm.add_hline(y=0, line_dash="dash", line_color=PAL["slate"])
            fig_cm.update_yaxes(range=[min(ymin * 1.28, -10), 10])
            fig_cm.update_coloraxes(showscale=False)
            with st.container(border=True):
                st.plotly_chart(style_fig(fig_cm, height=265, show_legend=False, top_margin=42, bottom_margin=24), width="stretch")

    with rail_col:
        st.markdown('<div class="page-title" style="font-size:21px;margin-bottom:14px;padding-top:4px;">Summary</div>', unsafe_allow_html=True)
        st.markdown(
            """
            <div class="balance-card">
                <div class="balance-top">
                    <div>
                        <div class="balance-label">Projected 8w Night CM (TARGET)</div>
                        <div class="balance-val">₹147,171</div>
                    </div>
                    <div class="balance-dot">+</div>
                </div>
                <div class="delta-row">
                    <span class="delta-up">▲ +₹778.7k swing</span>
                    <span class="delta-down">▼ −₹631.5k actual</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="section-heading">Key Findings</div>', unsafe_allow_html=True)
        st.markdown(
            """
            <div class="ui-card">
                <div class="act-row">
                    <div class="act-left">
                        <div class="act-icon">💸</div>
                        <div>
                            <div class="act-name">W8 Free-Delivery Lift</div>
                            <div class="act-meta">From +36.6% in W1</div>
                        </div>
                    </div>
                    <div class="act-val act-val-neg">−0.03%</div>
                </div>
                <div class="act-row">
                    <div class="act-left">
                        <div class="act-icon">🌙</div>
                        <div>
                            <div class="act-name">Night CM / Order</div>
                            <div class="act-meta">896 store-nights</div>
                        </div>
                    </div>
                    <div class="act-val act-val-neg">−₹21.52</div>
                </div>
                <div class="act-row">
                    <div class="act-left">
                        <div class="act-icon">⏱️</div>
                        <div>
                            <div class="act-name">Night On-Time SLA</div>
                            <div class="act-meta">vs 66.6% Day</div>
                        </div>
                    </div>
                    <div class="act-val act-val-pos">80.31%</div>
                </div>
                <div class="act-row">
                    <div class="act-left">
                        <div class="act-icon">🧹</div>
                        <div>
                            <div class="act-name">Dupes Removed</div>
                            <div class="act-meta">1,133 exact + 2,569</div>
                        </div>
                    </div>
                    <div class="act-val">3,702</div>
                </div>
                <div class="act-row">
                    <div class="act-left">
                        <div class="act-icon">📈</div>
                        <div>
                            <div class="act-name">4w Forecast / Wk</div>
                            <div class="act-meta">MAPE 3.12%</div>
                        </div>
                    </div>
                    <div class="act-val">~3,539</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="section-heading">Night City Health</div>', unsafe_allow_html=True)
        ct1, ct2 = st.columns(2, gap="small")
        with ct1:
            st.markdown(
                """
                <div class="cat-tile cat-mint">
                    <div class="cat-icon">🏙️</div>
                    <div class="cat-title">Bengaluru</div>
                    <div class="cat-sub">10,070 orders<br/><b>−₹1.77 / ord</b></div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with ct2:
            st.markdown(
                """
                <div class="cat-tile cat-amber">
                    <div class="cat-icon">🌊</div>
                    <div class="cat-title">Mumbai</div>
                    <div class="cat-sub">8,973 orders<br/><b>−₹9.41 / ord</b></div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        ct3, ct4 = st.columns(2, gap="small")
        with ct3:
            st.markdown(
                """
                <div class="cat-tile cat-rose">
                    <div class="cat-icon">🏢</div>
                    <div class="cat-title">Gurugram</div>
                    <div class="cat-sub">5,239 orders<br/><b>−₹50.65 / ord</b></div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with ct4:
            st.markdown(
                """
                <div class="cat-tile cat-rose">
                    <div class="cat-icon">🏰</div>
                    <div class="cat-title">Hyderabad</div>
                    <div class="cat-sub">5,061 orders<br/><b>−₹52.14 / ord</b></div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # Full-width Q1-Q12 Answers Table cleanly beneath both columns
    st.markdown('<div class="section-heading" style="margin-top:18px;">Verified Business Answers (Q1–Q12)</div>', unsafe_allow_html=True)
    sc1, sc2 = st.columns([3.5, 1.0])
    q_search = sc1.text_input("Search Q1–Q12", placeholder="Filter by keyword (refund, UTC, repeat, Q7...)", label_visibility="collapsed")
    sc2.download_button(
        "⬇ Download CSV",
        data=DATA["answers"].to_csv(index=False).encode("utf-8"),
        file_name="answers_table.csv",
        mime="text/csv",
        width="stretch",
    )
    ans_view = DATA["answers"][["question_id", "question", "answer", "notes_or_edge_cases"]].copy()
    if q_search:
        mask = ans_view.apply(lambda r: q_search.lower() in " ".join(r.astype(str)).lower(), axis=1)
        ans_view = ans_view[mask]
    st.dataframe(
        ans_view,
        width="stretch",
        hide_index=True,
        height=390,
        column_config={
            "question_id": st.column_config.TextColumn("ID", width="small"),
            "question": st.column_config.TextColumn("Question", width="large"),
            "answer": st.column_config.TextColumn("Answer", width="medium"),
            "notes_or_edge_cases": st.column_config.TextColumn("Notes & Edge Cases", width="large"),
        },
    )


# ==================================================================
# PAGE 2: DATA QUALITY (M1)
# ==================================================================
elif page == "⇄  Data Quality (M1)":
    page_header("Data Quality Audit (M1)", "Row conservation, timezone normalization, deduplication & refund linkage")

    k1, k2, k3, k4 = st.columns(4, gap="small")
    k1.markdown(hero_card("Raw Rows", "340,249", "orders.csv ingested", "📥"), unsafe_allow_html=True)
    k2.markdown(hero_card("Dupes Removed (Q10)", "3,702", "1,133 exact + 2,569 cross-fmt", "🔁"), unsafe_allow_html=True)
    k3.markdown(hero_card("UTC Rows (Q11)", "102,224", "30.04% legacy_pos", "🌐"), unsafe_allow_html=True)
    k4.markdown(hero_card("Refunds Linked", "10,005", "100% matched via '-R'", "↩️"), unsafe_allow_html=True)

    funnel_df = pd.DataFrame({
        "Stage": [
            "Raw orders.csv",
            "After order_id dedup (−3,702)",
            "After test removal (−900)",
            "After refund separation (−10,005)",
            "Delivered orders (−8,661 cancelled)",
        ],
        "Rows": [340249, 336547, 335647, 325642, 316981],
    })
    fig_fun = px.bar(
        funnel_df, x="Rows", y="Stage", orientation="h", text="Rows",
        title="Row Count Conservation Funnel",
        color="Rows", color_continuous_scale=["#A5AFFB", "#5B68F4"],
    )
    fig_fun.update_traces(texttemplate="%{text:,}", textposition="outside", cliponaxis=False)
    fig_fun.update_layout(yaxis={"categoryorder": "array", "categoryarray": funnel_df["Stage"].tolist()[::-1]})
    fig_fun.update_xaxes(range=[0, 395000])
    fig_fun.update_coloraxes(showscale=False)
    with st.container(border=True):
        st.plotly_chart(style_fig(fig_fun, height=290, show_legend=False, top_margin=42, bottom_margin=24), width="stretch")

    st.markdown('<div class="section-heading">Audit Trail (outputs/m1_data_quality_audit.csv)</div>', unsafe_allow_html=True)
    st.dataframe(DATA["audit"], width="stretch", hide_index=True, height=340)

    c1, c2 = st.columns(2, gap="medium")
    with c1:
        st.markdown('<div class="section-heading">City Canonicalization Map</div>', unsafe_allow_html=True)
        st.dataframe(DATA["city_map"], width="stretch", hide_index=True, height=310)
    with c2:
        st.markdown('<div class="section-heading">Three Planted Data Traps Caught</div>', unsafe_allow_html=True)
        st.markdown(
            """
            <div class="cat-tile cat-amber" style="margin-bottom:10px;min-height:82px;">
                <div class="cat-title">1. Naive drop_duplicates() trap</div>
                <div class="cat-sub">Catches only <b>1,133</b> rows, leaving <b>2,569</b> duplicate order_ids differing by UTC/IST or city casing.</div>
            </div>
            <div class="cat-tile cat-indigo" style="margin-bottom:10px;min-height:82px;">
                <div class="cat-title">2. Missing UTC → IST shift</div>
                <div class="cat-sub">Omitting +05:30 loses <b>5,250</b> night orders (reports 24,093 instead of <b>29,343</b>).</div>
            </div>
            <div class="cat-tile cat-rose" style="min-height:82px;">
                <div class="cat-title">3. Refund timestamp misattribution</div>
                <div class="cat-sub">Misattributes <b>4,303</b> day/night refunds &amp; <b>33</b> pre-launch orders, distorting Night refund rate from <b>2.72% → 3.71%</b>.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ==================================================================
# PAGE 3: UNIT ECONOMICS & SIMULATOR (M2)
# ==================================================================
elif page == "↗  Unit Economics (M2)":
    page_header("Unit Economics & Simulator (M2)", "Order-level margins, 896 store-night spine & interactive strategy modeling")

    col1, col2 = st.columns(2, gap="medium")
    with col1:
        hb = DATA["ue_hour"].copy()
        fig_hb = px.bar(
            hb, x="hour_band", y="cm_per_order", text="cm_per_order",
            title="CM / Order by IST Hour Band (Since Launch)",
            color="cm_per_order",
            color_continuous_scale=[PAL["coral"], "#FCD34D", PAL["emerald"]],
            color_continuous_midpoint=0,
            labels={"cm_per_order": "CM / Order (₹)", "hour_band": ""},
        )
        fig_hb.update_traces(texttemplate="₹%{text:.2f}", textposition="outside", cliponaxis=False)
        fig_hb.update_yaxes(range=[min(float(hb["cm_per_order"].min()) * 1.35, -35), float(hb["cm_per_order"].max()) * 1.22])
        fig_hb.update_coloraxes(showscale=False)
        with st.container(border=True):
            st.plotly_chart(style_fig(fig_hb, height=340, show_legend=False, top_margin=46, bottom_margin=32), width="stretch")

    with col2:
        st_df = DATA["ue_store"][DATA["ue_store"]["city"].isin(selected_cities)].copy()
        fig_sc = px.scatter(
            st_df, x="avg_orders_per_night", y="cm_per_night_order",
            color="city", size="night_orders", hover_name="store_id",
            title="Store Night CM / Order vs. Avg Orders / Night",
            color_discrete_sequence=[PAL["indigo"], PAL["amber"], PAL["emerald"], PAL["coral"]],
            labels={"avg_orders_per_night": "Avg Orders / Store-Night", "cm_per_night_order": "CM / Night Order (₹)", "city": ""},
        )
        fig_sc.add_hline(y=0, line_dash="dash", line_color=PAL["slate"], annotation_text="Break-Even")
        fig_sc.add_vline(x=37.11, line_dash="dot", line_color=PAL["emerald"], annotation_text="₹25 BE (37.1)", annotation_position="top left")
        fig_sc.add_vline(x=61.73, line_dash="dot", line_color=PAL["coral"], annotation_text="₹0 BE (61.7)", annotation_position="top left")
        with st.container(border=True):
            st.plotly_chart(style_fig(fig_sc, height=340, show_legend=True, top_margin=46, bottom_margin=24), width="stretch")

    st.markdown('<div class="section-heading">Interactive Strategy Simulator</div>', unsafe_allow_html=True)
    with st.container(border=True):
        s_col1, s_col2, s_col3, s_col4, s_col5 = st.columns([1.5, 1, 1, 1, 1])
        end_fd = s_col1.toggle("End Free Delivery (₹25 Fee)", value=True)
        retention_pct = s_col1.slider("Consolidation Retention (%)", 60, 100, 100, 5)
        stores_cfg = {
            "Bengaluru": s_col2.number_input("Bengaluru stores", 0, 4, 4),
            "Mumbai": s_col3.number_input("Mumbai stores", 0, 4, 4),
            "Gurugram": s_col4.number_input("Gurugram stores", 0, 4, 2),
            "Hyderabad": s_col5.number_input("Hyderabad stores", 0, 4, 2),
        }

        cf = DATA["counterfactual"].copy()
        sim_rows = []
        for r in cf.itertuples():
            n_str = stores_cfg[r.city]
            if n_str == 0:
                sim_rows.append({"City": r.city, "Stores": 0, "Orders (8w)": 0, "Fixed Cost (₹)": 0, "8w CM (₹)": 0, "CM / Order (₹)": 0})
                continue
            base_orders = r.ctrl_orders_scaled if end_fd else r.orders
            ret = (retention_pct / 100.0) if n_str < 4 else 1.0
            eff_orders = base_orders * ret
            actual_city_row = DATA["ue_city"][(DATA["ue_city"]["city"] == r.city) & (DATA["ue_city"]["daypart"] == "Night")].iloc[0]
            var_cm = r.ctrl_var_cm if end_fd else actual_city_row["cm_before_store_per_order"]
            fixed_cost = n_str * 56 * 2300.0
            cm_8w = eff_orders * var_cm - fixed_cost
            sim_rows.append({
                "City": r.city, "Stores": n_str, "Orders (8w)": round(eff_orders),
                "Fixed Cost (₹)": round(fixed_cost), "8w CM (₹)": round(cm_8w, 2),
                "CM / Order (₹)": round(cm_8w / eff_orders, 2) if eff_orders > 0 else 0,
            })
        sim_df = pd.DataFrame(sim_rows)
        tot_8w = sim_df["8w CM (₹)"].sum()
        actual_8w = -631513.43

        m1, m2, m3 = st.columns(3)
        m1.metric("Simulated 8-Week Night CM", f"₹{tot_8w:,.0f}", f"vs Actual ₹{actual_8w:,.0f}")
        m2.metric("Annualized Run-Rate CM", f"₹{tot_8w * 6.5:,.0f}")
        m3.metric("8-Week Profit Swing", f"₹{tot_8w - actual_8w:,.0f}", f"{sum(stores_cfg.values())} active stores")
        st.dataframe(sim_df, width="stretch", hide_index=True)

    with st.expander("View All 16 Night-Enabled Stores & Break-Even Orders/Night"):
        st.dataframe(DATA["ue_store"], width="stretch", hide_index=True)


# ==================================================================
# PAGE 4: EXPERIMENT READOUT (M4)
# ==================================================================
elif page == "⊞  Experiment (M4)":
    srm = DATA["exp_meta"]["srm"]
    dec = DATA["exp_meta"]["decay"]
    page_header("Experiment Readout (M4)", "Free delivery (₹0) vs. control (₹25) — SRM, ITT & weekly novelty decay")

    k1, k2, k3, k4 = st.columns(4, gap="small")
    k1.markdown(hero_card("SRM Check (50/50)", "PASS ✓", f"p={srm['p_value']:.3f} · {srm['n_free_delivery']:,} vs {srm['n_control']:,}", "⚖️"), unsafe_allow_html=True)
    k2.markdown(hero_card("Headline Lift", "+14.85%", "0.7467 vs 0.6501 (p=1.7e-10)", "🚀"), unsafe_allow_html=True)
    k3.markdown(hero_card("Decay Slope", f"{dec['slope_pct_per_week']:+.2f} pp/wk", f"p={dec['slope_p_value']:.4f} · R²={dec['r_squared']:.2f}", "📉"), unsafe_allow_html=True)
    k4.markdown(hero_card("CM / User Impact", "−₹12.48", "−30.96% (p=5.5e-48)", "⚠️"), unsafe_allow_html=True)

    dk = DATA["decay"].copy()
    c_l, c_r = st.columns(2, gap="medium")
    with c_l:
        fig_w = go.Figure()
        fig_w.add_trace(go.Scatter(
            x=dk["post_launch_week"], y=dk["orders_per_user_free_delivery"],
            mode="lines+markers", name="free_delivery (₹0)", line=dict(color=PAL["indigo"], width=3), marker=dict(size=8),
        ))
        fig_w.add_trace(go.Scatter(
            x=dk["post_launch_week"], y=dk["orders_per_user_control"],
            mode="lines+markers", name="control (₹25)", line=dict(color=PAL["slate"], width=3), marker=dict(size=8),
        ))
        fig_w.update_layout(title="Weekly Night Orders / Assigned User", xaxis_title="Post-Launch Week", yaxis_title="Orders / User")
        fig_w.update_xaxes(dtick=1)
        with st.container(border=True):
            st.plotly_chart(style_fig(fig_w, height=340, show_legend=True, top_margin=44, bottom_margin=22), width="stretch")

    with c_r:
        fig_d = go.Figure()
        fig_d.add_trace(go.Scatter(
            x=dk["post_launch_week"], y=dk["lift_pct"],
            error_y=dict(
                type="data", symmetric=False,
                array=dk["rel_ci_95_hi_pct"] - dk["lift_pct"],
                arrayminus=dk["lift_pct"] - dk["rel_ci_95_lo_pct"],
            ),
            mode="lines+markers", name="Weekly % Lift (95% CI)", line=dict(color=PAL["emerald"], width=3), marker=dict(size=8),
        ))
        fig_d.add_hline(y=0, line_dash="dash", line_color=PAL["coral"])
        fig_d.update_layout(title="Novelty Decay — Lift Fades to 0% by W8", xaxis_title="Post-Launch Week", yaxis_title="Lift vs. Control (%)")
        fig_d.update_xaxes(dtick=1)
        with st.container(border=True):
            st.plotly_chart(style_fig(fig_d, height=340, show_legend=True, top_margin=44, bottom_margin=22), width="stretch")

    st.markdown('<div class="section-heading">Heterogeneous Lift by City</div>', unsafe_allow_html=True)
    ec = DATA["exp_city"][DATA["exp_city"]["city"].isin(selected_cities)]
    fig_ec = px.bar(
        ec, x="city", y="lift_pct", text="lift_pct", color="cm_diff_per_user",
        title="Orders / User % Lift by City (all cities lose variable CM/user)",
        labels={"lift_pct": "Orders/User Lift (%)", "cm_diff_per_user": "CM Diff/User (₹)"},
        color_continuous_scale=[PAL["coral"], "#FCD34D"],
    )
    fig_ec.update_traces(texttemplate="+%{text:.1f}%", textposition="outside", cliponaxis=False)
    fig_ec.update_yaxes(range=[0, float(ec["lift_pct"].max()) * 1.24])
    with st.container(border=True):
        st.plotly_chart(style_fig(fig_ec, height=300, show_legend=False, top_margin=44, bottom_margin=24), width="stretch")

    c_a, c_b = st.columns([1.0, 1.35], gap="medium")
    with c_a:
        st.markdown('<div class="section-heading">Covariate Balance &amp; SRM</div>', unsafe_allow_html=True)
        st.dataframe(DATA["balance"], width="stretch", hide_index=True)
    with c_b:
        st.markdown('<div class="section-heading">ITT &amp; Order-Level Results</div>', unsafe_allow_html=True)
        st.dataframe(DATA["itt"], width="stretch", hide_index=True)


# ==================================================================
# PAGE 5: FORECAST & SPILLOVER (BONUS)
# ==================================================================
elif page == "◷  Forecast & Spillover":
    page_header("Forecast & Spillover (Bonus)", "4-week night demand forecast (HW Damped) & daytime spillover DiD")

    fc = DATA["fc_daily"].copy()
    fc["ds"] = pd.to_datetime(fc["ds"])
    hist = fc[~fc["is_forecast"]]
    pred = fc[fc["is_forecast"]]

    fig_fc = go.Figure()
    fig_fc.add_trace(go.Scatter(x=hist["ds"], y=hist["actual_orders"], mode="lines", name="Actual Daily Orders", line=dict(color=PAL["indigo"], width=2.4)))
    fig_fc.add_trace(go.Scatter(x=pred["ds"], y=pred["forecast_orders"], mode="lines", name="4-Week Forecast (HW Damped)", line=dict(color=PAL["amber"], width=2.6, dash="dash")))
    fig_fc.add_trace(go.Scatter(
        x=pd.concat([pred["ds"], pred["ds"][::-1]]),
        y=pd.concat([pred["pi_95_hi"], pred["pi_95_lo"][::-1]]),
        fill="toself", fillcolor="rgba(245, 158, 11, 0.16)", line=dict(color="rgba(255,255,255,0)"),
        name="95% Prediction Interval",
    ))
    fig_fc.update_layout(title="Daily Night Orders & 4-Week Forecast (00:00–04:00 IST)", yaxis_title="Delivered Night Orders / Day")
    with st.container(border=True):
        st.plotly_chart(style_fig(fig_fc, height=360, show_legend=True, top_margin=46, bottom_margin=22), width="stretch")

    c1, c2 = st.columns(2, gap="medium")
    with c1:
        st.markdown('<div class="section-heading">Backtest Accuracy (42d Train → 14d Test)</div>', unsafe_allow_html=True)
        st.dataframe(DATA["bt"], width="stretch", hide_index=True)
    with c2:
        st.markdown('<div class="section-heading">4-Week Forecast Totals (95% PI)</div>', unsafe_allow_html=True)
        st.dataframe(DATA["fc_weekly"], width="stretch", hide_index=True)

    st.markdown('<div class="section-heading">CUPED Variance Reduction &amp; Day Spillover DiD</div>', unsafe_allow_html=True)
    st.dataframe(DATA["cuped"], width="stretch", hide_index=True)
    st.markdown(
        """
        <div class="cat-tile cat-indigo" style="margin-top:8px;min-height:68px;">
            <div class="cat-title">Spillover Verdict</div>
            <div class="cat-sub">No statistically significant daytime order-frequency spillover (ITT +0.0326, p = 0.275; DiD +0.0392, p = 0.125; CUPED +0.0368, p = 0.112). CUPED Day GMV/user shows a marginal +₹33.89 (+1.73%, p = 0.020) — worth watching, but insufficient to justify negative night contribution margin.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ==================================================================
# PAGE 6: GUARDED ASK THE DATA (BONUS)
# ==================================================================
elif page == "✦  Ask the Data":
    page_header("Guarded Ask the Data", "Read-only DuckDB queries against verified star-schema aggregates (zero hallucinations)")

    PRESETS = {
        "Which city loses the most per night order?": "SELECT city, orders, ROUND(cm_per_order, 2) AS cm_per_order, ROUND(total_cm, 2) AS total_cm FROM unit_economics_city WHERE daypart = 'Night' ORDER BY cm_per_order ASC;",
        "Show the top performing night stores": "SELECT store_id, city, night_orders, avg_orders_per_night, cm_per_night_order, total_night_cm FROM store_night_economics ORDER BY cm_per_night_order DESC LIMIT 6;",
        "How did experiment lift change week by week?": "SELECT post_launch_week, ROUND(orders_per_user_free_delivery, 4) AS treat_opu, ROUND(orders_per_user_control, 4) AS ctrl_opu, ROUND(lift_pct, 2) AS lift_pct, ROUND(p_value, 4) AS p_value FROM experiment_weekly_decay ORDER BY post_launch_week;",
        "Compare Night vs Day unit economics": "SELECT daypart, orders, aov_gmv, net_rev_per_order, rider_cost_per_order, packaging_per_order, night_store_cost_per_order, cm_per_order FROM unit_economics_daypart;",
        "Show the 4-week night demand forecast": "SELECT forecast_week, week_start, week_end, ROUND(forecast_orders) AS forecast_orders, ROUND(pi_95_lo) AS pi_lo, ROUND(pi_95_hi) AS pi_hi FROM forecast_weekly;",
        "Summarize Q1-Q12 key answers": "SELECT question_id, answer FROM answers_q1_q12;",
    }

    with st.container(border=True):
        prompt_choice = st.selectbox("Choose a curated question:", list(PRESETS.keys()))
        custom_sql = st.text_area("Or run a guarded read-only SELECT query:", value=PRESETS[prompt_choice], height=100)
        run_btn = st.button("Run Guarded Query", type="primary")

    FORBIDDEN = re.compile(r"\b(DROP|DELETE|INSERT|UPDATE|ALTER|CREATE|COPY|ATTACH|PRAGMA|REPLACE|TRUNCATE|CALL|EXEC)\b", re.IGNORECASE)
    if run_btn:
        q = custom_sql.strip().rstrip(";")
        if not q.upper().startswith(("SELECT", "WITH")):
            st.error("Blocked: only read-only SELECT / WITH queries are permitted.")
        elif FORBIDDEN.search(q):
            st.error("Blocked: query contains forbidden SQL keyword.")
        elif ";" in q:
            st.error("Blocked: single statement only.")
        else:
            try:
                res = build_ask_db().execute(q).df()
                st.success(f"Returned {len(res):,} row(s) from verified DuckDB views.")
                st.dataframe(res, width="stretch", hide_index=True)
            except Exception as exc:
                st.error(f"SQL error: {exc}")

    with st.expander("Available Read-Only Views"):
        st.code(
            "data_quality_audit, city_spelling_map, unit_economics_daypart, "
            "unit_economics_city, unit_economics_hour_band, store_night_economics, "
            "night_economics_weekly, answers_q1_q12, experiment_itt, "
            "experiment_weekly_decay, experiment_by_city, forecast_weekly, forecast_backtest"
        )
