import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from src.dwd_hourly import load_batch


START = date(2024, 1, 1)
END = date(2024, 1, 2)


def write_station(directory, station_id, observations, reference="in UTC"):
    filename = f"stundenwerte_RR_{station_id}_20230101_20241231_hist.zip"
    metadata = (
        "Parameter;Von_Datum;Bis_Datum;Einheit;Zusatz-Info\n"
        f"R1;20230101;20241231;mm;{reference}\n"
    )
    product = "STATIONS_ID;MESS_DATUM;QN_8;  R1;RS_IND;WRTR;eor\n"
    for timestamp, precipitation in observations:
        product += f"{int(station_id)};{timestamp};10;{precipitation};0;0;eor\n"
    with ZipFile(directory / filename, "w") as archive:
        archive.writestr(f"Metadaten_Parameter_rr_stunde_{station_id}.txt", metadata)
        archive.writestr(f"produkt_rr_stunde_20230101_20241231_{station_id}.txt", product)
    return (f"Station {station_id}", filename)


class HourlyDwdTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "rainfall.db"

    def test_zero_and_missing_depth_remain_distinct_on_rerun(self):
        stations = {"00001": write_station(self.root, "00001", [
            ("2023123123", "7"), ("2024010100", "0"),
            ("2024010101", "-999"), ("2024010200", "9"),
        ])}
        first = load_batch(self.db, stations, self.root, START, END)
        repeat = load_batch(self.db, stations, self.root, START, END)
        self.assertEqual((first["inserted_rows"], repeat["inserted_rows"]), (2, 0))
        self.assertEqual((first["missing_values"], first["absent_hours"]), (1, 22))
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT precipitation_mm FROM dwd_hourly_precipitation ORDER BY observed_at_utc"
                ).fetchall(),
                [(0.0,), (None,)],
            )

    def test_invalid_second_station_rolls_back_the_batch(self):
        stations = {
            "00001": write_station(self.root, "00001", [("2024010100", "1")]),
            "00002": write_station(self.root, "00002", [("2024010100", "-2")]),
        }
        with self.assertRaisesRegex(ValueError, "invalid rainfall depth"):
            load_batch(self.db, stations, self.root, START, END)
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM dwd_archive").fetchone(), (0,))
            self.assertEqual(connection.execute("SELECT count(*) FROM dwd_hourly_precipitation").fetchone(), (0,))

    def test_archive_revision_preserves_committed_values(self):
        stations = {"00001": write_station(self.root, "00001", [("2024010100", "1")])}
        load_batch(self.db, stations, self.root, START, END)
        write_station(self.root, "00001", [("2024010100", "2")])
        with self.assertRaisesRegex(ValueError, "archive revises existing observation"):
            load_batch(self.db, stations, self.root, START, END)
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(connection.execute("SELECT precipitation_mm FROM dwd_hourly_precipitation").fetchall(), [(1.0,)])
            self.assertEqual(connection.execute("SELECT count(*) FROM dwd_archive").fetchone(), (1,))

    def test_archive_withdrawal_rolls_back_reimport(self):
        station_id = "00001"
        stations = {station_id: write_station(self.root, station_id, [
            ("2024010100", "1"), ("2024010101", "2"),
        ])}
        load_batch(self.db, stations, self.root, START, END)

        write_station(self.root, station_id, [("2024010100", "1"), ("2024010102", "3")])
        with self.assertRaisesRegex(ValueError, "archive withdraws existing observation"):
            load_batch(self.db, stations, self.root, START, END)

        with closing(sqlite3.connect(self.db)) as connection:
            rows = connection.execute(
                "SELECT observed_at_utc, precipitation_mm FROM dwd_hourly_precipitation "
                "ORDER BY observed_at_utc"
            ).fetchall()
            self.assertEqual(rows, [("2024-01-01T00:00:00Z", 1.0), ("2024-01-01T01:00:00Z", 2.0)])
            self.assertEqual(connection.execute("SELECT count(*) FROM dwd_archive").fetchone(), (1,))

    def test_reimport_checks_only_requested_stations_and_dates(self):
        stations = {
            "00001": write_station(self.root, "00001", [
                ("2024010100", "1"), ("2024010200", "2"),
            ]),
            "00002": write_station(self.root, "00002", [("2024010100", "3")]),
        }
        load_batch(self.db, stations, self.root, START, date(2024, 1, 3))

        summary = load_batch(self.db, {"00001": stations["00001"]}, self.root, START, END)
        self.assertEqual((summary["reported_hours"], summary["inserted_rows"]), (1, 0))

    def test_unconfirmed_utc_metadata_rejects_the_archive(self):
        stations = {
            "00001": write_station(self.root, "00001", [("2024010100", "1")], reference="in MEZ")
        }
        with self.assertRaisesRegex(ValueError, "metadata must confirm UTC"):
            load_batch(self.db, stations, self.root, START, END)
