"""Generate clean, valid Jupyter notebooks (01 to 05) documenting the full workflow."""
from pathlib import Path
import nbformat as nbf

NB_DIR = Path(__file__).resolve().parents[1] / "notebooks"
NB_DIR.mkdir(parents=True, exist_ok=True)


def _save(name: str, cells: list[tuple[str, str]]) -> None:
    nb = nbf.v4.new_notebook()
    nb["cells"] = [
        nbf.v4.new_markdown_cell(src) if kind == "md" else nbf.v4.new_code_cell(src)
        for kind, src in cells
    ]
    nb["metadata"]["kernelspec"] = {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3",
    }
    nbf.write(nb, NB_DIR / name)


def main():
    _save("01_data_exploration.ipynb", [
        ("md", "# 01 — Data Exploration & Raw Inventory\nInspects all raw files from Zippto Night Owl v1.1 without modifying source data."),
        ("code", "import sys; sys.path.insert(0, '..')\nimport pandas as pd, json\nfrom src.data_loader import load_raw_data\nraw = load_raw_data()\nfor k, v in raw.items():\n    if isinstance(v, pd.DataFrame):\n        print(f'{k}: shape={v.shape}, nulls={v.isna().sum().to_dict()}')\n    else:\n        print(k, json.dumps(v, indent=2))"),
        ("code", "orders = raw['orders']\nprint('Raw statuses:\\n', orders['status'].value_counts())\nprint('\\nRaw source_system:\\n', orders['source_system'].value_counts())\nprint('\\nRaw city spellings (13):\\n', orders['city'].value_counts())"),
    ])

    _save("02_data_cleaning.ipynb", [
        ("md", "# 02 — Data Cleaning, Timestamp Conversion & Validation\nRuns `src.data_cleaning` and `src.data_validation` (13/13 checks passed)."),
        ("code", "import sys; sys.path.insert(0, '..')\nfrom src.data_cleaning import run_cleaning_pipeline\nfrom src.data_validation import validate_cleaned_outputs\nres = run_cleaning_pipeline(save_outputs=False)\ndisplay(res['dq_report'])"),
        ("code", "val = validate_cleaned_outputs()\nprint(f\"Validation passed: {val['passed_checks']}/{val['total_checks']}\")"),
    ])

    _save("03_unit_economics.ipynb", [
        ("md", "# 03 — Unit Economics & 12 Business Questions\nComputes night vs day contribution margins using `cost_sheet.json` + complete 896 store-night calendar."),
        ("code", "import sys; sys.path.insert(0, '..')\nimport pandas as pd\nfrom src import config\nnd = pd.read_csv(config.DATA_PROCESSED_DIR / 'night_vs_day_metrics.csv')\ncity_n = pd.read_csv(config.DATA_PROCESSED_DIR / 'city_night_metrics.csv')\nans = pd.read_csv(config.REPORTS_DIR / 'business_answers.csv')\ndisplay(nd[['day_or_night','orders','aov_gmv_inr','avg_net_revenue_inr','avg_rider_cost_inr','avg_packaging_cost_inr','avg_night_store_cost_inr','cm_per_order_inr','total_cm_inr']])\ndisplay(city_n[['city','orders','avg_orders_per_store_night','total_cm_inr','cm_per_order_inr']])\ndisplay(ans[['question_id','question','answer','validation_status']])"),
    ])

    _save("04_experiment_analysis.ipynb", [
        ("md", "# 04 — Free-Delivery Experiment & Novelty Decay\nUser-level analysis across all 42,000 assigned customers (`free_delivery` vs `control`)."),
        ("code", "import sys; sys.path.insert(0, '..')\nimport pandas as pd\nfrom src import config\ndisplay(pd.read_csv(config.DATA_PROCESSED_DIR / 'experiment_balance.csv'))\ndisplay(pd.read_csv(config.REPORTS_DIR / 'experiment_results.csv'))\ndisplay(pd.read_csv(config.DATA_PROCESSED_DIR / 'experiment_weekly.csv'))\ndisplay(pd.read_csv(config.DATA_PROCESSED_DIR / 'experiment_by_city.csv'))"),
    ])

    _save("05_forecasting.ipynb", [
        ("md", "# 05 — Bonus: Four-Week Night Demand Forecast\nEvaluates 4 time-series models on a 14-day holdout and forecasts Weeks 17–20."),
        ("code", "import sys; sys.path.insert(0, '..')\nimport pandas as pd\nfrom src import config\ndisplay(pd.read_csv(config.DATA_PROCESSED_DIR / 'forecast_model_comparison.csv'))\ndisplay(pd.read_csv(config.DATA_PROCESSED_DIR / 'forecast_future_weekly.csv'))"),
    ])
    print(f"Generated 5 notebooks in {NB_DIR}")


if __name__ == "__main__":
    main()

