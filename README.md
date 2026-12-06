# IND-01: Slag or Residue Generation

Project Title: IND-01: Slag or Residue Generation — Engineering Data Analytics Web Application  
Topic ID: IND-01 (Pillar 5: Industrial Process and Waste)  
Student: Julia Benavidez (TUPM-26-1835)  
GitHub Repo: https://github.com/JuliaBenavidez/EDS_TUPM-26-1835_Benavidez.git  
Local URL: http://127.0.0.1:5000 (local run is main; public web hosting is optional)

## Dataset, License, Variables, and Filter
- Dataset: MiningProcess_Flotation_Plant_Database.csv
- URL: https://www.kaggle.com/datasets/edumagalhaes/quality-prediction-in-a-mining-process
- License: CC0: Public Domain on Kaggle. Because the raw CSV is too big for GitHub's 100 MB file limit, it is ignored in `.gitignore`. The cleaned preview (`flask_app/outputs/tables/cleaned_preview.csv`) and results (`flask_app/outputs/tables/ind01_results.json`) are included in the repo.
- How to get the data:
  1. Download `MiningProcess_Flotation_Plant_Database.csv` from the Kaggle link above.
  2. Put it in `data/MiningProcess_Flotation_Plant_Database.csv`.
  3. The pipeline converts comma decimals (`1,31` -> `1.31`), parses dates, and filters to April 2017 (`2017-04-01` to `2017-04-30`), giving `129,599` rows.
- Variables used: `date`, `Ore Pulp Flow`, `% Silica Concentrate`, and `% Iron Concentrate`.

## Activity 10 vs. New Features
- From Activity 10: `app.py`, `models.py`, `forms.py`, login/register/profile/students/404 pages, password hashing, Flask-Login, CSRF protection, and avatar upload checks.
- New for IND-01: `flask_app/analysis/pipeline.py` (data cleaning, IQR outlier flagging, stats with `ddof=1`, correlation `0.0577`, early vs. late April silica mean `2.3911%` vs. `2.8811%`), `/dashboard`, `POST /run-analysis`, protected routes for the 3 static PNG charts and 2 HTML animations (`/research-outputs/...`), `POST /logout`, `logout.html`, and auth CSS animations.

## Setup
git clone https://github.com/JuliaBenavidez/EDS_TUPM-26-1835_Benavidez.git
cd EDS_TUPM-26-1835_Benavidez
py -3.14 -m venv flask_app\.venv
flask_app\.venv\Scripts\Activate.ps1
pip install -r flask_app\requirements.txt

## Secret Key and Database
Set your secret key in PowerShell before running:
$env:SECRET_KEY = "change-this-secret-key"

When `app.py` starts, it automatically creates `flask_app/instance/app.db` if it is not there yet. Keep `.venv/`, `.env`, and `instance/app.db` out of Git.

## Run the App
cd flask_app
py -3.14 app.py

Open `http://127.0.0.1:5000` in your browser.

## Register and Log In
1. Go to `/register` and create an account (`user` or `admin`).
2. Go to `/login` and sign in to view `/dashboard`.

## Re-Run Analysis
- On `/dashboard`, click **Run / Refresh Analysis**.
- Or run in PowerShell inside `flask_app`:
py -3.14 -c "from analysis.pipeline import load_dataset, standardize_data, apply_unique_filter, clean_dataset, compute_statistics, generate_visualizations_and_exports; raw = load_dataset('../data/MiningProcess_Flotation_Plant_Database.csv'); std, _ = standardize_data(raw); flt = apply_unique_filter(std); cln, s2 = clean_dataset(flt); st = compute_statistics(cln); print(generate_visualizations_and_exports(cln, st, s2, 'outputs'))"

## View Charts and Animations
- Open `/dashboard` while logged in to see the 3 PNG charts (`silica_histogram.png`, `silica_period_boxplot.png`, `flow_vs_silica_scatter.png`).
- Scroll to the 2 HTML animations (`daily_silica_animation.html` and `rolling_silica_animation.html`) and click **Play** or **Pause**.

## Known Limitations
- `% Silica Concentrate` is used as a gangue/impurity indicator with `Ore Pulp Flow` and `% Iron Concentrate`; it does not directly measure slag or tailings mass.
- The filter only covers April 2017 (`129,599` rows).
- Correlation (`0.0577`) is only linear between two variables.
- Local Flask settings are meant for local testing/grading, not production.