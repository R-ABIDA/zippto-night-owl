# Zippto Night Owl — Are Late-Night Orders Making or Losing Money?

[![Python](https://img.shields.io/badge/Python-3.13-2463A6)](https://www.python.org/)
[![SQL](https://img.shields.io/badge/SQL-PostgreSQL%20%7C%20SQLite-142B4A)](sql/)
[![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B)](dashboard/app.py)
[![Tests](https://img.shields.io/badge/Tests-25%2F25%20Passed-16A34A)](tests/)

> **Executive Decision: CONTINUE SELECTIVELY** — Restore the ₹25 night delivery fee immediately, keep night delivery ON in **Bengaluru (+₹10.58/order at ₹25 fee)** and **Mumbai (+₹4.31/order at ₹25 fee)**, and consolidate/pause low-density night stores in **Hyderabad (−₹38.24/order)** and **Gurugram (−₹37.14/order)**.

---

## Business Problem

Zippto (a 10-minute grocery delivery platform) launched **midnight-to-4 AM (00:00–03:59 IST)** delivery across four cities on **28 September 2026** (Week 9 of a 16-week dataset) and ran a randomized 50/50 **free-delivery experiment** across **42,000 assigned users**.

- **CFO view:** Late-night operations are losing money.
- **Growth view:** Night delivery builds habits and increases long-term engagement.

This end-to-end analytics project cleans every planted data quality issue, reconciles exact unit economics (including a complete store-night fixed-cost calendar), answers all **12 mandatory business questions** in SQL & Python, rigorously evaluates the randomized experiment (including novelty decay), delivers an interactive **8-page Streamlit BI dashboard**, and compiles a **1-page CFO Decision Memo** plus a **10-page Final PDF Report**.

---

## Key Findings at a Glance

| Metric | Result | Business Takeaway |
|---|---|---|
| **Cleaned Delivered Orders (16 wks)** | **316,981** (173,726 post-launch) | Reconciled exactly to 340,249 raw rows |
| **Post-Launch Night Share** | **16.89%** (29,343 orders) | Meaningful volume across 16 night-enabled stores |
| **Blended Night CM / Order** | **−₹21.52** (Total: **−₹6,31,513**) | vs **+₹97.17** Day (**+₹1,40,30,314**) |
| **Control (₹25 fee) Night CM / Order** | **Bengaluru +₹10.58 \| Mumbai +₹4.31** | **Hyderabad −₹38.24 \| Gurugram −₹37.14** |
| **Night Repeat Rate (2+ orders)** | **85.72%** (7,687 / 8,968 customers) | Strong repeat intent within 8 weeks |
| **Night Refund Rate (GMV basis)** | **2.72%** vs **1.81%** Day | Inherited parent IST timestamp (+6h lag fixed!) |
| **Free-Delivery Experiment Lift** | **+14.85%** 8-wk avg (`p = 1.66e-10`) | **Decayed from +36.6% (Wk 9) → −0.03% (Wk 16)** |
| **Free-Delivery Subsidy Cost** | **₹3,93,850** (`₹25 × 15,754 orders`) | Night CM/user **−₹24.58** vs **−₹5.41** control |
| **Daytime Halo (Observational)** | **3.439 vs 3.437** day orders | No evidence of daytime ordering spillover |

### Visual Highlights

![Night Contribution Margin by City & Fee Policy](reports/charts/04_city_night_profitability.png)
![Free-Delivery Lift Decay (Novelty Effect)](reports/charts/05_experiment_novelty.png)
![Night Order Economics Waterfall](reports/charts/03_night_waterfall.png)

---

## Dataset Description & Download

> Raw dataset files are intentionally excluded via `.gitignore` to respect dataset redistribution terms. Download them locally into `data/raw/extracted/` before re-running the pipeline:

- **Dataset ZIP (v1.1):** `https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip`
- **12 Business Questions:** `https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797841249760-zippto_12_questions.txt`

| File | Rows | Description |
|---|---:|---|
| `orders.csv` | 340,249 | 16 weeks of raw orders (mixed UTC/IST, messy cities, `-R` refunds, duplicates, test orders) |
| `customers.csv` | 42,000 | Customer master (`city`, `signup_date`) |
| `stores.csv` | 28 | Store master (`7/city`; `4/city` `night_enabled=True`) |
| `riders.csv` | 240 | Rider master (`60/city`) |
| `experiment_assignment.csv` | 42,000 | User-level random assignment (`free_delivery` vs `control` on `2026-09-28`) |
| `cost_rider_by_hour.csv` | 24 | Hourly rider payout (₹58 night / ₹42 shoulder / ₹34 day) |
| `cost_sheet.json` | — | `22%` gross margin on `(GMV - discount) + delivery_fee`, `₹7` packaging, `₹2,300/store-night` |

---

## Data Quality & Methodology

1. **Timestamp Normalization (`UTC → Asia/Kolkata`):** Identified all **102,224 raw rows** with `source_system='legacy_pos'` (ISO `...Z` UTC suffix). Post-conversion hourly curve matches native IST `app` hour-for-hour with **0 orders** in the closed `04:00–05:59 IST` window.
2. **City Standardization:** Mapped **13 raw spellings** (`Bangalore`, `BLR`, `bengaluru `, `Bombay`, `mumbai`, `Gurgaon`, `gurugram`, `Hyd`, `hyderabad `) across **102,359 raw rows** into 4 canonical cities.
3. **Deduplication (`order_id`):** Removed **3,702 duplicate rows** (`1,133` exact raw duplicates + `2,569` cross-source/city-spelling copies detected only *after* normalizing!).
4. **Refund Reconciliation & +6h Lag Fix:** Deduplicated `10,128` raw `REFUNDED` rows to **10,005** unique negative rows (`-R` suffix), linked to parent delivered orders by `order_id`, and **inherited the parent order's IST timestamp/night flag** (preventing **4,303 night refunds** stamped +6h later from being misattributed to morning!).
5. **Test Order Exclusion:** Removed **917 raw rows** (`900` unique `is_test=True`, `customer_id='C_TEST_QA'`, including 168 `gmv=₹1.0` rows with `discount > gmv`).
6. **Store-Night Fixed-Cost Calendar:** Complete `CROSS JOIN` of **16 night-enabled stores × 56 nights = 896 store-nights (₹20,60,800)**. Zero-order nights = `0` in this dataset (min 10, median 31, max 66 orders/store-night); unit tests explicitly confirm zero-order nights are retained as unused fixed cost.
7. **Experiment Methodology:** Strictly **user-level** denominators (`n = 42,000`), SRM & balance checks (`SMD`), two-proportion z-tests, Welch t-tests, 2,000-iteration user-level bootstrap 95% CIs, and weekly novelty-effect regression (`-4.26 pp/week`, `p = 0.0022`).

---

## Repository Structure

```text
zippto-night-owl/
├── data/
│   ├── raw/                        # Untouched source files (gitignored)
│   └── processed/                  # Analytical summaries, JSON audits, parquet & SQLite DB
├── notebooks/                      # 01 exploration → 05 forecasting notebooks
├── sql/                            # 01_schema.sql → 06_experiment_analysis.sql (PostgreSQL 15+)
├── src/                            # Modular Python pipeline (cleaning, validation, economics, experiment, forecast, PDF)
├── dashboard/                      # Interactive 8-page Streamlit + Plotly BI application
├── reports/                        # CFO_Memo.pdf (1-page), Final_Report.pdf (10-page), CSV audits, 300-DPI charts
├── outputs/                        # city_metrics.csv, hourly_metrics.csv, weekly_metrics.csv (+ gitignored full order CSVs)
├── tests/                          # 15 automated pytest checks
├── .streamlit/config.toml          # Streamlit theme & headless server configuration
├── requirements.txt
├── LICENSE
└── README.md
```

---

## How to Run Locally

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Download & extract the official ZIP into data/raw/extracted/

# 3. Run cleaning, validation, unit economics, 12 SQL answers, experiment, forecast & PDFs
python -m src.data_cleaning
python -m src.data_validation
python -m src.unit_economics
python -m src.experiment_analysis
python -m src.forecasting
python -m src.report_generator

# 4. Run automated test suite (25/25 passing, incl. live PostgreSQL check)
pytest tests/ -v

# 5. Launch the interactive Streamlit BI dashboard
streamlit run dashboard/app.py
```

### PostgreSQL Setup (Verified Live on Neon PostgreSQL)

All 6 SQL scripts in `sql/` (`01_schema.sql` through `06_experiment_analysis.sql`) use canonical **PostgreSQL 15+** syntax (`TRUE`/`FALSE`, `::NUMERIC`, explicit `INSERT` column lists, idempotent `TRUNCATE`). Every statement across `02`, `04`, `05`, and `06` plus the `03_cleaning.sql` CTE pipeline was executed and verified directly against **Neon PostgreSQL** (`11` tables, `1,078,068` total rows, exact match with Pandas/SQLite).

To connect your own PostgreSQL instance (never commit `.env` or passwords):

```bash
cp .env.example .env
# Edit .env with your DATABASE_URL (or PGHOST/PGPORT/PGDATABASE/PGUSER/PGPASSWORD)
python -m src.setup_postgres
```

When `DATABASE_URL` is absent or unreachable, `src/db.py` automatically falls back to the local SQLite database (`data/processed/zippto_night_owl.db`) and adapts PostgreSQL boolean syntax transparently.

---

## Deliverables & Reports

- **1-Page CFO Decision Memo:** [`reports/CFO_Memo.pdf`](reports/CFO_Memo.pdf)
- **Full 10-Page Final Report:** [`reports/Zippto_Night_Owl_Final_Report.pdf`](reports/Zippto_Night_Owl_Final_Report.pdf)
- **12 Business Questions (with SQL):** [`reports/business_answers.csv`](reports/business_answers.csv)
- **Data Quality Audit Table:** [`reports/data_quality_report.csv`](reports/data_quality_report.csv)
- **Experiment Statistical Results:** [`reports/experiment_results.csv`](reports/experiment_results.csv)

## Streamlit Community Cloud Deployment

1. Push this repository to a **public GitHub repository**.
2. In [Streamlit Community Cloud](https://share.streamlit.io/), click **New app** → select repo → set Main file path to `dashboard/app.py`.
3. In **App Settings → Secrets**, configure **one** data source (see [`.streamlit/secrets.toml.example`](.streamlit/secrets.toml.example)):
   - **`DATABASE_URL`** — pull live tables from PostgreSQL (recommended, e.g., Neon) on first boot, **or**
   - **`DATA_URL`** — download the official dataset ZIP and run the full reproducible cleaning pipeline automatically on first boot.
4. `src/bootstrap_data.py` handles cloud initialization safely with zero hardcoded credentials or local path dependencies.

---

## GitHub Topics

`data-analytics` `python` `sql` `postgresql` `streamlit` `business-intelligence` `experimentation` `unit-economics` `data-visualization` `pandas`

## Limitations

- Post-launch window is 8 weeks (56 nights); longer-term retention and LTV remain uncertain.
- No SKU-level data to isolate item margins or root causes of the 2.72% night refund rate.
- Fixed store-night cost (₹2,300) and packaging (₹7) are assumed uniform across all four cities per `cost_sheet.json`.
- Account tenure shows a small but statistically detectable baseline imbalance (`SMD = -0.026`, `p = 0.009`).
- Bonus 1 (daytime ordering of night customers) is observational and does not prove causality.

