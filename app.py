import os
import subprocess
import logging
import json
import smtplib
import ssl
import certifi
from email.message import EmailMessage
import csv
import sqlite3
import shutil
import hashlib
import threading
from io import StringIO
from pathlib import Path
from datetime import datetime, timezone, timedelta

from flask import Flask, jsonify, render_template, Response, request, send_file
from azure.eventhub import EventHubConsumerClient



def notify_user(title, message):
    script = """
    on run argv
        display notification (item 1 of argv) with title (item 2 of argv)
    end run
    """
    try:
        subprocess.run(
            ["osascript", "-e", script, message, title],
            check=True,
            capture_output=True,
            text=True,
            timeout=10
        )
    except Exception:
        app.logger.exception("macOS notification failed")


app = Flask(__name__, template_folder=str(Path(__file__).resolve().parent / "templates"))

APP_DATA_DIR = Path.home() / "Library" / "Application Support" / "AzureIoTDashboard"
APP_DATA_DIR.mkdir(parents=True, exist_ok=True)

LEGACY_DIR = Path(__file__).resolve().parent

def migrate_data(source, destination):
    if source.exists() and not destination.exists():
        if source.is_dir():
            shutil.copytree(source, destination)
        else:
            shutil.copy2(source, destination)

DB_PATH = APP_DATA_DIR / "sensor_history.db"
migrate_data(LEGACY_DIR / "sensor_history.db", DB_PATH)
MAX_HISTORY = 100
telemetry_lock = threading.Lock()

latest_telemetry = {
    "deviceId": "RayhanDevice01",
    "temperature": None,
    "humidity": None,
    "timestamp": None,
    "lastReceivedAt": None,
    "status": "Waiting for Azure telemetry"
}



def calculate_sha256(file_path):
    """Calculate the SHA-256 checksum of a file."""
    sha256 = hashlib.sha256()

    with open(file_path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            sha256.update(chunk)

    return sha256.hexdigest()


def init_database():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS telemetry (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                temperature REAL NOT NULL,
                humidity REAL NOT NULL
            )
        """)



        conn.execute("""
            CREATE TABLE IF NOT EXISTS alert_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                sensor TEXT NOT NULL,
                severity TEXT NOT NULL,
                value REAL NOT NULL,
                message TEXT NOT NULL
            )
        """)


# Remember the latest recorded severity for each sensor.
_alert_states = {"Temperature": "NORMAL", "Humidity": "NORMAL"}
_alert_state_lock = threading.Lock()


def send_s15_alert_email(record):
    sender = os.environ.get("SMTP_EMAIL", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "").strip()
    receiver = os.environ.get("ALERT_EMAIL", "").strip()

    if not sender or not password or not receiver:
        print("S15 email alert skipped: SMTP settings are missing.")
        return

    temperature = record["temperature"]
    humidity = record["humidity"]

    message = EmailMessage()
    message["Subject"] = (
        f"[S15] LectureRoom ALERT: {temperature:g} C, {humidity:g} %"
    )
    message["From"] = sender
    message["To"] = receiver
    message.set_content(
        "S15 Lecture Room 7-B alert detected.\n\n"
        f"Device: s15-2026512842\n"
        f"Temperature: {temperature:.2f} C\n"
        f"Humidity: {humidity:.2f} %\n"
        f"Discomfort Index: {record['discomfortIndex']:.2f}\n"
        f"Status: {record['discomfortStatus']}\n"
        f"Time: {record['timestamp']}\n\n"
        "Alert condition: temperature > 28 C AND humidity > 70 %."
    )

    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as server:
            server.starttls(
                context=ssl.create_default_context(cafile=certifi.where())
            )
            server.login(sender, password)
            server.send_message(message)
        print("S15 ALERT EMAIL SENT.")
    except Exception as error:
        print("S15 EMAIL ALERT ERROR:", type(error).__name__, str(error))




# S15 silent-device monitoring: alert once per outage.
_silent_alert_active = False
_silent_alert_lock = threading.Lock()
S15_SILENT_TIMEOUT_SECONDS = 600


def send_silent_device_email(alert_time):
    sender = os.environ.get("SMTP_EMAIL", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "").strip()
    receiver = os.environ.get("ALERT_EMAIL", "").strip()

    if not sender or not password or not receiver:
        print("S15 silent-device email skipped: SMTP settings are missing.")
        return

    message = EmailMessage()
    message["Subject"] = "[S15] LectureRoom ALERT: Device Silent for 10 Minutes"
    message["From"] = sender
    message["To"] = receiver
    message.set_content(
        "S15 Lecture Room 7-B silent-device alert.\n\n"
        "Device: s15-2026512842\n"
        "No telemetry has been received for at least 10 minutes.\n"
        f"Alert time: {alert_time}\n"
        "Please check the device, network, and Azure IoT connection."
    )

    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as server:
            server.starttls(
                context=ssl.create_default_context(cafile=certifi.where())
            )
            server.login(sender, password)
            server.send_message(message)
        print("S15 SILENT-DEVICE EMAIL SENT.")
    except Exception as error:
        print("S15 SILENT-DEVICE EMAIL ERROR:", type(error).__name__, str(error))


def _silent_device_monitor():
    global _silent_alert_active

    try:
        load_environment()
    except Exception as error:
        print("Silent-device monitor could not load configuration:",
              type(error).__name__, str(error))
        return

    monitor_started_at = datetime.now(timezone.utc)
    print("S15 silent-device monitor started. Timeout: 600 seconds.")

    while True:
        with telemetry_lock:
            last_received = latest_telemetry.get("lastReceivedAt")

        now = datetime.now(timezone.utc)

        if last_received:
            try:
                last_time = datetime.fromisoformat(
                    last_received.replace("Z", "+00:00")
                )
                if last_time.tzinfo is None:
                    last_time = last_time.replace(tzinfo=timezone.utc)
            except (TypeError, ValueError):
                last_time = monitor_started_at
        else:
            last_time = monitor_started_at

        elapsed = (now - last_time).total_seconds()

        print(
            f"S15 monitor check: age={elapsed:.1f}s, "
            f"alert_active={_silent_alert_active}"
        )

        if elapsed >= S15_SILENT_TIMEOUT_SECONDS:
            should_alert = False

            with _silent_alert_lock:
                if not _silent_alert_active:
                    _silent_alert_active = True
                    should_alert = True

            if should_alert:
                alert_time = now.isoformat()
                alert_message = (
                    "S15 device silent: no telemetry received for 10 minutes."
                )

                try:
                    with sqlite3.connect(DB_PATH, timeout=10) as conn:
                        conn.execute(
                            """
                            INSERT INTO alert_history
                            (timestamp, sensor, severity, value, message)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                alert_time,
                                "S15 Device",
                                "CRITICAL",
                                600.0,
                                alert_message
                            )
                        )
                    print("S15 SILENT-DEVICE ALERT RECORDED.")
                except sqlite3.Error as error:
                    print("Could not record silent-device alert:",
                          type(error).__name__, str(error))

                send_silent_device_email(alert_time)

        else:
            with _silent_alert_lock:
                if _silent_alert_active:
                    _silent_alert_active = False
                    print("S15 device telemetry resumed. Silent alert reset.")

        # Check every 15 seconds.
        threading.Event().wait(15)


def calculate_discomfort_index(temperature, humidity):
    result = (
        0.81 * temperature
        + 0.01 * humidity * (0.99 * temperature - 14.3)
        + 46.3
    )
    return round(result, 2)


def get_discomfort_status(index):
    if index < 70:
        return "PLEASANT"
    if index < 75:
        return "MILD"
    if index < 80:
        return "STUFFY"
    return "UNBEARABLE"


_s15_alert_active = False


def record_sensor_alerts(record):
    global _s15_alert_active

    checks = [
        ("Temperature", float(record["temperature"]), 30.0, 35.0, "°C"),
        ("Humidity", float(record["humidity"]), 70.0, 80.0, "%"),
    ]

    send_email = False

    with _alert_state_lock:
        with sqlite3.connect(DB_PATH, timeout=10) as conn:
            # Keep the existing per-sensor alert history.
            for sensor, value, warning, critical, unit in checks:
                if value >= critical:
                    severity = "CRITICAL"
                elif value >= warning:
                    severity = "WARNING"
                else:
                    severity = "NORMAL"

                previous = _alert_states[sensor]
                if severity != previous:
                    _alert_states[sensor] = severity

                    if severity != "NORMAL":
                        alert_message = (
                            f"{sensor} {severity.lower()}: {value:.1f} {unit}"
                        )
                        conn.execute("""
                            INSERT INTO alert_history
                            (timestamp, sensor, severity, value, message)
                            VALUES (?, ?, ?, ?, ?)
                        """, (
                            record["timestamp"],
                            sensor,
                            severity,
                            value,
                            alert_message
                        ))
                        print(
                            "ALERT RECORDED:",
                            sensor,
                            severity,
                            value,
                            unit
                        )

            # S15 email requires BOTH conditions at the same time.
            condition = (
                record["temperature"] > 28
                and record["humidity"] > 70
            )

            if condition and not _s15_alert_active:
                _s15_alert_active = True
                send_email = True

                conn.execute("""
                    INSERT INTO alert_history
                    (timestamp, sensor, severity, value, message)
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    record["timestamp"],
                    "S15 Lecture Room",
                    "CRITICAL",
                    record["discomfortIndex"],
                    "S15 alert: temperature > 28 C and humidity > 70 %"
                ))
                print("S15 COMBINED ALERT RECORDED.")

            elif not condition:
                _s15_alert_active = False

    if send_email:
        send_s15_alert_email(record)


def save_telemetry(record):
    with sqlite3.connect(DB_PATH, timeout=10) as conn:
        conn.execute("""
            INSERT INTO telemetry (timestamp, temperature, humidity)
            VALUES (?, ?, ?)
        """, (
            record["timestamp"],
            float(record["temperature"]),
            float(record["humidity"])
        ))


def get_recent_history(start=None, end=None, period=None, limit=MAX_HISTORY):
    query = """
        SELECT timestamp, temperature, humidity
        FROM telemetry
    """
    params = []
    conditions = []

    if start:
        conditions.append("timestamp >= ?")
        params.append(start)

    if end:
        conditions.append("timestamp <= ?")
        params.append(end)

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY id DESC"

    if limit is not None:
        query += " LIMIT ?"
        params.append(limit)

    with sqlite3.connect(DB_PATH, timeout=10) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, params).fetchall()

    return [dict(row) for row in reversed(rows)]


def load_environment():
    env_file = Path.home() / ".azure-iot-dashboard.env"

    if not env_file.exists():
        raise FileNotFoundError(
            "Azure configuration file not found."
        )

    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")

        if key and value:
            os.environ[key] = value


def receive_telemetry():
    try:
        load_environment()

        connection_string = os.environ.get(
            "IOTHUB_EVENTHUB_CONNECTION_STRING", ""
        ).strip()

        eventhub_name = os.environ.get(
            "IOTHUB_EVENTHUB_NAME", ""
        ).strip()

        if not connection_string or not eventhub_name:
            print("Azure configuration is missing.")
            return

        parts = {}

        for item in connection_string.split(";"):
            if "=" in item:
                key, value = item.split("=", 1)
                parts[key.strip()] = value.strip()

        endpoint = parts.get("Endpoint", "")

        if not endpoint.startswith("sb://"):
            print("Azure connection string must use an sb:// endpoint.")
            return

        if not parts.get("SharedAccessKeyName"):
            print("SharedAccessKeyName is missing.")
            return

        if not parts.get("SharedAccessKey"):
            print("SharedAccessKey is missing.")
            return

        if not endpoint.endswith("/"):
            parts["Endpoint"] = endpoint + "/"

        connection_string = ";".join(
            f"{key}={value}" for key, value in parts.items()
        )

        client = EventHubConsumerClient.from_connection_string(
            conn_str=connection_string,
            consumer_group="$Default"
        )

        def on_event(partition_context, event):
            if event is None:
                return

            try:
                body = event.body_as_str(encoding="UTF-8")
                data = json.loads(body)

                if not isinstance(data, dict):
                    print("Ignoring telemetry that is not a JSON object.")
                    return

                if data.get("scenario") != "S15":
                    print("Ignoring telemetry: scenario is not S15.")
                    return

                if data.get("deviceId") != "s15-2026512842":
                    print("Ignoring telemetry: device ID does not match S15.")
                    return

                temperature = float(data["temperature"])
                humidity = float(data["humidity"])

                if not (0 <= temperature <= 50):
                    print("Ignoring telemetry: temperature is out of range.")
                    return

                if not (0 <= humidity <= 100):
                    print("Ignoring telemetry: humidity is out of range.")
                    return

                index = calculate_discomfort_index(temperature, humidity)
                status = get_discomfort_status(index)

                record = {
                    "timestamp": data.get(
                        "timestamp",
                        datetime.now(timezone.utc).isoformat()
                    ),
                    "temperature": temperature,
                    "humidity": humidity,
                    "discomfortIndex": index,
                    "discomfortStatus": status
                }

                save_telemetry(record)
                record_sensor_alerts(record)

                with telemetry_lock:
                    latest_telemetry.update({
                        "deviceId": "s15-2026512842",
                        "scenario": "S15",
                        "temperature": temperature,
                        "humidity": humidity,
                        "discomfortIndex": index,
                        "discomfortStatus": status,
                        "timestamp": record["timestamp"],
                        "lastReceivedAt": datetime.now(timezone.utc).isoformat(),
                        "status": "Receiving Azure telemetry"
                    })

                print(
                    "S15 telemetry received:",
                    f"Temperature={temperature} C,",
                    f"Humidity={humidity} %,",
                    f"Index={index}, Status={status}"
                )

            except (ValueError, TypeError, sqlite3.Error) as error:
                print("Could not process telemetry:", str(error))

        print("Connecting to Azure Event Hub-compatible endpoint...")

        with client:
            print("Listening for Azure telemetry...")
            client.receive(
                on_event=on_event,
                starting_position="@latest"
            )

    except Exception as error:
        print("Azure receiver error:", type(error).__name__, str(error))


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/telemetry")
def get_telemetry():
    with telemetry_lock:
        data = dict(latest_telemetry)

    last_received = data.pop("lastReceivedAt", None)

    data["lastSeen"] = last_received

    if not last_received:
        data["deviceStatus"] = "WAITING"
    else:
        received_time = datetime.fromisoformat(last_received)
        age_seconds = (
            datetime.now(timezone.utc) - received_time
        ).total_seconds()

        data["deviceStatus"] = (
            "ONLINE" if age_seconds <= 30 else "OFFLINE"
        )

    return jsonify(data)


def history_filter_args():
    period = request.args.get("period", "all")

    kst = timezone(timedelta(hours=9))
    now = datetime.now(kst)

    start = None
    end = None

    if period == "today":
        start = now.replace(
            hour=0, minute=0, second=0, microsecond=0
        ).astimezone(timezone.utc)

    elif period == "24h":
        start = (now - timedelta(hours=24)).astimezone(timezone.utc)

    elif period == "7d":
        start = (now - timedelta(days=7)).astimezone(timezone.utc)

    elif period == "custom":
        start_text = request.args.get("start", "").strip()
        end_text = request.args.get("end", "").strip()

        if start_text:
            start = datetime.fromisoformat(start_text).replace(
                tzinfo=kst
            ).astimezone(timezone.utc)

        if end_text:
            end = datetime.fromisoformat(end_text).replace(
                hour=23, minute=59, second=59,
                microsecond=999999, tzinfo=kst
            ).astimezone(timezone.utc)

    return (
        start.isoformat() if start else None,
        end.isoformat() if end else None
    )


@app.route("/api/history")
def get_history():
    try:
        start, end = history_filter_args()
        return jsonify(get_recent_history(start=start, end=end))
    except ValueError:
        return jsonify({"error": "Invalid date format"}), 400




@app.route("/api/history/stats")
def history_stats():
    try:
        start, end = history_filter_args()

        query = """
            SELECT
                COUNT(*) AS count,
                MIN(temperature) AS temperature_min,
                MAX(temperature) AS temperature_max,
                AVG(temperature) AS temperature_avg,
                MIN(humidity) AS humidity_min,
                MAX(humidity) AS humidity_max,
                AVG(humidity) AS humidity_avg
            FROM telemetry
        """
        conditions = []
        params = []

        if start:
            conditions.append("timestamp >= ?")
            params.append(start)

        if end:
            conditions.append("timestamp <= ?")
            params.append(end)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        with sqlite3.connect(DB_PATH, timeout=10) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(query, params).fetchone()

        return jsonify(dict(row))

    except ValueError:
        return jsonify({"error": "Invalid date format"}), 400
    except sqlite3.Error:
        app.logger.exception("Statistics query failed")
        return jsonify({"error": "Could not calculate statistics"}), 500

@app.route("/api/history.csv")
def download_history_csv():
    try:
        start, end = history_filter_args()
        records = get_recent_history(start=start, end=end, limit=None)

        kst = timezone(timedelta(hours=9))
        output = StringIO()

        writer = csv.DictWriter(
            output,
            fieldnames=["timestamp", "temperature", "humidity"]
        )
        writer.writeheader()

        for record in records:
            row = dict(record)
            timestamp = row.get("timestamp")

            if timestamp:
                parsed = datetime.fromisoformat(str(timestamp))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)

                row["timestamp"] = parsed.astimezone(kst).strftime(
                    "%Y-%m-%d %H:%M:%S"
                )

            writer.writerow(row)

        return Response(
            output.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={
                "Content-Disposition":
                    "attachment; filename=sensor_history_kst.csv"
            }
        )

    except ValueError:
        return jsonify({"error": "Invalid date format"}), 400

@app.route("/api/alerts")
def get_alerts():
    try:
        page = max(1, int(request.args.get("page", 1)))
        per_page = min(100, max(1, int(request.args.get("per_page", 5))))
        severity = request.args.get("severity", "ALL").upper()

        if severity not in ("ALL", "WARNING", "CRITICAL"):
            return jsonify({"error": "Invalid severity filter"}), 400

        offset = (page - 1) * per_page

        with sqlite3.connect(DB_PATH, timeout=10) as conn:
            conn.row_factory = sqlite3.Row

            if severity == "ALL":
                total = conn.execute(
                    "SELECT COUNT(*) FROM alert_history"
                ).fetchone()[0]

                rows = conn.execute("""
                    SELECT id, timestamp, sensor, severity, value, message
                    FROM alert_history
                    ORDER BY id DESC
                    LIMIT ? OFFSET ?
                """, (per_page, offset)).fetchall()
            else:
                total = conn.execute(
                    "SELECT COUNT(*) FROM alert_history WHERE severity = ?",
                    (severity,)
                ).fetchone()[0]

                rows = conn.execute("""
                    SELECT id, timestamp, sensor, severity, value, message
                    FROM alert_history
                    WHERE severity = ?
                    ORDER BY id DESC
                    LIMIT ? OFFSET ?
                """, (severity, per_page, offset)).fetchall()

        return jsonify({
            "alerts": [dict(row) for row in rows],
            "page": page,
            "per_page": per_page,
            "total": total,
            "total_pages": (total + per_page - 1) // per_page,
            "severity": severity
        })

    except (sqlite3.Error, ValueError):
        app.logger.exception("Could not read alert history")
        return jsonify({"error": "Could not read alert history"}), 500
@app.route("/api/health")
def health():
    return jsonify({"status": "Backend running"})



SENSOR_CONTROL_PATH = APP_DATA_DIR / "sensor_control.json"
migrate_data(LEGACY_DIR / "sensor_control.json", SENSOR_CONTROL_PATH)


@app.route("/api/sensor-control", methods=["GET", "POST"])
def sensor_control():
    if request.method == "GET":
        if SENSOR_CONTROL_PATH.exists():
            try:
                return jsonify(json.loads(SENSOR_CONTROL_PATH.read_text()))
            except (OSError, json.JSONDecodeError):
                app.logger.exception("Could not read sensor control settings")
                return jsonify({"error": "Could not read sensor control settings"}), 500

        return jsonify({"mode": "RANDOM"})

    data = request.get_json(silent=True) or {}
    mode = str(data.get("mode", "")).upper()

    if mode not in ("MANUAL", "RANDOM", "STOP"):
        return jsonify({"error": "Invalid mode"}), 400

    control = {"mode": mode}

    if mode == "MANUAL":
        try:
            temperature = float(data["temperature"])
            humidity = float(data["humidity"])
        except (KeyError, TypeError, ValueError):
            return jsonify({"error": "Temperature and humidity must be numbers"}), 400

        if not 0 <= temperature <= 50:
            return jsonify({"error": "Temperature must be between 0 and 50"}), 400

        if not 0 <= humidity <= 100:
            return jsonify({"error": "Humidity must be between 0 and 100"}), 400

        control["temperature"] = temperature
        control["humidity"] = humidity

    try:
        temporary_path = SENSOR_CONTROL_PATH.with_suffix(".tmp")
        temporary_path.write_text(json.dumps(control))
        temporary_path.replace(SENSOR_CONTROL_PATH)
    except OSError:
        app.logger.exception("Could not save sensor control settings")
        return jsonify({"error": "Could not save sensor control settings"}), 500

    return jsonify({"success": True, **control})



# ---------- Database Backup API ----------

BACKUP_DIR = APP_DATA_DIR / "backups"
migrate_data(LEGACY_DIR / "backups", BACKUP_DIR)
BACKUP_DIR.mkdir(exist_ok=True)


AUDIT_LOG_DIR = APP_DATA_DIR / "logs"
migrate_data(LEGACY_DIR / "logs", AUDIT_LOG_DIR)
AUDIT_LOG_DIR.mkdir(exist_ok=True)
AUDIT_LOG_PATH = AUDIT_LOG_DIR / "backup_audit.json"
audit_lock = threading.Lock()


def record_backup_audit(event, status, filename, details=None):
    """Persist backup and restore events for the recovery audit report."""
    entry = {
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
        "event": event,
        "status": status,
        "filename": filename,
        "details": details or {}
    }

    with audit_lock:
        try:
            history = []
            if AUDIT_LOG_PATH.exists():
                history = json.loads(AUDIT_LOG_PATH.read_text(encoding="utf-8"))
                if not isinstance(history, list):
                    history = []

            history.append(entry)
            history = history[-500:]

            temporary_path = AUDIT_LOG_PATH.with_suffix(".tmp")
            temporary_path.write_text(
                json.dumps(history, indent=2, ensure_ascii=False),
                encoding="utf-8"
            )
            temporary_path.replace(AUDIT_LOG_PATH)

        except (OSError, json.JSONDecodeError):
            app.logger.exception("Could not save backup audit history")


def inspect_backup_database(file_path):
    """Read-only integrity and telemetry record check."""
    try:
        with sqlite3.connect(
            f"file:{file_path}?mode=ro", uri=True, timeout=10
        ) as conn:
            integrity = conn.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            tables = {
                row[0] for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }

            record_count = (
                conn.execute("SELECT COUNT(*) FROM telemetry").fetchone()[0]
                if "telemetry" in tables else None
            )

            return {
                "integrity": integrity,
                "telemetry_records": record_count
            }

    except (OSError, sqlite3.Error) as error:
        app.logger.exception("Backup inspection failed: %s", file_path.name)
        return {
            "integrity": "error",
            "telemetry_records": None
        }


@app.route("/api/backups", methods=["GET"])
def list_database_backups():
    try:
        backups = []

        for file in sorted(
            BACKUP_DIR.glob("sensor_history_*.db"),
            key=lambda item: item.stat().st_mtime,
            reverse=True
        ):
            backup_info = inspect_backup_database(file)

            manifest_path = BACKUP_DIR / (file.name + ".sha256")
            actual_checksum = calculate_sha256(file)

            if manifest_path.is_file():
                expected_checksum = manifest_path.read_text(
                    encoding="utf-8"
                ).strip()
                checksum_status = (
                    "verified"
                    if expected_checksum.lower() == actual_checksum.lower()
                    else "failed"
                )
            else:
                checksum_status = "legacy"

            backups.append({
                "filename": file.name,
                "size": file.stat().st_size,
                "created": datetime.fromtimestamp(
                    file.stat().st_mtime
                ).isoformat(),
                "sha256": actual_checksum,
                "checksum_status": checksum_status,
                "integrity": backup_info["integrity"],
                "telemetry_records": backup_info["telemetry_records"]
            })

        # ---------- Backup Alert System ----------
        alerts = []

        if not backups:
            alerts.append({
                "level": "warning",
                "message": "No database backups found."
            })

        for backup in backups:
            if backup["checksum_status"] == "failed":
                alerts.append({
                    "level": "critical",
                    "message": f"SHA-256 verification failed: {backup['filename']}"
                })

            if backup["integrity"] != "ok":
                alerts.append({
                    "level": "critical",
                    "message": f"SQLite integrity check failed: {backup['filename']}"
                })

        # ---------- Backup Age Monitoring ----------
        backup_age_hours = None
        age_status = "missing"

        if backups:
            latest_backup_time = datetime.fromisoformat(backups[0]["created"])
            backup_age_hours = round(
                max(0, (datetime.now() - latest_backup_time).total_seconds()) / 3600,
                2
            )

            if backup_age_hours > 48:
                age_status = "critical"
                alerts.append({
                    "level": "critical",
                    "message": f"Latest backup is {backup_age_hours} hours old."
                })
            elif backup_age_hours > 24:
                age_status = "warning"
                alerts.append({
                    "level": "warning",
                    "message": f"Latest backup is {backup_age_hours} hours old."
                })
            else:
                age_status = "healthy"

        health_status = "critical" if any(
            alert["level"] == "critical" for alert in alerts
        ) else ("warning" if alerts else "healthy")

        return jsonify({
            "success": True,
            "count": len(backups),
            "backups": backups,
            "backup_age_hours": backup_age_hours,
            "age_status": age_status,
            "health_status": health_status,
            "alerts": alerts
        })

    except OSError:
        app.logger.exception("Could not list database backups")
        return jsonify({"error": "Could not list backups"}), 500


@app.route("/api/backups/create", methods=["POST"])
def create_database_backup():
    try:
        if not DB_PATH.exists():
            return jsonify({"error": "Database not found"}), 404

        BACKUP_DIR.mkdir(exist_ok=True)

        filename = datetime.now().strftime(
            "sensor_history_%Y%m%d_%H%M%S.db"
        )
        backup_path = BACKUP_DIR / filename

        with sqlite3.connect(DB_PATH, timeout=10) as source:
            with sqlite3.connect(backup_path) as destination:
                source.backup(destination)

        checksum = calculate_sha256(backup_path)
        checksum_path = BACKUP_DIR / (filename + ".sha256")
        checksum_path.write_text(checksum + chr(10), encoding="utf-8")

        return jsonify({
            "success": True,
            "filename": filename,
            "size": backup_path.stat().st_size,
            "sha256": calculate_sha256(backup_path)
        }), 201

    except (OSError, sqlite3.Error):
        app.logger.exception("Database backup failed")
        return jsonify({"error": "Could not create backup"}), 500


# ---------- Database Restore API ----------

@app.route("/api/backups/restore", methods=["POST"])
def restore_database_backup():
    data = request.get_json(silent=True) or {}
    filename = data.get("filename", "")

    # Accept only backup filenames, never arbitrary paths.
    if (
        not isinstance(filename, str)
        or not filename.startswith("sensor_history_")
        or not filename.endswith(".db")
        or Path(filename).name != filename
        or "/" in filename
        or "\\" in filename
    ):
        return jsonify({"error": "Invalid backup filename"}), 400

    backup_path = BACKUP_DIR / filename

    if not backup_path.is_file():
        return jsonify({"error": "Backup file not found"}), 404

    try:
        with telemetry_lock:
            # Verify the saved SHA-256 checksum when a manifest exists.
            checksum_path = BACKUP_DIR / (filename + ".sha256")

            if checksum_path.is_file():
                expected_checksum = checksum_path.read_text(
                    encoding="utf-8"
                ).strip()

                actual_checksum = calculate_sha256(backup_path)

                if (
                    len(expected_checksum) != 64
                    or any(c not in "0123456789abcdefABCDEF"
                           for c in expected_checksum)
                    or actual_checksum.lower() != expected_checksum.lower()
                ):
                    return jsonify({
                        "error": "Backup checksum verification failed. Restore cancelled."
                    }), 400

            # Older backups without a manifest continue through SQLite integrity checks.
            # Verify the selected backup before changing anything.
            with sqlite3.connect(
                f"file:{backup_path}?mode=ro", uri=True, timeout=10
            ) as check_conn:
                integrity = check_conn.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0]

                if integrity != "ok":
                    return jsonify({"error": "Backup database failed integrity check"}), 400

                tables = {
                    row[0] for row in check_conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }

                if "telemetry" not in tables:
                    return jsonify({"error": "Backup does not contain telemetry data"}), 400

                restored_record_count = check_conn.execute(
                    "SELECT COUNT(*) FROM telemetry"
                ).fetchone()[0]

            # Preserve the current database before restoring.
            BACKUP_DIR.mkdir(exist_ok=True)
            safety_name = datetime.now().strftime(
                "sensor_history_before_restore_%Y%m%d_%H%M%S_%f.db"
            )
            safety_path = BACKUP_DIR / safety_name

            with sqlite3.connect(DB_PATH, timeout=10) as current:
                with sqlite3.connect(safety_path) as safety:
                    current.backup(safety)

            # Restore using SQLite's backup API.
            with sqlite3.connect(
                f"file:{backup_path}?mode=ro", uri=True, timeout=10
            ) as source:
                with sqlite3.connect(DB_PATH, timeout=10) as destination:
                    source.backup(destination)

        notify_user(
            "Database Restore Successful",
            f"Restored {filename} with {restored_record_count} telemetry records."
        )

        app.logger.info(
            "Database restored successfully from %s (%s records).",
            filename,
            restored_record_count
        )
        record_backup_audit(
            "restore",
            "success",
            filename,
            {
                "telemetry_records": restored_record_count,
                "safety_backup": safety_name
            }
        )

        return jsonify({
            "success": True,
            "message": "Database restored successfully.",
            "restored_from": filename,
            "restored_telemetry_records": restored_record_count,
            "safety_backup": safety_name
        })

    except (OSError, sqlite3.Error):
        app.logger.exception("Database restore failed")
        record_backup_audit(
            "restore",
            "failed",
            filename,
            {"error": "Database restore failed"}
        )
        notify_user(
            "DATABASE RESTORE FAILURE",
            "Database restore failed. Check the Flask server log."
        )
        return jsonify({"error": "Database restore failed. Check server logs."}), 500




# ---------- Database Backup Delete API ----------

@app.route("/api/backups/delete", methods=["POST"])
def delete_database_backup():
    data = request.get_json(silent=True) or {}
    filename = data.get("filename", "")

    if (
        not isinstance(filename, str)
        or not filename.startswith("sensor_history_")
        or not filename.endswith(".db")
        or Path(filename).name != filename
        or "/" in filename
        or "\\" in filename
    ):
        return jsonify({"error": "Invalid backup filename"}), 400

    backup_path = BACKUP_DIR / filename

    try:
        with telemetry_lock:
            if backup_path.is_symlink():
                return jsonify({"error": "Symbolic links cannot be deleted"}), 400

            if not backup_path.is_file():
                return jsonify({"error": "Backup file not found"}), 404

            if backup_path.resolve() == DB_PATH.resolve():
                return jsonify({"error": "Active database cannot be deleted"}), 400

            backup_files = [
                item for item in BACKUP_DIR.glob("sensor_history_*.db")
                if item.is_file() and not item.is_symlink()
            ]

            if len(backup_files) < 2:
                return jsonify({
                    "error": "At least one backup must be retained"
                }), 400

            newest_backup = max(
                backup_files,
                key=lambda item: item.stat().st_mtime
            )

            if backup_path == newest_backup:
                return jsonify({
                    "error": "The newest backup is protected"
                }), 400

            healthy_remaining = []

            for item in backup_files:
                if item == backup_path:
                    continue

                info = inspect_backup_database(item)

                if info["integrity"] != "ok":
                    continue

                manifest = BACKUP_DIR / (item.name + ".sha256")

                if manifest.is_file():
                    expected = manifest.read_text(
                        encoding="utf-8"
                    ).strip()

                    actual = calculate_sha256(item)

                    if expected.lower() != actual.lower():
                        continue

                healthy_remaining.append(item)

            if not healthy_remaining:
                return jsonify({
                    "error": "Cannot delete this backup. No other verified or healthy backup would remain."
                }), 400

            backup_path.unlink()

            checksum_path = BACKUP_DIR / (filename + ".sha256")

            if checksum_path.is_file() or checksum_path.is_symlink():
                checksum_path.unlink()

        return jsonify({
            "success": True,
            "filename": filename,
            "message": "Backup deleted successfully"
        })

    except (OSError, sqlite3.Error):
        app.logger.exception("Database backup deletion failed")
        return jsonify({
            "error": "Could not delete backup. Check server logs."
        }), 500


# ---------- Database Backup Download API ----------

@app.route("/api/backups/download/<filename>", methods=["GET"])
def download_database_backup(filename):
    # Accept only backup filenames, never arbitrary paths.
    if (
        not isinstance(filename, str)
        or not filename.startswith("sensor_history_")
        or not filename.endswith(".db")
        or Path(filename).name != filename
        or "/" in filename
        or "\\" in filename
    ):
        return jsonify({"error": "Invalid backup filename"}), 400

    backup_path = BACKUP_DIR / filename

    if not backup_path.is_file():
        return jsonify({"error": "Backup file not found"}), 404

    return send_file(
        backup_path,
        as_attachment=True,
        download_name=filename,
        mimetype="application/octet-stream"
    )


# ---------- Backup Recovery Audit API ----------

@app.route("/api/backups/audit", methods=["GET"])
def get_backup_audit():
    try:
        with audit_lock:
            if AUDIT_LOG_PATH.exists():
                history = json.loads(
                    AUDIT_LOG_PATH.read_text(encoding="utf-8")
                )
                if not isinstance(history, list):
                    history = []
            else:
                history = []

        restores = [
            item for item in history
            if item.get("event") == "restore"
        ]

        return jsonify({
            "total_events": len(history),
            "restore_success_count": sum(
                item.get("status") == "success" for item in restores
            ),
            "restore_failure_count": sum(
                item.get("status") == "failed" for item in restores
            ),
            "latest_restore": restores[-1] if restores else None,
            "restore_history": list(reversed(restores)),
            "all_events": list(reversed(history))
        })

    except (OSError, json.JSONDecodeError):
        app.logger.exception("Could not read backup audit history")
        return jsonify({
            "error": "Could not read backup audit history"
        }), 500


if __name__ == "__main__":
    silent_monitor_thread = threading.Thread(
        target=_silent_device_monitor,
        daemon=True
    )
    silent_monitor_thread.start()

    receiver_thread = threading.Thread(
        target=receive_telemetry,
        daemon=True
    )
    receiver_thread.start()

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False,
        use_reloader=False
    )
