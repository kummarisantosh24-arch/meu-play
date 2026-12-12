from contextlib import closing
import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(
    os.environ.get("MEUTUBE_DATA_DIR", str(BASE_DIR))
).expanduser().resolve()
DB_PATH = DATA_DIR / "videos.db"
BACKUP_DB_PATH = DATA_DIR / "videos_backup.db"


def generate_backup():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Main database not found: {DB_PATH}")

    with closing(sqlite3.connect(DB_PATH)) as source:
        with closing(sqlite3.connect(BACKUP_DB_PATH)) as backup:
            source.backup(backup)
            backup.commit()

    with closing(sqlite3.connect(BACKUP_DB_PATH)) as check:
        result = check.execute("PRAGMA integrity_check").fetchone()[0]

    if result != "ok":
        raise RuntimeError(f"Backup integrity check failed: {result}")

    return str(BACKUP_DB_PATH)