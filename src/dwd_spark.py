"""Build a local partitioned DWD rainfall snapshot and reconcile it to SQLite."""

import argparse
import hashlib
import io
import json
import os
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import date
from functools import partial
from itertools import zip_longest
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

from pyspark.errors import PySparkException
from pyspark.sql import SparkSession, functions as F

from dwd_hourly import ROOT, read_catalog, read_observations


INPUT_SCHEMA = """
    station_id STRING, observed_at_utc STRING, precipitation_mm DOUBLE,
    quality_level INT, archive_sha256 STRING
"""
MONTHLY_SQL = """
    SELECT station_id, date_format(observed_at_utc, 'yyyy-MM') AS month_utc,
        count(*) AS reported_hours, count(precipitation_mm) AS measured_hours,
        round(sum(precipitation_mm), 3) AS recorded_mm
    FROM dwd_hourly_parquet
    GROUP BY station_id, date_format(observed_at_utc, 'yyyy-MM')
    ORDER BY station_id, month_utc
"""


def parse_archive(record, station_by_filename, start, end):
    uri, data = record
    filename = PurePosixPath(unquote(urlsplit(uri).path)).name
    checksum = hashlib.sha256(data).hexdigest()
    with ZipFile(io.BytesIO(data)) as archive:
        yield from read_observations(archive, station_by_filename[filename], start, end, checksum)


def compare_rows(expected, actual, label):
    sentinel = object()
    count = 0
    for sqlite_row, spark_row in zip_longest(expected, actual, fillvalue=sentinel):
        count += 1
        if sqlite_row is sentinel or spark_row is sentinel:
            raise ValueError(f"{label}: SQLite and Parquet have different row counts")
        if tuple(sqlite_row) != tuple(spark_row):
            raise ValueError(f"{label}: SQLite and Parquet differ for {tuple(sqlite_row)[:2]}")
    return count


def verify_snapshot(spark, snapshot, baseline, station_ids, start, end):
    dataset = spark.read.parquet(str(snapshot))
    dataset.createOrReplaceTempView("dwd_hourly_parquet")
    hourly = (
        dataset.select(
            "station_id",
            F.date_format("observed_at_utc", "yyyy-MM-dd'T'HH:mm:ss'Z'").alias("observed_at_utc"),
            "precipitation_mm",
            "quality_level",
            "archive_sha256",
        )
        .orderBy("station_id", "observed_at_utc")
    )
    placeholders = ",".join("?" for _ in station_ids)
    window = (
        f"WHERE station_id IN ({placeholders}) AND observed_at_utc >= ? AND observed_at_utc < ?"
    )
    parameters = (*station_ids, f"{start}T00:00:00Z", f"{end}T00:00:00Z")
    with closing(sqlite3.connect(f"{baseline.resolve().as_uri()}?mode=ro", uri=True)) as db:
        expected_hourly = db.execute(
            f"""
            SELECT station_id, observed_at_utc, precipitation_mm, quality_level, archive_sha256
            FROM dwd_hourly_precipitation {window}
            ORDER BY station_id, observed_at_utc
            """,
            parameters,
        )
        hourly_count = compare_rows(expected_hourly, hourly.toLocalIterator(), "Station-hour")
        expected_monthly = db.execute(
            f"""
            SELECT station_id, substr(observed_at_utc, 1, 7) AS month_utc,
                count(*), count(precipitation_mm), round(sum(precipitation_mm), 3)
            FROM dwd_hourly_precipitation {window}
            GROUP BY station_id, month_utc
            ORDER BY station_id, month_utc
            """,
            parameters,
        )
        monthly_count = compare_rows(
            expected_monthly, spark.sql(MONTHLY_SQL).toLocalIterator(), "Station-month"
        )
    return hourly_count, monthly_count


def build_snapshot(catalog, archives, baseline, output, start, end):
    if output.exists():
        raise FileExistsError(f"snapshot already exists: {output}")
    if not baseline.is_file():
        raise FileNotFoundError(f"SQLite baseline does not exist: {baseline}")
    stations = read_catalog(catalog, start, end)
    station_by_filename = {filename: station_id for station_id, (_, filename) in stations.items()}
    paths = [(archives / filename).resolve() for filename in station_by_filename]
    missing = [path.name for path in paths if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"missing {len(missing)} cached DWD archives, including {missing[0]}")

    output.parent.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    spark = (
        SparkSession.builder.appName("DWD rainfall Parquet pilot")
        .master("local[2]")
        .config("spark.ui.enabled", "false")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "12")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    try:
        spark.sparkContext.addPyFile(str(Path(__file__).with_name("dwd_hourly.py").resolve()))
        # Hadoop expects local paths without URI-escaped spaces.
        archives_rdd = spark.sparkContext.binaryFiles(
            ",".join(str(path) for path in paths), minPartitions=len(paths)
        )
        parse = partial(parse_archive, station_by_filename=station_by_filename, start=start, end=end)
        observations = spark.createDataFrame(archives_rdd.flatMap(parse), schema=INPUT_SCHEMA)
        observations = (
            observations.withColumn("observed_at_utc", F.to_timestamp("observed_at_utc"))
            .withColumn("year", F.year("observed_at_utc"))
            .withColumn("month", F.month("observed_at_utc"))
        )
        with tempfile.TemporaryDirectory(prefix="dwd-spark-", dir=output.parent) as temp:
            stage = Path(temp) / "snapshot"
            parquet_dir = stage / "hourly"
            observations.repartition("year", "month").write.partitionBy("year", "month").parquet(
                str(parquet_dir)
            )
            hourly_count, monthly_count = verify_snapshot(
                spark, parquet_dir, baseline, tuple(stations), start, end
            )
            files = sorted(parquet_dir.glob("year=*/month=*/*.parquet"))
            summary = {
                "stations": len(stations),
                "start_inclusive": start.isoformat(),
                "end_exclusive": end.isoformat(),
                "spark_version": spark.version,
                "spark_master": spark.sparkContext.master,
                "station_hours_matched": hourly_count,
                "station_months_matched": monthly_count,
                "parquet_partitions": len({file.parent for file in files}),
                "parquet_files": len(files),
                "parquet_bytes": sum(file.stat().st_size for file in files),
            }
            (stage / "verification.json").write_text(
                json.dumps(summary, indent=2) + "\n", encoding="utf-8"
            )
            stage.rename(output)
    finally:
        spark.stop()
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=ROOT / "config/dwd_pilot.csv")
    parser.add_argument("--archives", type=Path, default=ROOT / "data/raw/dwd/hourly_precipitation")
    parser.add_argument("--sqlite", type=Path, default=ROOT / "data/dwd_rainfall.db")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/dwd_hourly_parquet")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2024, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2025, 1, 1), help="exclusive UTC date")
    args = parser.parse_args()
    if args.start >= args.end:
        parser.error("--end must be after --start")
    try:
        summary = build_snapshot(args.catalog, args.archives, args.sqlite, args.output, args.start, args.end)
        print(json.dumps(summary, indent=2))
    except (OSError, sqlite3.Error, ValueError, PySparkException) as error:
        parser.exit(1, f"Spark backfill failed: {error}\n")


if __name__ == "__main__":
    main()
