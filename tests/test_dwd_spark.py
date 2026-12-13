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
    def test_archive_path_with_spaces_matches_sqlite(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            archives = folder / "cached station archives"
            archives.mkdir()
            station_id = "00001"
            name, filename = write_station(archives, station_id, [
                ("2024010100", "0"), ("2024010101", "-999"),
            ])
            catalog = folder / "stations.csv"
            with catalog.open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(("station_id", "station_name", "archive"))
                writer.writerow((station_id, name, filename))
            baseline = folder / "rainfall.db"
            load_batch(baseline, {station_id: (name, filename)}, archives, START, END)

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
            self.assertEqual(report["station_hours_matched"], 2)
            self.assertEqual(report["station_months_matched"], 1)
            self.assertEqual(report["parquet_partitions"], 1)
