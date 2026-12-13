# Climate Data ETL Pipeline

## Overview

This project processes historical weather data from Germany through two complementary workflows and provides the foundation for a probabilistic next-day rainfall prediction model.

- **Daily Open-Meteo ETL:** Python and Pandas extract, clean and quality-check city-level weather data, store it in CSV and SQLite, and support SQL analysis and Matplotlib visualizations.
- **Hourly DWD rainfall ETL:** Python backfills station observations into SQLite with archive provenance and coverage checks. PySpark processes the same source archives into partitioned Parquet and reconciles the results against SQLite.

### Current results

| Metric | Daily Open-Meteo | Hourly DWD |
| --- | ---: | ---: |
| Observation period | 2024 | 2024 |
| Locations | 5 cities | 20 stations |
| Records loaded | 1,830 | 175,586 |
| Verified Spark station-month summaries | — | 240 |
| Parquet monthly partitions | — | 12 |

**Current milestone:** v5.0 implementation complete; release tag pending.

**Next objective:** scale the hourly rainfall backfill, benchmark CSV and Parquet workloads, and develop a model that estimates the probability of at least 10 mm of precipitation in the following 24 hours at a weather station.

## Contents

- [Project Goals](#project-goals)
- [Technologies](#technologies)
- [Project Structure](#project-structure)
- [ETL Architecture](#etl-architecture)
- [Installation and Setup](#installation-and-setup)
- [Workflow 1 — Daily Open-Meteo ETL](#workflow-1--daily-open-meteo-etl)
- [Workflow 2 — DWD Hourly Rainfall Backfill](#workflow-2--dwd-hourly-rainfall-backfill)
- [PySpark and Parquet Processing](#pyspark-and-parquet-processing)
- [Automated Testing](#automated-testing)
- [Current Limitations](#current-limitations)
- [Version History](#version-history)
- [Roadmap](#roadmap)
- [Data Sources and Attribution](#data-sources-and-attribution)
- [License](#license)

## Project Goals

- Build reproducible ETL workflows for daily weather and hourly rainfall observations.
- Apply automated quality checks, preserve source provenance and support repeatable historical backfills.
- Store and query analysis-ready data using CSV, SQLite, SQL and partitioned Parquet.
- Produce descriptive climate statistics, coverage reports and visualizations.
- Benchmark larger PySpark workloads and prepare verified data for rainfall prediction.
- Develop and evaluate reproducible probabilistic models and cloud ML workflows in subsequent releases.

## Technologies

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
| Planned ML and cloud | PySpark ML, Azure Machine Learning, Azure Storage, MLflow |
| Planned dashboard | Streamlit, Plotly |

## Project Structure

```text
climate-data-etl/
├── config/
│   └── dwd_pilot.csv
├── data/                          # Local generated data
├── docs/
│   └── figures/                   # Example charts
├── notebooks/
├── outputs/                       # Local reports, logs and analyses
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

## ETL Architecture

```mermaid
flowchart TD
    subgraph daily["Workflow 1: Daily Open-Meteo ETL"]
        api["Open-Meteo Archive API"] --> extract["Extraction"]
        extract --> raw["Raw CSV"]
        raw --> transform["Pandas transformation"]
        transform --> clean["Cleaned CSV"]
        clean --> quality["Quality checks and warnings"]
        quality --> daily_db["SQLite: weather_data"]
        daily_db --> report["Database validation and ETL report"]
        daily_db --> analysis["SQL analysis"]
        analysis --> plots["Matplotlib charts"]
        daily_db --> plots
    end
    subgraph hourly["Workflow 2: Hourly DWD rainfall ETL"]
        archives["DWD historical station ZIPs"] --> cache["Local archive cache"]
        cache --> sqlite["Validated Python backfill"]
        sqlite --> hourly_db["SQLite: DWD observations and provenance"]
        hourly_db --> coverage["Coverage report"]
        cache --> spark["PySpark with shared archive validation"]
        spark --> parquet["Staged Parquet: UTC year and month"]
        hourly_db --> reconcile["Hourly records and Spark SQL reconciliation"]
        parquet --> reconcile
        reconcile --> snapshot["Verified Parquet snapshot and verification report"]
    end
```

The workflows use separate databases and entry points. `pipeline.py` orchestrates the daily ETL and reporting; the analysis and visualization modules run separately. The DWD SQLite backfill provides the reference for verification of the Spark output.

## Installation and Setup

From the repository root, create and activate a Python environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

The daily workflow uses the dependencies in `requirements.txt`. The DWD SQLite backfill uses the Python standard library. To run the PySpark workflow, use Python 3.10 or later and Java 17 or 21, and install the additional dependency:

```bash
python -m pip install -r requirements-spark.txt
```

Set `JAVA_HOME` to the installed Java runtime if necessary. Initial ingestion requires internet access; the DWD backfill can be repeated offline using cached archives.

## Workflow 1 — Daily Open-Meteo ETL

### Data Source and Coverage

The Open-Meteo Historical Weather API supplies daily weather data for Hannover, Berlin, Hamburg, Munich and Cologne. The default configuration in `src/config.py` covers January 1 to December 31, 2024.

| Variable | Unit / description |
| --- | --- |
| Daily mean temperature | °C |
| Daily maximum temperature | °C |
| Daily minimum temperature | °C |
| Daily precipitation | mm |
| City, month, year | Derived identifiers and date fields |

### Running the Pipeline

```bash
python src/pipeline.py
```

The pipeline extracts daily records, saves raw CSV files, transforms the data, runs quality checks, loads SQLite, validates the database and generates an ETL run summary.

### Data Quality Validation

| Check | Purpose |
| --- | --- |
| Missing values | Identify incomplete records |
| Duplicate city-date records | Identify repeated observations |
| Temperature consistency | Check minimum ≤ mean ≤ maximum |
| Negative precipitation | Identify invalid negative values |
| Expected row count | Check the expected number of daily records |

The current daily quality checks log warnings rather than aborting the load. The default expected row count is 366 per city, corresponding to the 2024 leap year.

### SQLite Schema and Database Validation

Database: `data/weather.db` · Table: `weather_data`

| Column | Description |
| --- | --- |
| `date` | Observation date |
| `mean_temp` | Daily mean temperature (°C) |
| `max_temp` | Daily maximum temperature (°C) |
| `min_temp` | Daily minimum temperature (°C) |
| `precipitation` | Daily precipitation (mm) |
| `city` | City identifier |
| `month` | Derived month |
| `year` | Derived year |

Database validation reports table availability, schema, row count, date range and sample records.

### Logging and ETL Reporting

| Output | Location |
| --- | --- |
| Raw CSV files | `data/raw/` |
| Cleaned CSV files | `data/processed/` |
| SQLite database | `data/weather.db` |
| Pipeline logs | `outputs/logs/pipeline.log` |
| ETL summary | `outputs/reports/etl_summary.txt` |

The run summary includes execution status, cities processed, rows processed and loaded, date range, quality-check counts and timestamp. Logging also covers the separately executed analysis and visualization modules.

### Climate Analysis

After the daily ETL creates the SQLite database, run:

```bash
python src/analyze.py
```

The SQL analysis generates average temperature by city, annual precipitation by city, warmest days, coldest days and monthly climate summaries. CSV results are written to `outputs/analysis/`.

### Climate Visualizations

After generating the SQL summaries, run:

```bash
python src/visualize.py
```

| Figure | Chart type |
| --- | --- |
| Average Temperature by City | Bar chart |
| Annual Precipitation by City | Bar chart |
| Monthly Climate Dynamics | Dual-axis precipitation bars and temperature lines |
| Temperature Profiles and Volatility | Box plots of daily mean, maximum and minimum temperatures |
| Rainfall Distribution on Wet Days | Box plot of days with precipitation greater than 0 mm |

Figures are saved to `outputs/figures/`.

### Daily ETL Results

| Metric | Value |
| --- | ---: |
| Observation year | 2024 |
| Cities | 5 |
| Daily records per city | 366 |
| Total daily records | 1,830 |
| SQL analytical outputs | 5 |
| Generated figures | 5 |

### Example Visualizations

![Average temperature by city in 2024](docs/figures/average_temperature_by_city.png)

![Daily precipitation distribution on wet days in 2024](docs/figures/rainfall_distribution_boxplot.png)

Source: Open-Meteo Historical Weather API (CC BY 4.0). Charts summarize the daily 2024 dataset.

## Workflow 2 — DWD Hourly Rainfall Backfill

### Data Source and Station Coverage

The Deutscher Wetterdienst (DWD) Climate Data Center provides historical hourly precipitation observations from German weather stations. The default pilot uses 20 stations, including Hannover, for calendar year 2024. The catalog `config/dwd_pilot.csv` pins station identifiers, names and archive filenames.

| Variable | Description |
| --- | --- |
| `STATIONS_ID` | DWD station identifier |
| `MESS_DATUM` | DWD reference hour in UTC, as verified by archive metadata |
| `R1` | Hourly precipitation (mm) |
| `QN_8` | DWD quality level |

### Running the Backfill

```bash
python src/dwd_hourly.py
```

The backfill downloads and caches the station ZIP files, validates the archives, and writes observations and provenance into `data/dwd_rainfall.db`.

Repeat the same load offline:

```bash
python src/dwd_hourly.py --offline
```

An identical rerun against the same database is expected to return `inserted_rows: 0`.

| CLI argument | Purpose |
| --- | --- |
| `--catalog` | Select a station and archive catalog |
| `--archives` | Select the local archive cache |
| `--db` | Select the SQLite database |
| `--start` | Inclusive UTC start date (`YYYY-MM-DD`) |
| `--end` | Exclusive UTC end date (`YYYY-MM-DD`) |
| `--offline` | Reuse cached archives without downloading |

The default date window is `[2024-01-01, 2025-01-01)`. A different window requires catalogued archives covering that window.

### Data Quality Validation

| Check | Purpose |
| --- | --- |
| Archive and station identity | Validate station identifiers and source archive names |
| Metadata | Confirm UTC reference hours and millimetre units for the requested period |
| Schema and timestamps | Validate required source columns and hourly timestamps |
| Duplicate observations | Reject duplicate station-hour records |
| Precipitation values | Reject invalid values; map `-999` to SQL `NULL` and preserve measured zero |
| Quality levels | Preserve valid DWD quality levels; map the missing marker to `NULL` |
| Coverage | Count expected, reported, measured and absent hours separately |

Invalid source records abort the batch. Missing measurements and absent hours are reported separately and are not treated as zero precipitation.

### SQLite Schema

Database: `data/dwd_rainfall.db`

| Table / view | Purpose |
| --- | --- |
| `dwd_station` | Station identifiers and names |
| `dwd_archive` | Archive SHA-256, station ID, source URL and size |
| `dwd_hourly_precipitation` | Hourly observations, quality levels and source archive reference |
| `dwd_monthly_precipitation` | Station-month rainfall and coverage summary (view) |

Hourly observation schema:

| Column | Description |
| --- | --- |
| `station_id` | DWD station identifier |
| `observed_at_utc` | UTC observation reference timestamp |
| `precipitation_mm` | Precipitation depth; nullable |
| `quality_level` | DWD quality level; nullable |
| `archive_sha256` | Reference to the source archive |

The observation table uses a composite primary key of `station_id` and `observed_at_utc`.

### Archive Provenance and Backfill Reliability

- Source ZIPs are cached locally and their URLs, sizes and SHA-256 hashes are recorded.
- Identical reruns do not insert duplicate station-hours.
- Existing observations are checked against incoming records.
- Archive revisions that change or withdraw a stored observation within the selected stations and date window abort the batch.
- Failed observation batches roll back rather than partially loading incoming records.

### SQL Analysis and Coverage Reporting

Example monthly aggregation from the DWD SQLite database:

```sql
SELECT month_utc, reported_hours, measured_hours, recorded_mm
FROM dwd_monthly_precipitation
WHERE station_id = '02014'
ORDER BY month_utc;
```

Review coverage before interpreting `recorded_mm` as a monthly total. Months with missing measurements or absent hours may have only a partial total.

| Output | Location / format |
| --- | --- |
| Cached ZIP archives | `data/raw/dwd/hourly_precipitation/` |
| SQLite observations and provenance | `data/dwd_rainfall.db` |
| Backfill coverage summary | JSON printed to the terminal |
| Monthly summaries | SQLite view `dwd_monthly_precipitation` |

### DWD Pilot Results

| Metric | Value |
| --- | ---: |
| Stations | 20 |
| Observation year | 2024 |
| Expected station-hours | 175,680 |
| Ingested station-hours | 175,586 |
| Measured precipitation observations | 175,063 |
| Missing measurements | 523 |
| Absent station-hours | 94 |
| Measured coverage | 99.65% |
| Expected station-days | 7,320 |
| Complete measured station-days | 7,275 |
| Additional rows on identical rerun | 0 |

Measured coverage is the number of non-null precipitation observations divided by expected station-hours. Complete station-days have 24 measured hourly values; model eligibility will additionally depend on historical feature coverage and correct rainfall interval alignment.

## PySpark and Parquet Processing

### Running the Spark Pipeline

After installing the Spark dependencies and generating the DWD cache and SQLite reference, run:

```bash
python src/dwd_spark.py
```

PySpark reads the cached ZIPs in parallel using the shared DWD archive validation rules. The pilot runs locally with two worker threads.

Use the same catalog and date window as the SQLite reference. For another run, use `--output` with a new directory. Existing snapshots are protected against accidental replacement.

### Parquet Storage and Partitioning

The verified snapshot is published to `data/processed/dwd_hourly_parquet/`.

| Output | Description |
| --- | --- |
| `hourly/` | Hourly Parquet dataset partitioned by UTC year and month |
| `verification.json` | Verification results, observation counts and file layout |

The pilot writes one Parquet file per month. The hourly records preserve station identifiers, observation timestamps, precipitation, quality levels and archive hashes.

### Spark SQL and SQLite Reconciliation

| Verification | Purpose |
| --- | --- |
| Parquet read-back | Verify the actual stored dataset |
| Hourly record comparison | Match station-hours, rainfall values, nulls, quality levels and source hashes against SQLite |
| Spark SQL monthly aggregation | Compare station-month totals and reported/measured hour counts against SQLite |
| Snapshot publication | Publish the snapshot only after the comparisons pass |

### PySpark Pilot Results

| Metric | Value |
| --- | ---: |
| Verified hourly records | 175,586 |
| Verified station-month summaries | 240 |
| Parquet monthly partitions | 12 |
| Parquet files | 12 |
| Local worker threads | 2 |
| Hourly reconciliation | Passed |
| Monthly aggregation reconciliation | Passed |

These results demonstrate correctness on the local pilot. They do not yet establish distributed processing performance or a performance advantage over CSV; those claims require controlled benchmarks.

## Automated Testing

With the Spark dependencies and Java runtime available, run the test suite from the repository root:

```bash
python -m unittest discover -s tests -v
```

| Test module | Scope |
| --- | --- |
| `tests/test_dwd_hourly.py` | Hourly ingestion, validation, repeatability and rollback behavior |
| `tests/test_dwd_spark.py` | Parquet verification against SQLite with spaces and a comma in the archive path |

A separate manual check confirmed that altering a rainfall value in the SQLite reference causes Spark verification to fail before publishing the Parquet snapshot.

The merged [DWD backfill PR](https://github.com/nnaemeka-ndubuisi/climate-data-etl/pull/1) and [PySpark PR](https://github.com/nnaemeka-ndubuisi/climate-data-etl/pull/2) document the pilot runs. The latter reports seven passing tests.

## Current Limitations

- Both default workflows cover 2024 only. Long-term trends and multi-year prediction evaluation require additional data.
- The daily pipeline uses warning-only quality checks and a replace-then-append database load; stronger batch validation and recovery remain future improvements.
- The DWD catalog and archive validation currently target the pilot configuration. Scaling requires catalog expansion and assessment of historical archive coverage, units and timestamp conventions.
- Missing and absent DWD hours can lead to partial rainfall totals. Complete target and feature windows must be checked before model training.
- Spark verification has been performed locally, not on a multi-worker cloud cluster. CSV/Parquet performance benchmarks are pending.
- Rainfall prediction, Azure training, automated CI and the interactive dashboard are planned, not implemented.

## Version History

| Version | Milestone | Status |
| --- | --- | --- |
| v1.0 | Basic API extraction, transformation, SQLite loading and validation | Tagged |
| v2.0 | Configuration-driven multi-city ETL | Tagged |
| v3.0 | Logging, data quality checks and ETL reporting | Tagged |
| v4.0 | SQL analytics and climate visualization | Tagged |
| v5.0 | DWD hourly backfill, provenance, coverage, PySpark, Parquet and automated tests | Implemented; tag pending |

## Roadmap

### v6.0 — Large-Scale Data Engineering

- Expand the DWD historical backfill toward 500 stations covering 2016–2025, subject to archive availability and quality. The theoretical maximum is 43.8 million station-hours; report actual accepted counts and coverage.
- Benchmark identical monthly rainfall and coverage queries on CSV and partitioned Parquet using PySpark and Spark SQL.
- Verify equal results and report runtime, data scanned, storage layout and execution configuration.
- Extend automated tests, introduce GitHub Actions CI and improve ingestion reliability where needed.

### v7.0 — Rainfall Prediction and Machine Learning

The research question is: **At 00:00 UTC, what is the probability that a station will record at least 10 mm of precipitation during the following 24 hours?** The 10 mm threshold is a project-defined event threshold, not an official severe-weather warning criterion.

Build one training row per eligible station-day with past rainfall totals, recent wet hours and seasonal features. Confirm DWD rainfall accumulation intervals, reference-hour semantics and observation availability before aligning feature and label windows.

| Parameter | Planned specification |
| --- | --- |
| Prediction unit | Station-day |
| Forecast issue time | 00:00 UTC |
| Prediction horizon | Following 24 hours |
| Positive event | Total precipitation ≥ 10 mm |
| Label requirement | All 24 target hours measured |
| Training period | 2016–2021 |
| Validation period | 2022–2023 |
| Held-out testing period | 2024–2025 |
| Baseline | Station-month historical event probability estimated from training data |
| Primary model | PySpark ML logistic regression |
| Candidate model | Boosted trees, if justified by validation results |
| Evaluation | Precision–recall, PR-AUC, Brier score and calibration; report event prevalence |

Use only observations available at forecast time. The existing 2024 pilot may be used for deterministic schema, coverage and feature-generation checks, not feature selection, model selection or tuning. Reserve the held-out period for final model evaluation. Fit baselines and preprocessing on training data and use validation for model selection. Document exclusions and any departures from this protocol.

The planned rainfall-history model is a research baseline, not an operational meteorological forecast.

### v8.0 — Azure ML and MLOps

- Publish versioned feature snapshots to Azure Storage.
- Run reproducible training as Azure Machine Learning SDK v2 command jobs.
- Track dataset versions, parameters and evaluation metrics with MLflow.
- Register a model if it demonstrates improvement over the baseline under the chosen evaluation criteria.
- Implement batch scoring and write predicted probabilities to a table for downstream reporting.

Cloud execution is subject to available Azure access and budget.

### v9.0 — Interactive Analytics Dashboard

- Develop a Streamlit dashboard using Plotly.
- Explore historical rainfall, station coverage and prediction probabilities.
- Present model evaluation results and communicate prediction limitations.

Optional extensions include climate anomaly detection, Docker, PostgreSQL, Airflow, distributed Azure Databricks benchmarks and broader cloud deployment.

## Data Sources and Attribution

| Source | Description and license |
| --- | --- |
| [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) | Historical daily weather data; CC BY 4.0 |
| [DWD historical hourly precipitation archive](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/precipitation/historical/) | Deutscher Wetterdienst, Climate Data Center, *Hourly station observations of precipitation for Germany*, v24.03; CC BY 4.0 |

See the [DWD dataset description](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/precipitation/DESCRIPTION_obsgermany_climate_hourly_precipitation_en.pdf) for additional information. Data attribution is provided under the [Creative Commons Attribution 4.0 license](https://creativecommons.org/licenses/by/4.0/).

## License

The source code is licensed under the [MIT License](LICENSE). Third-party data remain subject to their respective source licenses and attribution requirements.
