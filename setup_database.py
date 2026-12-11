import csv
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "sensor_history.db"
CSV_PATH = Path.home() / "Downloads" / "sensor_history.csv"

with sqlite3.connect(DB_PATH) as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS telemetry (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            temperature REAL NOT NULL,
            humidity REAL NOT NULL
        )
    """)

    existing = conn.execute(
        "SELECT COUNT(*) FROM telemetry"
    ).fetchone()[0]

    if existing == 0 and CSV_PATH.exists():
        with CSV_PATH.open("r", newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            rows = [
                (
                    row["timestamp"],
                    float(row["temperature"]),
                    float(row["humidity"])
                )
                for row in reader
                if row.get("timestamp")
                and row.get("temperature")
                and row.get("humidity")
            ]

        conn.executemany("""
            INSERT INTO telemetry (timestamp, temperature, humidity)
            VALUES (?, ?, ?)
        """, rows)

        print(f"Imported {len(rows)} readings from CSV.")
    else:
        print(f"Database already contains {existing} readings; import skipped.")

    total = conn.execute(
        "SELECT COUNT(*) FROM telemetry"
    ).fetchone()[0]

    print(f"Database: {DB_PATH}")
    print(f"Total saved readings: {total}")
