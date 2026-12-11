import hashlib
import sqlite3
from pathlib import Path
from datetime import datetime
import re
import subprocess
import logging

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "sensor_history.db"
BACKUP_DIR = BASE_DIR / "backups"

KEEP_BACKUPS = 10
BACKUP_PATTERN = re.compile(r"sensor_history_\d{8}_\d{6}\.db$")

def calculate_sha256(file_path):
    digest = hashlib.sha256()

    with file_path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def inspect_backup(file_path):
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

            if integrity != "ok" or "telemetry" not in tables:
                return False

            return True

    except sqlite3.Error:
        return False


def cleanup_old_backups():
    backups = sorted(
        [
            file for file in BACKUP_DIR.glob("sensor_history_*.db")
            if BACKUP_PATTERN.fullmatch(file.name)
            and file.is_file()
            and not file.is_symlink()
            and inspect_backup(file)
        ],
        key=lambda file: file.stat().st_mtime,
        reverse=True
    )

    protected = backups[:KEEP_BACKUPS]
    removable = backups[KEEP_BACKUPS:]

    deleted = 0

    for file in removable:
        manifest = BACKUP_DIR / (file.name + ".sha256")

        # Never delete a backup if its existing checksum does not match.
        if manifest.is_file():
            expected = manifest.read_text(encoding="utf-8").strip()
            actual = calculate_sha256(file)

            if expected.lower() != actual.lower():
                print("Keeping backup with checksum mismatch:", file.name)
                continue

        file.unlink()

        if manifest.is_file():
            manifest.unlink()

        deleted += 1
        print("Removed old backup:", file.name)

    print("Protected healthy backups:", len(protected))
    print("Old backups removed:", deleted)


def create_backup():
    BACKUP_DIR.mkdir(exist_ok=True)

    if not DB_PATH.is_file():
        raise FileNotFoundError("Active database not found.")

    filename = datetime.now().strftime(
        "sensor_history_%Y%m%d_%H%M%S.db"
    )
    backup_path = BACKUP_DIR / filename

    if backup_path.exists():
        raise FileExistsError(
            f"Backup already exists: {filename}"
        )

    with sqlite3.connect(DB_PATH, timeout=30) as source:
        with sqlite3.connect(backup_path, timeout=30) as destination:
            source.backup(destination)

    if not inspect_backup(backup_path):
        backup_path.unlink(missing_ok=True)
        raise RuntimeError("New backup failed integrity validation.")

    checksum = calculate_sha256(backup_path)
    manifest_path = BACKUP_DIR / (filename + ".sha256")
    manifest_path.write_text(checksum + "\n", encoding="utf-8")

    print("Daily backup successful:", filename)
    print("SHA-256:", checksum)

    cleanup_old_backups()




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
        logging.exception("macOS notification failed")


def setup_logging():
    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(exist_ok=True)

    logging.basicConfig(
        filename=log_dir / "daily_backup.log",
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s"
    )


if __name__ == "__main__":
    setup_logging()

    try:
        create_backup()
        logging.info("Daily backup completed successfully.")
        notify_user(
            "Azure IoT Dashboard",
            "Daily database backup completed successfully."
        )

    except Exception as error:
        logging.exception("Daily backup failed.")
        notify_user(
            "BACKUP FAILURE - Azure IoT",
            str(error)
        )
        raise
