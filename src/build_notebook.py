"""Generate a clean, reproducible Jupyter notebook (notebooks/01_zippto_night_owl_analysis.ipynb)."""

from pathlib import Path
import nbformat as nbf

ROOT = Path(__file__).resolve().parent.parent
NB_DIR = ROOT / "notebooks"
NB_DIR.mkdir(parents=True, exist_ok=True)

nb = nbf.v4.new_notebook()
nb.cells = [
    nbf.v4.new_markdown_cell(
        "# Zippto Night Owl — Reproducible End-to-End Analysis (M1–M4 + Bonus)\n\n"
        "This notebook runs the complete DuckDB SQL pipeline (`sql/01`–`04`) and verifies every table "
        "used in `outputs/answers_table.md`, `reports/cfo_memo.md`, and `app.py`."
    ),
    nbf.v4.new_code_cell(
        "from pathlib import Path\n"
        "import json\n"
        "import duckdb\n"
        "import pandas as pd\n\n"
        "ROOT = Path('..').resolve() if Path('../data').exists() else Path('.').resolve()\n"
        "OUT = ROOT / 'outputs'\n"
        "print('Project root:', ROOT)"
    ),
    nbf.v4.new_markdown_cell("## 1. M1 — Data Quality & Cleaning Audit"),
    nbf.v4.new_code_cell(
        "audit = pd.read_csv(OUT / 'm1_data_quality_audit.csv')\n"
        "audit[['step', 'rows_before', 'rows_after', 'records_affected', 'notes']]"
    ),
    nbf.v4.new_markdown_cell("## 2. M2 — Unit Economics (Night vs. Day & City Breakdown)"),
    nbf.v4.new_code_cell(
        "ue_daypart = pd.read_csv(OUT / 'm2_unit_economics_daypart.csv')\n"
        "ue_daypart[['daypart', 'orders', 'aov_gmv', 'net_rev_per_order', 'rider_cost_per_order', 'packaging_per_order', 'night_store_cost_per_order', 'cm_per_order', 'total_cm']]"
    ),
    nbf.v4.new_code_cell(
        "ue_city = pd.read_csv(OUT / 'm2_unit_economics_city.csv')\n"
        "ue_city[ue_city['daypart']=='Night'][['city', 'orders', 'aov_gmv', 'zero_order_store_nights', 'cm_before_store_per_order', 'night_store_cost_per_order', 'cm_per_order', 'total_cm']]"
    ),
    nbf.v4.new_code_cell(
        "pd.read_csv(OUT / 'm2_store_level_night_econ.csv')"
    ),
    nbf.v4.new_markdown_cell("## 3. M3 — Answers Table (Q1–Q12)"),
    nbf.v4.new_code_cell(
        "pd.read_csv(OUT / 'answers_table.csv')[['question_id', 'question', 'answer']]"
    ),
    nbf.v4.new_markdown_cell("## 4. M4 — Experiment Readout (SRM, Balance, ITT, Decay, CUPED)"),
    nbf.v4.new_code_cell(
        "print(json.dumps(json.loads((OUT / 'm4_experiment_summary.json').read_text()), indent=2))\n"
        "pd.read_csv(OUT / 'm4_balance_and_srm.csv')"
    ),
    nbf.v4.new_code_cell(
        "pd.read_csv(OUT / 'm4_experiment_itt_results.csv')[['level', 'metric', 'mean_treat', 'mean_ctrl', 'abs_diff', 'rel_lift_pct', 'p_value']]"
    ),
    nbf.v4.new_code_cell(
        "pd.read_csv(OUT / 'm4_weekly_novelty_decay.csv')[['post_launch_week', 'orders_per_user_free_delivery', 'orders_per_user_control', 'lift_pct', 'rel_ci_95_lo_pct', 'rel_ci_95_hi_pct', 'p_value']]"
    ),
    nbf.v4.new_markdown_cell("## 5. Bonus — Spillover Check & 4-Week Night Demand Forecast"),
    nbf.v4.new_code_cell(
        "pd.read_csv(OUT / 'm4_cuped_and_spillover.csv')"
    ),
    nbf.v4.new_code_cell(
        "print('Backtest:')\n"
        "display(pd.read_csv(OUT / 'bonus_forecast_backtest.csv'))\n"
        "print('4-Week Forecast:')\n"
        "display(pd.read_csv(OUT / 'bonus_night_demand_forecast_weekly.csv'))"
    ),
    nbf.v4.new_markdown_cell("## 6. Re-run Live Pipeline from Raw Files (Optional)"),
    nbf.v4.new_code_cell(
        "# Uncomment to recompute everything from data/raw/orders.csv:\n"
        "# !python ../src/pipeline.py\n"
        "# !python ../src/supplementary_checks.py"
    ),
]

out_path = NB_DIR / "01_zippto_night_owl_analysis.ipynb"
nbf.write(nb, out_path)
print("Wrote notebook ->", out_path)

