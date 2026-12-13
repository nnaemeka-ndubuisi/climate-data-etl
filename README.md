# Climate Data ETL Pipeline

## Overview

This project demonstrates a production-style, end-to-end ETL (Extract, Transform, Load) pipeline for historical weather data using **Python, Pandas, SQLite, SQL, and the Open-Meteo Archive API**.

The pipeline automatically extracts daily weather observations for multiple German cities, performs data cleaning and quality validation, stores analysis-ready datasets in both CSV and SQLite formats, validates the resulting database using SQL queries, generates analytical summaries, and produces publication-quality visualizations.

The project demonstrates practical data engineering principles including:

- API integration
- Modular software architecture
- Configuration-driven workflows
- Automated ETL orchestration
- Data quality validation
- SQL database management
- Climate data analysis
- Scientific visualization
- Logging and reporting
- Reproducible software development using Git and GitHub

---

# Project Goals

- Extract historical weather observations from a public API
- Automate data ingestion for multiple cities
- Clean and transform raw datasets
- Perform automated data quality validation
- Store processed datasets in CSV and SQLite formats
- Validate database integrity using SQL
- Generate climate analytics using SQL queries
- Produce publication-quality visualizations
- Demonstrate reproducible ETL pipeline development

---

# Technologies

- Python
- Pandas
- NumPy
- Requests
- SQLite
- SQL
- Matplotlib
- Jupyter Notebook
- Git
- GitHub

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
│
├── data/
│   ├── raw/
│   ├── processed/
│   └── weather.db
│
├── outputs/
│   ├── analysis/
│   ├── figures/
│   ├── logs/
│   └── reports/
│
├── notebooks/
│
├── src/
│   ├── analyze.py
│   ├── config.py
│   ├── extract.py
│   ├── load.py
│   ├── logger.py
│   ├── pipeline.py
│   ├── quality.py
│   ├── report.py
│   ├── transform.py
│   ├── validate.py
│   └── visualize.py
│
├── README.md
├── requirements.txt
└── .gitignore
```

---

# ETL Architecture

```text
                 config.py
                      │
                      ▼
         Open-Meteo Archive API
                      │
                      ▼
                extract.py
                      │
                      ▼
                Raw CSV Files
                      │
                      ▼
              transform.py
                      │
                      ▼
          Data Quality Validation
              (quality.py)
                      │
                      ▼
            Clean CSV Files
                      │
                      ▼
                 load.py
                      │
                      ▼
            SQLite Database
                      │
                      ▼
             validate.py
                      │
                      ▼
             analyze.py (SQL)
                      │
                      ▼
            visualize.py
                      │
                      ▼
      Reports • Analysis • Figures
```

The complete workflow is orchestrated automatically by `pipeline.py`.

---

# Running the Pipeline

Execute the ETL pipeline:

```bash
python3 src/pipeline.py
```

The pipeline automatically performs:

1. Extract weather observations from the Open-Meteo Archive API
2. Save raw CSV files
3. Clean and transform datasets
4. Perform automated quality validation
5. Load data into SQLite
6. Validate the database
7. Generate an ETL run summary

---

# Climate Analysis

Run SQL-based analyses:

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

Generate visualizations:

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

### 5. Heavy Rainfall Distribution

- Box plot of precipitation
- Rainy days only

Figures are saved to:

```text
outputs/figures/
```

---

# Data Quality Validation

Each processed dataset is automatically checked for:

- Missing values
- Duplicate city-date records
- Temperature consistency
- Negative precipitation
- Expected row count

Results are recorded in the pipeline logs.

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
- Production-ready pipeline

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

# Future Enhancements

Planned improvements include:

- Interactive Streamlit dashboard
- Plotly visualizations
- Climate anomaly detection
- Multi-year comparisons
- Automated unit testing
- Docker containerization
- GitHub Actions CI/CD
- PostgreSQL backend
- Airflow orchestration
- Cloud deployment

---

# License

This repository is intended for educational, research, and portfolio purposes.
