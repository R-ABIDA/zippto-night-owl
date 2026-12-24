# Zippto Night Owl — Are Late-Night Orders Making or Losing Money?

[![Python](https://img.shields.io/badge/Python-3.13-2463A6)](https://www.python.org/)
[![SQL](https://img.shields.io/badge/SQL-PostgreSQL%20%7C%20SQLite-142B4A)](sql/)
[![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B)](dashboard/app.py)
[![Tests](https://img.shields.io/badge/Tests-25%2F25%20Passed-16A34A)](tests/)
[![Live Dashboard](https://img.shields.io/badge/Live-Dashboard-16A34A)](https://night-owl-insights.streamlit.app/)

---

## Live Dashboard

**Explore NightOwl Insights**

🔗 https://night-owl-insights.streamlit.app/

The interactive Streamlit dashboard presents night-time business performance, city-level unit economics, delivery-fee experiment results, customer behavior, forecasting and supporting analytics.

---

## Executive Summary

**Executive Decision: CONTINUE SELECTIVELY**

Restore the ₹25 night delivery fee. Continue night delivery selectively in:

- **Bengaluru:** +₹10.58 contribution margin per order.
- **Mumbai:** +₹4.31 contribution margin per order.

Review and consolidate low-density night operations in:

- **Hyderabad:** −₹38.24 contribution margin per order.
- **Gurugram:** −₹37.14 contribution margin per order.

These city-level figures represent the control fee policy in the analysis. They should not be confused with the blended actual night contribution margin of −₹21.52 per order.

## Business Problem

Zippto is a 10-minute grocery delivery platform that launched midnight-to-4 AM (00:00–03:59 IST) delivery across four cities on **28 September 2026**, corresponding to Week 9 of a 16-week dataset.

A randomized 50/50 free-delivery experiment was conducted across 42,000 assigned users.

**The business question:**

Does late-night delivery create sustainable contribution margin, or does it increase order volume at the expense of profitability?

This project combines data cleaning, SQL analytics, unit economics, experiment evaluation, forecasting and an interactive BI dashboard to support business decisions.

## Key Findings

| Metric | Result |
|---|---:|
| Cleaned delivered orders | 316,981 |
| Post-launch delivered orders | 173,726 |
| Post-launch night orders | 29,343 |
| Post-launch night order share | 16.89% |
| Blended night contribution margin/order | −₹21.52 |
| Day contribution margin/order | +₹97.17 |
| Night repeat rate | 85.72% |
| Night refund rate | 2.72% |
| Day refund rate | 1.81% |
| Free-delivery experiment lift | +14.85% |
| Experiment assigned users | 42,000 |
| Free-delivery subsidy cost | ₹3,93,850 |

## Experiment Insights

The randomized free-delivery experiment evaluated night orders per assigned user.

- Free delivery generated **0.7467 night orders per assigned user**.
- The control group generated **0.6501 night orders per assigned user**.
- The resulting relative lift was **+14.85%**.
- The initial weekly lift was approximately **+36.6%**.
- By Week 16, the measured weekly lift had declined to approximately **−0.03%**.
- Night contribution margin per order was −₹32.91 for free delivery versus −₹8.31 for the control group.

The results indicate that free delivery increased order volume but weakened night-time contribution economics. The declining weekly lift also raises concerns about the sustainability of the subsidy.

## Project Objectives

1. Clean and validate the raw datasets.
2. Standardize timestamps and city names.
3. Identify and remove duplicate and test orders.
4. Reconcile refunds with parent orders.
5. Calculate night and daytime unit economics.
6. Include fixed store-night costs, including zero-order nights.
7. Answer all 12 mandatory business questions using SQL and Python.
8. Evaluate the free-delivery experiment statistically.
9. Analyze customer behavior and repeat ordering.
10. Build an interactive Streamlit dashboard.
11. Generate a CFO decision memo and final analytical report.
12. Develop a four-week night-demand forecast.

## Data Quality & Methodology

The project addresses the following data quality challenges:

- **Timestamp normalization:** Converted legacy UTC timestamps into Asia/Kolkata time.
- **City standardization:** Mapped inconsistent city spellings into four canonical cities.
- **Duplicate handling:** Removed duplicate records after normalization.
- **Refund reconciliation:** Linked refund records to parent orders and inherited the parent order's timestamp for correct night classification.
- **Test order exclusion:** Removed test records from the analytical dataset.
- **Fixed-cost accounting:** Included the complete store-night calendar for 16 night-enabled stores across 56 nights.
- **Experiment evaluation:** Used user-level denominators, sample-ratio checks, balance checks, statistical tests and bootstrap confidence intervals.

## Technology Stack

| Area | Technologies |
|---|---|
| Programming | Python |
| Data Analysis | Pandas, NumPy |
| Database | PostgreSQL, SQLite |
| Query Language | SQL |
| Visualization | Plotly, Matplotlib |
| Dashboard | Streamlit |
| Statistical Analysis | SciPy, Statsmodels |
| Forecasting | Python, Scikit-learn |
| Testing | Pytest |
| Reporting | ReportLab |

## Interactive Dashboard

**NightOwl Insights — Turning Night-Time Data into Smarter Business Decisions**

Dashboard sections:

1. Executive Overview
2. Night vs Day Analysis
3. Unit Economics
4. City Performance
5. Customer Analytics
6. Experiment Analysis
7. Forecast & Ask the Data
8. Data Quality & Audit

The dashboard includes interactive filters, KPI cards, charts, analytical summaries and CSV exports.

🔗 **Live Dashboard:** https://night-owl-insights.streamlit.app/

## Repository Structure

```text
zippto-night-owl/
│
├── dashboard/
│   ├── __init__.py
│   ├── app.py
│   ├── charts.py
│   └── components.py
│
├── data/
│   ├── raw/
│   └── processed/
│
├── notebooks/
│
├── outputs/
│
├── reports/
│   ├── charts/
│   ├── CFO_Memo.pdf
│   ├── Zippto_Night_Owl_Final_Report.pdf
│   ├── business_answers.csv
│   ├── data_quality_report.csv
│   └── experiment_results.csv
│
├── sql/
│   ├── 01_schema.sql
│   ├── 02_data_quality.sql
│   ├── 03_cleaning.sql
│   ├── 04_business_questions.sql
│   ├── 05_unit_economics.sql
│   └── 06_experiment_analysis.sql
│
├── src/
├── tests/
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Run the Project Locally

### 1. Clone the repository

```powershell
git clone https://github.com/R-ABIDA/zippto-night-owl.git
cd zippto-night-owl
```

### 2. Install dependencies

```powershell
pip install -r requirements.txt
```

### 3. Download the dataset

Download and extract the official dataset into:

```text
data/raw/extracted/
```

- **Dataset ZIP:** https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip
- **Business Questions:** https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797841249760-zippto_12_questions.txt

### 4. Configure environment variables

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Add your PostgreSQL connection details to `.env` when using the live PostgreSQL integration.

### 5. Run the tests

```powershell
python -m pytest -v
```

**Latest verified local test result:**

```text
25 passed
0 skipped
0 failed
```

The test suite covers data cleaning, business metrics, dashboard reconciliation, SQL validation, experiment analysis, forecasting, unit economics and live PostgreSQL integration.

### 6. Launch the dashboard

```powershell
streamlit run dashboard/app.py
```

## PostgreSQL Configuration

The project supports PostgreSQL for database operations and SQLite as a local analytical fallback.

Configure the PostgreSQL connection using the `DATABASE_URL` environment variable when running live PostgreSQL integration tests.

For Streamlit Community Cloud deployment, configure the appropriate secret:

- `DATABASE_URL` for PostgreSQL database access and bootstrap.
- `DATA_URL` when using the external data-loading route supported by the dashboard bootstrap.

Never commit database passwords, API keys, `.env` files or Streamlit secrets to GitHub.

## Deliverables

- **Live Dashboard:** https://night-owl-insights.streamlit.app/
- **GitHub Repository:** https://github.com/R-ABIDA/zippto-night-owl
- **CFO Decision Memo:** `reports/CFO_Memo.pdf`
- **Final Analytical Report:** `reports/Zippto_Night_Owl_Final_Report.pdf`
- **12 Business Questions:** `reports/business_answers.csv`
- **Data Quality Audit:** `reports/data_quality_report.csv`
- **Experiment Results:** `reports/experiment_results.csv`

## Limitations

- The post-launch observation period covers eight weeks, so longer-term retention and lifetime value remain uncertain.
- SKU-level data is unavailable to isolate product-level margins.
- Fixed store-night and packaging costs are assumed uniform across cities.
- The daytime halo analysis is observational and does not establish causality.
- The free-delivery experiment shows a declining weekly lift, so longer-term effects require further monitoring.

## Author

**R. Abida**

B.Tech — Artificial Intelligence and Data Science

- **GitHub:** https://github.com/R-ABIDA
- **Portfolio:** https://abida-portfolio-website.vercel.app/

---

*Zippto Night Owl — Turning Night-Time Data into Smarter Business Decisions.*
