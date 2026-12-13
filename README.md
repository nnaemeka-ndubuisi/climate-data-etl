# Climate Data ETL Pipeline

## Overview

This project processes historical weather data from Germany through two workflows.

- [Daily Open-Meteo ETL](#running-the-pipeline) loads validated city-level weather data into CSV and SQLite for SQL analysis and visualization.
- [Hourly DWD rainfall](#dwd-hourly-rainfall-backfill) backfills station archives into SQLite. A [local PySpark job](#dwd-pyspark-and-parquet-pilot) processes the same archives, writes Parquet partitioned by UTC year and month, and uses Spark SQL to check monthly totals and coverage against SQLite.

For the 2024 pilot, the Parquet output matched SQLite on **175,586 hourly records** and **240 station-month summaries** across **20 stations** and **12 monthly partitions**. Automated tests cover the backfill and Spark verification.

---

## Contents

- [Project goals](#project-goals), [technologies](#technologies), and [project structure](#project-structure)
- [ETL architecture](#etl-architecture)
- Daily weather · [Installation and ETL](#running-the-pipeline), [SQL analysis](#climate-analysis), and [visualizations](#climate-visualizations)
- Hourly rainfall · [DWD backfill](#dwd-hourly-rainfall-backfill) and [PySpark and Parquet pilot](#dwd-pyspark-and-parquet-pilot)
- [Roadmap](#roadmap), [development sequence](#development-sequence), and [license](#license)

---

# Project Goals

- Ingest and clean daily Open-Meteo data for five German cities, store it in CSV and SQLite, and produce SQL summaries and visualizations.
- Backfill hourly DWD precipitation into SQLite with archive provenance, quality flags, and coverage checks.
- Process the same DWD archives with PySpark, write Parquet partitioned by UTC year and month, and verify hourly records and station-month summaries against SQLite.
- Scale the historical backfill and prepare verified rainfall data for the planned prediction experiments.

---

# Technologies

| Category | Technologies |
| --- | --- |
| Programming | Python |
| Data processing | Pandas, PySpark |
| Databases and querying | SQLite, SQL, Spark SQL |
| Data storage | CSV, Apache Parquet |
| Data sources | Open-Meteo Archive API, DWD Climate Data Center |
| Visualization | Matplotlib |
| Testing | Python `unittest` |
| Version control | Git, GitHub |
| Planned ML and cloud | PySpark ML, Azure Machine Learning, MLflow |
| Planned dashboard | Streamlit, Plotly |

---

# Supported Cities

The pipeline currently processes daily historical weather observations for:

- Hannover
- Berlin
- Hamburg
- Munich
- Cologne

---

# Climate Variables

The ETL pipeline retrieves:

- Daily Mean Temperature
- Daily Maximum Temperature
- Daily Minimum Temperature
- Daily Precipitation

Derived variables include:

- Month
- Year
- City

---

# Project Structure

```text
climate-data-etl/
├── config/
│   └── dwd_pilot.csv
├── data/
├── docs/
│   └── figures/
├── notebooks/
├── outputs/
├── src/
│   ├── analyze.py
│   ├── config.py
│   ├── dwd_hourly.py
│   ├── dwd_spark.py
│   ├── extract.py
│   ├── load.py
│   ├── logger.py
│   ├── pipeline.py
│   ├── quality.py
│   ├── report.py
│   ├── transform.py
│   ├── validate.py
│   └── visualize.py
├── tests/
│   ├── test_dwd_hourly.py
│   └── test_dwd_spark.py
├── requirements.txt
├── requirements-spark.txt
├── README.md
├── LICENSE
└── .gitignore
```

Local runs write data to `data/` and reports, logs, and analysis to `outputs/`.
The example charts embedded below are stored in `docs/figures/`.

---

# ETL Architecture

```mermaid
flowchart TD
    subgraph daily["Daily weather · Open-Meteo"]
        api["Open-Meteo Archive API"] --> daily_etl["Python and Pandas ETL"]
        daily_etl --> daily_csv["Raw and cleaned daily CSV"]
        daily_etl --> daily_db["Daily data in SQLite"]
        daily_db --> report["Database validation and ETL report"]
        daily_db --> analysis["SQL analysis"]
        analysis --> plots["Matplotlib charts"]
        daily_db --> plots
    end

    subgraph hourly["Hourly precipitation · DWD"]
        archives["DWD station archives"] --> cache["ZIP cache"]
        cache --> sqlite["Validated Python backfill to SQLite"]
        cache --> spark["PySpark processing with shared archive validation"]
        spark --> parquet["Parquet partitioned by UTC year and month"]
        parquet --> reconcile["Hourly and Spark SQL station-month checks"]
        sqlite --> reconcile
    end
```

`src/pipeline.py` runs the daily extraction, transformation, quality checks,
loading, database validation, and ETL report. Run `src/analyze.py` and
`src/visualize.py` separately to generate SQL summaries and charts.

---

# Running the Pipeline

From the repository root, create a Python environment, install the daily
pipeline dependencies, and run the ETL.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/pipeline.py
```

The ETL downloads daily weather data, saves raw and cleaned CSV files, loads
SQLite, validates the database, and writes a run summary. The quality checks
log warnings and the run continues to the load step.

For the hourly jobs, see the [DWD backfill](#dwd-hourly-rainfall-backfill) and
[PySpark setup](#dwd-pyspark-and-parquet-pilot).

---

# Climate Analysis

After the daily ETL creates `data/weather.db`, run the SQL analysis.

```bash
python3 src/analyze.py
```

The analysis module automatically generates:

- Average temperature by city
- Annual precipitation by city
- Warmest days
- Coldest days
- Monthly climate summary

Outputs are saved to:

```text
outputs/analysis/
```

---

# Climate Visualizations

After the SQL analysis generates its summaries, run the visualization script.

```bash
python3 src/visualize.py
```

The visualization module produces:

### 1. Average Temperature by City

- Bar Chart

### 2. Annual Precipitation by City

- Bar Chart

### 3. Monthly Climate Dynamics

- Dual-axis combination chart
- Monthly precipitation
- Monthly average temperature

### 4. Temperature Profiles & Volatility

- Box plots for:
  - Mean Temperature
  - Maximum Temperature
  - Minimum Temperature

### 5. Rainfall Distribution on Wet Days

- Box plot of daily precipitation on days with more than 0 mm

Figures are saved to:

```text
outputs/figures/
```

### Example visualizations

![Bar chart of mean daily temperature by city in 2024](docs/figures/average_temperature_by_city.png)

![Box plot of daily precipitation on wet days by city in 2024](docs/figures/rainfall_distribution_boxplot.png)

The charts summarize 2024 daily data using the project's SQL and Matplotlib
workflows. Source data are from the
[Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

---

# Data Quality Validation

Each processed dataset is automatically checked for:

- Missing values
- Duplicate city-date records
- Temperature consistency
- Negative precipitation
- Expected row count

Results are recorded in the pipeline logs. These checks report issues as warnings.

---

# Database Validation

After loading, SQLite validation confirms:

- Database creation
- Table existence
- Column schema
- Row count
- Date range
- Sample records

Current database statistics:

| Metric | Value |
|---------|------:|
| Cities | 5 |
| Rows per city | 366 |
| Total observations | 1,830 |

---

# Logging

The pipeline uses structured logging.

Log file:

```text
outputs/logs/pipeline.log
```

Logged events include:

- API requests
- Extraction progress
- Transformation
- Quality checks
- Database loading
- Database validation
- Analysis execution
- Visualization generation
- ETL completion

---

# Automated ETL Report

Each pipeline execution generates a summary report.

Example:

```text
outputs/reports/etl_summary.txt
```

The report includes:

- Run status
- Cities processed
- Rows processed
- Rows loaded
- Rows per city
- Database table
- Date range
- Data quality summary
- Timestamp

---

# SQLite Schema

Current table:

```text
weather_data
```

| Column | Description |
|---------|-------------|
| date | Observation date |
| mean_temp | Daily mean temperature |
| max_temp | Daily maximum temperature |
| min_temp | Daily minimum temperature |
| precipitation | Daily precipitation |
| city | Source city |
| month | Extracted month |
| year | Extracted year |

---

# Completed Features

## Version 1.0

- Open-Meteo API integration
- Basic ETL pipeline
- SQLite loading
- Database validation

## Version 2.0

- Configuration-driven workflow
- Multi-city processing
- Dynamic file naming
- Reusable pipeline

## Version 3.0

- Structured logging
- Data quality validation
- ETL summary reporting

## Version 4.0

- SQL analytics module
- Climate analysis queries
- Publication-quality visualizations
- Box plots
- Automated reporting
- Modular analytics workflow

---

# DWD Hourly Rainfall Backfill

The DWD backfill processes German weather station archives separately from the
daily Open-Meteo pipeline. The default pilot uses 20 stations and calendar year
2024, including Hannover. The station list pins the historical archive names in
`config/dwd_pilot.csv`. The loader uses the Python standard library.

```bash
python3 src/dwd_hourly.py
python3 src/dwd_hourly.py --offline
python3 -m unittest discover -s tests -v
```

The first command downloads and caches each station ZIP under `data/raw/dwd/`.
The second command reuses those ZIPs and should report `inserted_rows: 0` for the
same database. Pass `--start YYYY-MM-DD` and `--end YYYY-MM-DD` to change the
window. The start is inclusive and the end is exclusive. Use `--archives` to
point to a different cache, `--db` to select the database, and `--catalog` to
select another set of published station archives.

The database contains one row per station and DWD reporting hour, along with
archive SHA-256 hashes, source URLs and DWD quality levels. It checks each
archive's metadata for UTC and millimetres. DWD's missing value marker becomes
SQL `NULL` and zero rainfall remains a measured value. Invalid source records
and archive revisions that change or withdraw a stored observation abort the
batch. This applies to the selected stations and date window. The run summary reports missing
measurements, absent hours and complete 24-hour station-days separately.

```sql
-- Run against data/dwd_rainfall.db.
SELECT month_utc, reported_hours, measured_hours, recorded_mm
FROM dwd_monthly_precipitation
WHERE station_id = '02014'
ORDER BY month_utc;
```

Review `measured_hours` before using `recorded_mm` as a monthly total. Months
with missing or absent hours may only have a partial total.

The verified 2024 pilot loaded **175,586** of **175,680** possible station-hours.
Of the loaded hours, **523** carried a missing measurement. **94** expected
hours were absent. This left **7,275 complete station-days** for subsequent
feature and label work.

Source: Deutscher Wetterdienst, Climate Data Center, *Hourly station
observations of precipitation for Germany*, v24.03. Data are licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the
[DWD dataset description](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/precipitation/DESCRIPTION_obsgermany_climate_hourly_precipitation_en.pdf)
and the [historical archive](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/precipitation/historical/).

---

# DWD PySpark and Parquet Pilot

This batch uses the same 20 DWD stations and 2024 window as the SQLite
backfill. PySpark reads the cached ZIPs in parallel, reuses the archive
validation rules, and writes hourly rows to Parquet partitioned by UTC year
and month. SQLite is the reference for verification.

Use Python 3.10 or later and Java 17 or 21. Set `JAVA_HOME` to your installed
Java runtime if needed. Install the extra dependency in your Python environment
and make sure the DWD cache and SQLite baseline have been generated.

```bash
python3 -m pip install -r requirements-spark.txt
python3 src/dwd_hourly.py
python3 src/dwd_spark.py
python3 -m unittest discover -s tests -v
```

The Spark job runs locally with two worker threads. It reads the resulting
Parquet back from disk and verifies every station-hour, including null rainfall
values, quality levels, and source archive hashes. It also runs a Spark SQL
monthly rollup and compares the precipitation totals and coverage counts to
SQLite. The snapshot is published to `data/processed/dwd_hourly_parquet/` after
both comparisons pass. That folder contains the `hourly/` Parquet dataset and
`verification.json` with the observed counts and file layout.

The verified 2024 run matched **175,586 station-hours** and **240 station-month
summaries**. Spark wrote one Parquet file per month across **12 partitions**.

Use `--output` with a new directory for another run. Existing snapshots are
protected against accidental replacement. For a different date window or
station catalog, run the matching SQLite backfill first, then pass the same
catalog and dates to the Spark job.

---

# Roadmap

The project aims to develop a scalable German rainfall data pipeline and a probabilistic machine learning model that estimates whether a weather station will record at least 10 mm of precipitation in the next 24 hours.

## Large-Scale Data Engineering

- Expand the DWD historical backfill toward 500 stations covering 2016–2025, subject to data availability and quality.
- Benchmark CSV against partitioned Parquet using PySpark and Spark SQL.
- Measure processing runtime, data scanned, observation coverage and query consistency.
- Extend automated testing and introduce GitHub Actions for continuous integration.

## Rainfall Prediction and Machine Learning

- Build station-day features and prediction labels from verified hourly rainfall data.
- Use historical precipitation, recent wet hours and seasonal characteristics as predictors.
- Establish a station-and-month historical probability baseline.
- Train and evaluate PySpark ML logistic regression and explore boosted tree models.
- Use chronological training, validation and testing periods to prevent temporal leakage.
- Evaluate predictive performance using precision–recall metrics and probability calibration.

### Planned experimental design

| Parameter | Specification |
| --- | --- |
| Prediction unit | Station-day |
| Forecast issue time | 00:00 UTC |
| Prediction horizon | Next 24 hours |
| Rainfall event threshold | At least 10 mm of total precipitation |
| Training period | 2016–2021 |
| Validation period | 2022–2023 |
| Held-out testing period | 2024–2025 |
| Label requirement | All 24 target hours measured |
| Baseline | Station-month historical probability estimated from the training period |
| Primary model | PySpark ML logistic regression |
| Evaluation | PR-AUC, Brier score, and calibration |

Features will use only observations available at the time each forecast is
issued. The validation period is for model selection and the 2024–2025 period
is reserved for final evaluation.

## Cloud Machine Learning and MLOps

- Publish versioned feature datasets to Azure Storage.
- Execute reproducible training jobs using Azure Machine Learning SDK v2.
- Track experiments, model parameters and evaluation metrics using MLflow.
- Register models that demonstrate improvement over the baseline.
- Implement batch scoring and store predicted rainfall probabilities for downstream analytics.

## Interactive Analytics

- Develop a Streamlit dashboard using Plotly.
- Visualize historical rainfall, station coverage and predicted rainfall probabilities.
- Present model evaluation results and prediction limitations.

Optional extensions include climate anomaly detection, Docker containerization, PostgreSQL, Airflow orchestration, distributed Azure Databricks benchmarks and broader cloud deployment.

## Development Sequence

| Version | Milestone | Status |
| --- | --- | --- |
| v1.0–v4.0 | Original ETL and climate analytics | Completed |
| v5.0 | DWD hourly ingestion and PySpark pilot | Implemented · Tag pending |
| v6.0 | Historical backfill and scaling benchmarks | Next milestone |
| v7.0 | Rainfall prediction and ML evaluation | Planned |
| v8.0 | Azure ML and MLOps | Planned |
| v9.0 | Interactive analytics dashboard | Planned |

We can prototype feature engineering using the existing 20-station dataset while developing the larger backfill. The final model evaluation should use the agreed multi-year chronological split.

---

## License

The source code is licensed under the [MIT License](LICENSE).

DWD observational data are licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Third-party data
remain subject to their respective source licenses and attribution requirements.
