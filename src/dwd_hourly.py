"""Backfill verified DWD hourly precipitation observations into SQLite."""

import argparse
import csv
import hashlib
import io
import json
import math
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_ROOT = (
    "https://opendata.dwd.de/climate_environment/CDC/observations_germany/"
    "climate/hourly/precipitation/historical/"
)
ARCHIVE_NAME = re.compile(r"stundenwerte_RR_([0-9]{5})_([0-9]{8})_([0-9]{8})_hist\.zip")
DWD_COLUMNS = {"STATIONS_ID", "MESS_DATUM", "QN_8", "R1"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS dwd_station (
    station_id TEXT PRIMARY KEY NOT NULL,
    station_name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dwd_archive (
    sha256 TEXT PRIMARY KEY NOT NULL,
    station_id TEXT NOT NULL REFERENCES dwd_station,
    source_url TEXT NOT NULL,
    size_bytes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS dwd_hourly_precipitation (
    station_id TEXT NOT NULL REFERENCES dwd_station,
    observed_at_utc TEXT NOT NULL,
    precipitation_mm REAL CHECK (precipitation_mm >= 0),
    quality_level INTEGER CHECK (quality_level >= 0),
    archive_sha256 TEXT NOT NULL REFERENCES dwd_archive,
    PRIMARY KEY (station_id, observed_at_utc)
);
CREATE VIEW IF NOT EXISTS dwd_monthly_precipitation AS
SELECT
    h.station_id, s.station_name, substr(h.observed_at_utc, 1, 7) AS month_utc,
    count(*) AS reported_hours,
    count(h.precipitation_mm) AS measured_hours,
    round(sum(h.precipitation_mm), 3) AS recorded_mm
FROM dwd_hourly_precipitation AS h
JOIN dwd_station AS s USING (station_id)
GROUP BY h.station_id, s.station_name, month_utc;
"""


def read_catalog(path, start, end):
    start_day = start.strftime("%Y%m%d")
    last_day = (end - timedelta(days=1)).strftime("%Y%m%d")
    stations = {}
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        fields = ("station_id", "station_name", "archive")
        if not set(fields).issubset(reader.fieldnames or ()):
            raise ValueError(f"{path.name}: expected station_id, station_name, and archive columns")
        for row in reader:
            station_id, name, filename = ((row[key] or "").strip() for key in fields)
            match = ARCHIVE_NAME.fullmatch(filename)
            if not match or match[1] != station_id or station_id in stations or not name:
                raise ValueError(f"{path.name}: invalid or duplicate station entry {station_id!r}")
            if not (match[2] <= start_day and match[3] >= last_day):
                raise ValueError(f"{station_id}: archive dates do not cover the requested window")
            stations[station_id] = (name, filename)
    if not stations:
        raise ValueError(f"{path.name}: station catalog is empty")
    return stations


def cache_archive(path, offline):
    if path.is_file():
        return
    if offline:
        raise FileNotFoundError(f"missing cached DWD archive {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="dwd-download-", dir=path.parent) as temp:
        downloaded = Path(temp) / path.name
        with urlopen(ARCHIVE_ROOT + path.name, timeout=60) as response, downloaded.open("wb") as file:
            shutil.copyfileobj(response, file)
        with ZipFile(downloaded) as archive:
            if not archive.namelist():
                raise ValueError(f"{path.name}: empty ZIP archive")
        downloaded.replace(path)


def read_observations(archive, station_id, start, end, checksum):
    start_day = start.strftime("%Y%m%d")
    last_day = (end - timedelta(days=1)).strftime("%Y%m%d")
    metadata_name = f"Metadaten_Parameter_rr_stunde_{station_id}.txt"
    with archive.open(metadata_name) as metadata:
        intervals = csv.DictReader(io.TextIOWrapper(metadata, encoding="latin-1"), delimiter=";")
        utc_confirmed = any(
            row.get("Parameter") == "R1"
            and row["Einheit"].strip() == "mm"
            and row["Zusatz-Info"].strip().casefold() == "in utc"
            and row["Von_Datum"] <= start_day
            and row["Bis_Datum"] >= last_day
            for row in intervals
        )
    if not utc_confirmed:
        raise ValueError("the archive metadata must confirm UTC millimetre readings for the requested window")

    product_name = re.compile(rf"produkt_rr_stunde_[0-9]{{8}}_[0-9]{{8}}_{station_id}\.txt")
    products = [name for name in archive.namelist() if product_name.fullmatch(name)]
    if len(products) != 1:
        raise ValueError(f"expected exactly one precipitation product for {station_id}")
    seen = set()
    with archive.open(products[0]) as product:
        reader = csv.reader(io.TextIOWrapper(product, encoding="latin-1", newline=""), delimiter=";", strict=True)
        header = [field.strip() for field in next(reader, [])]
        if not DWD_COLUMNS.issubset(header) or len(set(header)) != len(header):
            raise ValueError("invalid DWD product header")
        station_column, time_column, quality_column, value_column = (
            header.index(key) for key in ("STATIONS_ID", "MESS_DATUM", "QN_8", "R1")
        )
        for line, row in enumerate(reader, 2):
            try:
                if len(row) != len(header):
                    raise ValueError("unexpected column count")
                stamp = row[time_column].strip()
                if len(stamp) != 10 or not stamp.isascii() or not stamp.isdigit():
                    raise ValueError(f"invalid reference hour {stamp!r}")
                if not start_day <= stamp[:8] <= last_day:
                    continue
                if row[station_column].strip().zfill(5) != station_id:
                    raise ValueError("observation has the wrong station ID")
                if stamp in seen:
                    raise ValueError(f"duplicate reference hour {stamp}")
                seen.add(stamp)
                hour = datetime.strptime(stamp, "%Y%m%d%H").strftime("%Y-%m-%dT%H:00:00Z")
                rainfall, quality = float(row[value_column]), int(row[quality_column])
                if not math.isfinite(rainfall) or (rainfall < 0 and rainfall != -999):
                    raise ValueError("invalid rainfall depth")
                if quality < 0 and quality != -999:
                    raise ValueError("invalid quality level")
                yield (
                    station_id, hour, None if rainfall == -999 else rainfall,
                    None if quality == -999 else quality, checksum,
                )
            except ValueError as error:
                raise ValueError(f"{products[0]}:{line}: {error}") from error
    if not seen:
        raise ValueError(f"station {station_id} has no observations within the requested window")


def load_batch(db, stations, archive_dir, start, end):
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TEMP TABLE incoming AS
            SELECT * FROM dwd_hourly_precipitation WHERE 0
        """)
        connection.execute(
            "CREATE UNIQUE INDEX temp.incoming_station_hour ON incoming (station_id, observed_at_utc)"
        )
        for station_id, (name, filename) in stations.items():
            path = archive_dir / filename
            data = path.read_bytes()
            checksum = hashlib.sha256(data).hexdigest()
            try:
                with ZipFile(io.BytesIO(data)) as archive:
                    connection.execute(
                        "INSERT INTO dwd_station VALUES (?, ?) ON CONFLICT(station_id) DO NOTHING",
                        (station_id, name),
                    )
                    connection.execute(
                        "INSERT INTO dwd_archive VALUES (?, ?, ?, ?) ON CONFLICT(sha256) DO NOTHING",
                        (checksum, station_id, ARCHIVE_ROOT + filename, len(data)),
                    )
                    connection.executemany(
                        "INSERT INTO incoming VALUES (?, ?, ?, ?, ?)",
                        read_observations(archive, station_id, start, end, checksum),
                    )
            except (BadZipFile, KeyError, ValueError, csv.Error) as error:
                raise ValueError(f"{filename}: {error}") from error

        conflict = connection.execute("""
            SELECT incoming.station_id, incoming.observed_at_utc
            FROM incoming
            JOIN dwd_hourly_precipitation AS existing USING (station_id, observed_at_utc)
            WHERE incoming.precipitation_mm IS NOT existing.precipitation_mm
               OR incoming.quality_level IS NOT existing.quality_level
            LIMIT 1
        """).fetchone()
        if conflict:
            raise ValueError(f"archive revises existing observation {conflict[0]} at {conflict[1]}")
        withdrawn = connection.execute("""
            SELECT existing.station_id, existing.observed_at_utc
            FROM dwd_hourly_precipitation AS existing
            WHERE existing.station_id IN (SELECT DISTINCT station_id FROM incoming)
              AND existing.observed_at_utc >= ?
              AND existing.observed_at_utc < ?
              AND NOT EXISTS (
                  SELECT 1 FROM incoming
                  WHERE incoming.station_id = existing.station_id
                    AND incoming.observed_at_utc = existing.observed_at_utc
              )
            ORDER BY existing.station_id, existing.observed_at_utc
            LIMIT 1
        """, (f"{start}T00:00:00Z", f"{end}T00:00:00Z")).fetchone()
        if withdrawn:
            raise ValueError(f"archive withdraws existing observation {withdrawn[0]} at {withdrawn[1]}")
        inserted = connection.execute("""
            INSERT INTO dwd_hourly_precipitation
            SELECT * FROM incoming WHERE true
            ON CONFLICT (station_id, observed_at_utc) DO NOTHING
        """).rowcount
        reported, measured = connection.execute(
            "SELECT count(*), count(precipitation_mm) FROM incoming"
        ).fetchone()
        complete_days = connection.execute("""
            SELECT count(*) FROM (
                SELECT station_id, substr(observed_at_utc, 1, 10)
                FROM incoming GROUP BY station_id, substr(observed_at_utc, 1, 10)
                HAVING count(precipitation_mm) = 24
            )
        """).fetchone()[0]
    days = (end - start).days * len(stations)
    return {
        "stations": len(stations),
        "start_inclusive": start.isoformat(),
        "end_exclusive": end.isoformat(),
        "expected_hours": days * 24,
        "reported_hours": reported,
        "measured_hours": measured,
        "missing_values": reported - measured,
        "absent_hours": days * 24 - reported,
        "complete_station_days": complete_days,
        "expected_station_days": days,
        "inserted_rows": inserted,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=ROOT / "config/dwd_pilot.csv")
    parser.add_argument("--archives", type=Path, default=ROOT / "data/raw/dwd/hourly_precipitation")
    parser.add_argument("--db", type=Path, default=ROOT / "data/dwd_rainfall.db")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2024, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2025, 1, 1), help="exclusive UTC date")
    parser.add_argument("--offline", action="store_true", help="use cached DWD archives only")
    args = parser.parse_args()
    if args.start >= args.end:
        parser.error("--end must be after --start")
    try:
        stations = read_catalog(args.catalog, args.start, args.end)
        for _, filename in stations.values():
            cache_archive(args.archives / filename, args.offline)
        print(json.dumps(load_batch(args.db, stations, args.archives, args.start, args.end), indent=2))
    except (OSError, sqlite3.Error, BadZipFile, KeyError, ValueError, csv.Error) as error:
        parser.exit(1, f"DWD backfill failed: {error}\n")


if __name__ == "__main__":
    main()
