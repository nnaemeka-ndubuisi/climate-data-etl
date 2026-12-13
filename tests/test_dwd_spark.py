import csv
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src.dwd_hourly import load_batch
from test_dwd_hourly import END, START, write_station


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("pyspark"), "PySpark is an optional dependency")
class SparkDwdTest(unittest.TestCase):
    def test_archive_paths_with_spaces_and_a_comma_match_sqlite(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            archives = folder / "cached station archives, 2024"
            archives.mkdir()
            stations = {
                "00001": write_station(archives, "00001", [
                    ("2024010100", "0"), ("2024010101", "-999"),
                ]),
                "00002": write_station(archives, "00002", [("2024010100", "3")]),
            }
            catalog = folder / "stations.csv"
            with catalog.open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(("station_id", "station_name", "archive"))
                writer.writerows((station_id, *station) for station_id, station in stations.items())
            baseline = folder / "rainfall.db"
            load_batch(baseline, stations, archives, START, END)

            output = folder / "snapshot"
            result = subprocess.run(
                [
                    sys.executable, str(ROOT / "src/dwd_spark.py"),
                    "--catalog", str(catalog), "--archives", str(archives),
                    "--sqlite", str(baseline), "--output", str(output),
                    "--start", START.isoformat(), "--end", END.isoformat(),
                ],
                cwd=ROOT, capture_output=True, text=True, timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads((output / "verification.json").read_text(encoding="utf-8"))
            self.assertEqual(report["stations"], 2)
            self.assertEqual(report["station_hours_matched"], 3)
            self.assertEqual(report["station_months_matched"], 2)
            self.assertEqual(report["parquet_partitions"], 1)
