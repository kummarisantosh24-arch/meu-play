from contextlib import closing
import os
import shutil
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(
    os.environ.get("MEUTUBE_DATA_DIR", str(BASE_DIR))
).expanduser().resolve()
PRIMARY_DB = DATA_DIR / "videos.db"
BACKUP_DB = DATA_DIR / "videos_backup.db"
RECOVERED_DB = DATA_DIR / "videos_recovered.db"
CORRUPT_DB = DATA_DIR / "videos.db.corrupt"


def _db_integrity_ok(path: Path) -> bool:
    if not path or not path.exists():
        return False

    try:
        with closing(
            sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        ) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()
            return bool(integrity) and integrity[0] == "ok"
    except (sqlite3.DatabaseError, OSError):
        return False


def _restore_database_from_backup() -> str:
    for candidate in (BACKUP_DB, RECOVERED_DB):
        if _db_integrity_ok(candidate):
            shutil.copy2(candidate, PRIMARY_DB)
            if _db_integrity_ok(PRIMARY_DB):
                return str(PRIMARY_DB)

    raise sqlite3.DatabaseError(
        "No valid database backup was available to restore videos.db."
    )


def ensure_database_ready() -> str:
    if _db_integrity_ok(PRIMARY_DB):
        return str(PRIMARY_DB)

    if PRIMARY_DB.exists() and CORRUPT_DB.exists():
        try:
            CORRUPT_DB.unlink()
        except OSError:
            pass

    return _restore_database_from_backup()

# Database location
BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "meu_tube.db"


def get_db_connection():
    conn = sqlite3.connect(str(DATABASE))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    conn = get_db_connection()

    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS videos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        filename TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS likes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        video_id INTEGER NOT NULL,
        UNIQUE(user_id, video_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (video_id) REFERENCES videos(id)
    );

    CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        video_id INTEGER NOT NULL,
        comment TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (video_id) REFERENCES videos(id)
    );

    CREATE TABLE IF NOT EXISTS subscriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subscriber_id INTEGER NOT NULL,
        creator_id INTEGER NOT NULL,
        UNIQUE(subscriber_id, creator_id),
        FOREIGN KEY (subscriber_id) REFERENCES users(id),
        FOREIGN KEY (creator_id) REFERENCES users(id)
    );
    """)

    conn.commit()
    conn.close()


if __name__ == "__main__":
    create_tables()
    print("Meu Tube database created successfully!")
    print("Database location:", DATABASE)