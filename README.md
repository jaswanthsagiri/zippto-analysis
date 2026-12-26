# Zippto Night Owl — Principal Analytics & Decision Submission (v1.1)

End-to-end, reproducible DuckDB + Python analytics submission covering **M1–M7**, **Q1–Q12**, **Bonus analyses** (daytime spillover DiD, 4-week demand forecast with backtest, guarded SQL Ask-the-Data tab), and an interactive **Streamlit dashboard** (`app.py`).

## Headline Decision: **TARGET**
- **End night free delivery immediately** (restore ₹25 fee): free-delivery lift decayed from **+36.6% (W1) → -0.03% (W8)** (`slope = -4.26 pp/wk, p = 0.0022`) while destroying **₹24.73/order** (-39.9%) in variable contribution margin.
- **Keep 4 night stores in Bengaluru & Mumbai** (profitable/near-breakeven at ₹25 fee) and **pilot consolidating Hyderabad & Gurugram from 4 → 2 stores**.
- **Projected 8-week CM swing:** `₹-631,513` → **`+₹147,171`** (**`+₹5.06M/yr` annualized swing**).

## Quick Reproduction
```bash
pip install -r requirements.txt
# Extract zippto_night_owl_v1.1.zip into data/raw/
python src/pipeline.py
python src/supplementary_checks.py
python src/build_notebook.py
streamlit run app.py
```

## Raw Data Inventory (`data/raw/` — gitignored)
- `orders.csv` — 340,249 raw rows (16 weeks from `2026-08-03` to `2026-11-22` IST; refund timestamps through `2026-11-23`)
- `customers.csv` — 42,000 rows (`customer_id` PK)
- `stores.csv` — 28 stores (7/city; 4 `night_enabled = True` per city = 16 night stores)
- `riders.csv` — 240 riders (60/city)
- `experiment_assignment.csv` — 42,000 rows (`free_delivery`: 21,098 | `control`: 20,902)
- `cost_sheet.json` — `gross_margin_on_goods = 0.22`, `packaging = ₹7`, `night_store = ₹2,300/store-night`
- `cost_rider_by_hour.csv` — `₹58` (00–03), `₹42` (04–05, 22–23), `₹34` (06–21)
- `README.md`, `questions.md`

## Repository Structure
| Path | Description |
| :--- | :--- |
| `sql/01_cleaning_audit.sql` | DuckDB staging, city canonicalization, UTC→IST shift, `order_id` dedup, test exclusion, refund linkage |
| `sql/02_unit_economics.sql` | Order-level & complete 896-row store-night spine economics (incl. zero-order check) |
| `sql/03_business_questions.sql` | Exact SQL backing Q1–Q12 |
| `sql/04_experiment_analysis.sql` | User-level pre/post panel & weekly experiment decay panel |
| `src/pipeline.py` | End-to-end reproducible runner (assertions, stats, forecast, charts, exports) |
| `src/supplementary_checks.py` | Breakeven, consolidation counterfactuals, bootstrap CIs, stratified ITT, repeat distribution |
| `notebooks/01_zippto_night_owl_analysis.ipynb` | Clean reproducible summary notebook |
| `outputs/answers_table.csv` & `.md` | Exact Q1–Q12 answers with queries & edge-case notes |
| `outputs/m1_data_quality_audit.csv` | Exact row-count audit log |
| `outputs/m2_*.csv`, `m4_*.csv`, `bonus_*.csv` | All unit economics, experiment, decay, spillover & forecast tables |
| `outputs/charts/*.png` | High-res charts for reports |
| `reports/cfo_memo.md` | 1-page printable CFO decision memo |
| `reports/ai_judgment.md` | M7 AI collaboration & caught-errors log |
| `reports/walkthrough_defense.md` | Live walkthrough defense prep sheet |
| `app.py` | Interactive Streamlit dashboard (Streamlit Community Cloud ready) |

## Key Answers (Q1–Q12)
See [outputs/answers_table.md](outputs/answers_table.md) for full queries and notes.
- **Q1** Delivered orders (16w): **316,981**
- **Q2** Net GMV rank (since launch): **#1 Bengaluru ₹32.12M**, **#2 Mumbai ₹29.16M**, **#3 Gurugram ₹17.02M**, **#4 Hyderabad ₹16.82M**
- **Q3** Night order share: **16.89%** (`29,343 / 173,726`)
- **Q4** AOV (GMV): Night **₹475.08** | Day **₹575.30**
- **Q5** On-time %: Night **80.31%** | Day **66.58%**
- **Q6** CM / order: Night **₹-21.52** | Day **₹+97.17**
- **Q7** Worst city CM / night order: **Hyderabad (₹-52.14/order)**
- **Q8** Night repeat rate: **85.72%** (`7,687 / 8,968`)
- **Q9** Refund rate: Night **2.72%** | Day **1.81%**
- **Q10** Duplicate rows removed: **3,702**
- **Q11** Raw UTC rows: **102,224**
- **Q12** Exp night orders/user: **0.7467 vs 0.6501 (+14.85%)**

