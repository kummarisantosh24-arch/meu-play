import os
import shutil
import subprocess
import uuid
import flask
import database
import base64
import hashlib
import hmac
import json
import logging
import math
import platform
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
import video_moderation
from contextlib import closing, contextmanager
from flask import render_template
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from urllib.parse import urlsplit
from security import hash_password, verify_password
from generate_backup import generate_backup
from flask import request, render_template_string
from flask_migrate import Migrate
from flask import Flask, render_template, render_template_string, request, send_from_directory
from google.cloud import storage
from google.oauth2 import service_account
from werkzeug.utils import secure_filename
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash
)

def get_gcs_client():
    credentials_json = os.environ.get(
        "GOOGLE_APPLICATION_CREDENTIALS_JSON"
    )

    if not credentials_json:
        raise RuntimeError("Google Cloud credentials missing")

    info = json.loads(credentials_json)

    credentials = service_account.Credentials.from_service_account_info(
        info
    )

    return storage.Client(
        project=info["project_id"],
        credentials=credentials
    )


def upload_to_google_cloud(video):
    client = get_gcs_client()

    bucket_name = os.environ["MEUTUBE_VIDEO_BUCKET"]
    bucket = client.bucket(bucket_name)

    filename = secure_filename(video.filename)
    blob_name = f"videos/{uuid.uuid4().hex}_{filename}"

    blob = bucket.blob(blob_name)

    blob.upload_from_file(
        video.stream,
        content_type=video.mimetype
    )

    return blob_name

# Get the project folder
BASE_DIR = Path(__file__).resolve().parent

# Main database file
DB_PATH = BASE_DIR / "videos.db"

# Backup database file
BACKUP_DB_PATH = BASE_DIR / "videos_backup.db"

# Recovered database file
RECOVERED_DB_PATH = BASE_DIR / "videos_recovered.db"

import ai_assistant

LOGGER = logging.getLogger(__name__)
PREMIUM_PLANS = {
    "monthly": {
        "name": "Monthly",
        "amount_paise": 4900,
        "duration_days": 30,
    },
    "two_months": {
        "name": "Two Months",
        "amount_paise": 9900,
        "duration_days": 60,
    },
    "three_months": {
        "name": "Three Months",
        "amount_paise": 10100,
        "duration_days": 90,
    },
}
RAZORPAY_API_BASE = "https://api.razorpay.com/v1"


def _transcript_sentences(transcript):
    """Split transcript text into usable sentences for local assistance."""
    text = re.sub(r"\s+", " ", str(transcript or "")).strip()
    if not text:
        return []
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]


def _generate_transcript_summary(transcript):
    """Create a concise extractive summary without requiring an API key."""
    sentences = _transcript_sentences(transcript)
    if not sentences:
        return "Please provide a video transcript."
    if len(sentences) <= 3:
        summary = " ".join(sentences)
        summary_words = summary.split()
        if len(summary_words) > 80:
            return " ".join(summary_words[:80]) + "..."
        return summary

    words = re.findall(r"[\w']+", " ".join(sentences).lower())
    stop_words = {
        "a", "an", "and", "are", "as", "at", "be", "but", "by", "for",
        "from", "had", "has", "have", "he", "her", "his", "i", "in",
        "is", "it", "its", "of", "on", "or", "our", "she", "that",
        "the", "their", "them", "there", "they", "this", "to", "was",
        "we", "were", "what", "when", "where", "which", "who", "will",
        "with", "you", "your",
    }
    frequencies = {}
    for word in words:
        if word not in stop_words and len(word) > 2:
            frequencies[word] = frequencies.get(word, 0) + 1

    ranked = []
    for index, sentence in enumerate(sentences):
        terms = re.findall(r"[\w']+", sentence.lower())
        score = sum(frequencies.get(word, 0) for word in terms)
        ranked.append((score / max(len(terms), 1), index, sentence))
    chosen = sorted(ranked, key=lambda item: (-item[0], item[1]))[:5]
    summary = " ".join(
        item[2] for item in sorted(chosen, key=lambda item: item[1])
    )
    summary_words = summary.split()
    if len(summary_words) > 80:
        return " ".join(summary_words[:80]) + "..."
    return summary


def _explain_from_transcript(transcript, question):
    """Answer using the most relevant transcript sentences and no outside claims."""
    sentences = _transcript_sentences(transcript)
    question = str(question or "").strip()
    if not question:
        return "Please enter your question."
    if not sentences:
        return "Please provide a transcript so I can answer from the video."

    stop_words = {
        "a", "an", "and", "are", "do", "does", "for", "how", "i", "in",
        "is", "it", "of", "on", "or", "the", "to", "was", "what",
        "when", "where", "which", "who", "why", "with",
    }
    keywords = {
        word for word in re.findall(r"[\w']+", question.lower())
        if len(word) > 2 and word not in stop_words
    }
    scored = []
    for index, sentence in enumerate(sentences):
        terms = set(re.findall(r"[\w']+", sentence.lower()))
        overlap = len(keywords & terms)
        if overlap:
            scored.append((overlap, index, sentence))
    if not scored:
        return "I couldn't find that information in the provided transcript."

    best_score = max(item[0] for item in scored)
    relevant = [item[2] for item in scored if item[0] == best_score][:3]
    return "Based on the transcript: " + " ".join(relevant)


# Provide the functions consumed by the AI Assistant route using a local,
# extractive implementation, so the feature works without an external service.
ai_assistant.generate_summary = _generate_transcript_summary
ai_assistant.explain_video = _explain_from_transcript



def get_secret_key():
    """Return a persistent, securely generated Flask secret key."""
    configured_key = os.environ.get("MEUTUBE_SECRET_KEY")
    if configured_key:
        return configured_key

    key_file = BASE_DIR / ".meuplay_secret_key"
    try:
        stored_key = key_file.read_text(encoding="utf-8").strip()
        if stored_key:
            return stored_key

        generated_key = secrets.token_hex(32)
        key_file.write_text(generated_key, encoding="utf-8")
        return generated_key
    except OSError:
        # Fall back to a process-local key when the app directory is read-only.
        return getattr(app, "_meutube_secret_key", None) or app.config.setdefault(
            "_MEUTUBE_SECRET_KEY", secrets.token_hex(32)
        )


app = Flask("Meu Play")
CANONICAL_BASE_URL = "https://meu-tube.onrender.com"


@app.context_processor
def inject_public_seo_config():
    verification = os.environ.get("GOOGLE_SITE_VERIFICATION", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", verification or ""):
        verification = ""
    return {
        "google_site_verification": verification,
        "canonical_base_url": CANONICAL_BASE_URL,
    }


@app.after_request
def add_private_page_robots_header(response):
    path = flask.request.path.lower()
    private_prefixes = (
        "/profile",
        "/settings",
        "/watch-later",
        "/downloads",
        "/upload",
        "/create",
        "/create-video",
        "/creator-studio",
        "/api/studio",
        "/api/videos",
        "/moderation",
        "/moderation-status",
        "/premium",
        "/meu-tube-premium",
        "/ad-review",
        "/wallet",
        "/earnings",
        "/transactions",
        "/payments",
        "/withdrawal",
        "/accept-terms",
        "/login",
        "/register",
        "/logout",
        "/ai-assistant",
        "/test-ai",
        "/database",
        "/security",
        "/recover_db",
        "/recovered-database",
        "/check_database",
        "/check_recovered_db",
        "/test-db",
        "/videos_storage",
        "/videos_backup",
        "/generate_backup",
    )
    if path.startswith(private_prefixes) or path.startswith("/api/"):
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response

# ==========================================
# PERMANENT STORAGE CONFIGURATION
# ==========================================
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables from .env
BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env", override=True)

# Existing Meu Play application uses SQLite through database.py.
# SQLAlchemy initialization is not used by the current SQLite routes.

app.config["PREMIUM_TEST_MODE"] = (
    os.environ.get("MEUTUBE_RAZORPAY_TEST_MODE", "1").strip().lower()
    not in {"0", "false", "no"}
)

# Your existing Flask routes are above


@app.route("/robots.txt")
def robots_txt():
    content = (
        "User-agent: *\n"
        "Allow: /\n"
        "Allow: /uploads/\n"
        "Disallow: /login\n"
        "Disallow: /register\n"
        "Disallow: /logout\n"
        "Disallow: /profile\n"
        "Disallow: /settings\n"
        "Disallow: /watch-later\n"
        "Disallow: /downloads\n"
        "Disallow: /upload\n"
        "Disallow: /create\n"
        "Disallow: /create-video\n"
        "Disallow: /creator-studio\n"
        "Disallow: /api/\n"
        "Disallow: /moderation/\n"
        "Disallow: /moderation-status/\n"
        "Disallow: /premium\n"
        "Disallow: /ad-review\n"
        "Disallow: /wallet\n"
        "Disallow: /earnings\n"
        "Disallow: /transactions\n"
        "Disallow: /payments\n"
        "Disallow: /withdrawal\n"
        "Disallow: /accept-terms\n"
        "Disallow: /ai-assistant\n"
        "Disallow: /test-ai\n"
        "Disallow: /database\n"
        "Disallow: /security\n"
        "Disallow: /recover_db\n"
        "Disallow: /recovered-database\n"
        "Disallow: /check_database\n"
        "Disallow: /check_recovered_db\n"
        "Disallow: /test-db\n"
        "Disallow: /videos_storage\n"
        "Disallow: /videos_backup\n"
        "Disallow: /generate_backup\n"
        "\n"
        "Sitemap: https://meu-tube.onrender.com/sitemap.xml\n"
    )
    return flask.Response(content, mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_xml():
    entries = [
        {
            "loc": f"{CANONICAL_BASE_URL}/",
            "lastmod": None,
            "changefreq": "daily",
            "priority": "1.0",
        },
        {
            "loc": f"{CANONICAL_BASE_URL}/mini-videos",
            "lastmod": None,
            "changefreq": "daily",
            "priority": "0.7",
        },
        {
            "loc": f"{CANONICAL_BASE_URL}/community-guidelines",
            "lastmod": None,
            "changefreq": "monthly",
            "priority": "0.5",
        },
        {
            "loc": f"{CANONICAL_BASE_URL}/privacy-policy",
            "lastmod": None,
            "changefreq": "monthly",
            "priority": "0.5",
        },
        {
            "loc": f"{CANONICAL_BASE_URL}/terms-and-conditions",
            "lastmod": None,
            "changefreq": "monthly",
            "priority": "0.5",
        },
    ]

    with get_db() as db:
        videos = db.execute(
            """
            SELECT id, created_at
            FROM videos
            ORDER BY id DESC
            LIMIT 5000
            """
        ).fetchall()

    for video in videos:
        lastmod = None
        created_at = str(video["created_at"] or "").strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}", created_at):
            lastmod = created_at[:10]
        entries.append(
            {
                "loc": f"{CANONICAL_BASE_URL}/watch/{video['id']}",
                "lastmod": lastmod,
                "changefreq": "weekly",
                "priority": "0.8",
            }
        )

    xml = flask.render_template("sitemap.xml", entries=entries)
    return flask.Response(xml, mimetype="application/xml")


@app.route('/test-route')
def test_route():
    return "Flask route is working!"

import datetime

import sqlite3
from pathlib import Path

# Project folder
BASE_DIR = Path(__file__).resolve().parent

# ==================================
# MEU PLAY WALLET AND EARNINGS
# DEMONSTRATION MODE ONLY
# ==================================

@app.route('/wallet')
def wallet():
    if not flask.session.get("user_id"):
        return flask.redirect(flask.url_for("login"))
    return render_template(
        'wallet.html',
        available=0,
        pending=0,
        total=0
    )

@app.route('/earnings')
def earnings():
    if not flask.session.get("user_id"):
        return flask.redirect(flask.url_for("login"))
    return render_template(
        'earning.html',
        video_earnings=0,
        premium_earnings=0,
        ad_earnings=0
    )


@app.route('/transactions')
def transactions():
    if not flask.session.get("user_id"):
        return flask.redirect(flask.url_for("login"))
    demo_transactions = []

    return render_template(
        'transactions.html',
        transactions=demo_transactions
    )


@app.route('/payments')
def payments():
    return render_template('payment.html')


@app.route('/withdrawal')
def withdrawal():
    if not flask.session.get("user_id"):
        return flask.redirect(flask.url_for("login"))
    return render_template(
        'withdrawl.html',
        available=0
    )

@app.route("/recovered-database")
def inspect_recovered_database():
    if not RECOVERED_DB_PATH.is_file():
        return "videos_recovered.db not found.", 404

    try:
        with closing(sqlite3.connect(
            RECOVERED_DB_PATH.as_uri() + "?mode=ro",
            uri=True
        )) as connection:
            integrity = connection.execute(
                "PRAGMA integrity_check"
            ).fetchall()

            tables = connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' ORDER BY name"
            ).fetchall()

        return render_template_string(
            """
            <h1>Meu Play Recovered Database</h1>
            <h3>Integrity check</h3>
            <pre>{{ integrity }}</pre>
            <h3>Tables</h3>
            <pre>{{ tables }}</pre>
            <a href="/">Return to Home</a>
            """,
            integrity=integrity,
            tables=tables
        )

    except sqlite3.Error as error:
        return f"Database inspection error: {error}", 500
    
from generate_backup import generate_backup

@app.route("/generate_backup", methods=["GET", "POST"])
def generate_backup_page():
    if not _is_ad_reviewer():
        return "Backup administrator access required.", 403

    if request.method == "POST":
        if not _valid_csrf_token():
            return "Invalid form token. Reload the page and try again.", 400
        try:
            backup_path = generate_backup()
            return flask.render_template_string("""
                <h2>Backup created successfully!</h2>
                <p>Backup saved as {{ backup_name }}.</p>
                <a href="/">Return to Home</a>
            """, backup_name=Path(backup_path).name)
        except Exception:
            app.logger.exception("Backup failed")
            return f"""
                <h2>Backup failed</h2>
                <p>The backup could not be created. Check the server logs.</p>
                <a href="/">Return to Home</a>
            """, 500

    return flask.render_template_string("""
        <h2>Meu Play Database Backup</h2>
        <p>Create a backup of your videos.db database.</p>
        <form method="post">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
            <button type="submit">Create Database Backup</button>
        </form>
        <a href="/">Return to Home</a>
    """, csrf_token=_csrf_token())

@app.route("/test-db")
def test_db():
    try:
        conn = database.get_db_connection()

        tables = conn.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
        """).fetchall()

        conn.close()

        return {
            "status": "success",
            "tables": [row["name"] for row in tables]
        }

    except Exception as e:
        return {"status": "error", "message": str(e)}, 500

app.config.update(
    SECRET_KEY= get_secret_key(),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("MEUTUBE_HTTPS") == "1",
   PERMANENT_SESSION_LIFETIME=datetime.timedelta(days=30),
    MAX_CONTENT_LENGTH=5 * 1024 * 1024 * 1024,
)

# Bump this when a material policy change requires existing accounts to consent again.
POLICY_VERSION = "2026-11-03"

@app.route("/security")
def security_page():
    return """
    <h1>Meu Play Security</h1>
    <p>Your security module is connected.</p>
    """

@app.route("/database")
def database_page():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Meu Play Database</title>
    </head>
    <body>
        <h1>Meu Play Database</h1>
        <p>Your database page is connected.</p>
        <a href="/homepage">Back to Homepage</a>
    </body>
    </html>
    """

@app.route("/recover_db")
def recover_db_page():
    return """
    <!DOCTYPE html>
    <html>
    <head><title>Meu Play Database Recovery</title></head>
    <body>
        <h1>Meu Play Database Recovery</h1>
        <p>Recovery page is connected.</p>
        <a href="/database">Back to Database</a>
    </body>
    </html>
    """

@app.route("/videos_storage")
def videos_storage_page():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Meu Play Video Storage</title>
    </head>
    <body>
        <h1>Meu Play Video Storage</h1>
        <p>Video storage page is connected.</p>
        <a href="/homepage">Back to Homepage</a>
    </body>
    </html>
    """
@app.route("/videos_backup")
def videos_backup_page():
    import sqlite3
    from pathlib import Path
    from flask import render_template_string

    db_path = BACKUP_DB_PATH

    if not db_path.exists():
        return "videos_backup.db was not found.", 404

    conn = sqlite3.connect(
        f"file:{db_path.as_posix()}?mode=ro",
        uri=True
    )

    try:
        tables = conn.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            ORDER BY name
        """).fetchall()
    finally:
        conn.close()

    return render_template_string("""
        <h1>Meu Play - Database Backup</h1>
        <p>Database: videos_backup.db</p>
        <h2>Tables</h2>
        <ul>
        {% for table in tables %}
            <li>{{ table[0] }}</li>
        {% else %}
            <li>No tables found.</li>
        {% endfor %}
        </ul>
        <a href="/homepage">Back to Homepage</a>
    """, tables=tables)

@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(*), microphone=(*), geolocation=(*)"
    )
    return response

import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "videos.db"

# Dynamically gets the absolute directory where app.py is located
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
db_path = os.path.join(BASE_DIR, "videos.db")


def get_db_connection() -> sqlite3.Connection:
    repair_path = database.ensure_database_ready()
    conn = sqlite3.connect(repair_path)
    conn.row_factory = sqlite3.Row
    return conn


# Keep the database module API used by the routes.
database.get_db_connection = get_db_connection

# Your existing Meu Play routes continue below

class FlashMessages:
    """Session-backed flash messages shared with Flask's flash helpers."""

    @staticmethod
    def __call__(message, category="message"):
        """Add a flash message, ignoring empty values."""
        text = str(message).strip()
        if not text:
            return False

        category = str(category or "message").strip() or "message"
        flask.flash(text, category)
        return True

    @staticmethod
    def get(category=None, with_categories=False):
        """Pop and return messages for the current request's session."""
        messages = flask.get_flashed_messages(
            with_categories=with_categories
        )
        if category is None:
            return messages

        if with_categories:
            return [message for item_category, message in messages
                    if item_category == category]
        return messages

    @staticmethod
    def get_all(with_categories=False):
        """Pop and return all pending messages."""
        return flask.get_flashed_messages(with_categories=with_categories)

    @staticmethod
    def clear():
        """Remove all pending messages without exposing them."""
        flask.session.pop("_flashes", None)


flash = FlashMessages()


def secure_filename(filename):
    """Return a filesystem-safe version of an uploaded filename."""
    filename = unicodedata.normalize("NFKD", str(filename or ""))
    filename = filename.encode("ascii", "ignore").decode("ascii")
    filename = re.sub(r"[^A-Za-z0-9._-]+", "_", filename).strip("._")
    filename = re.sub(r"\.{2,}", ".", filename)
    return filename or "unnamed"

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(
    os.environ.get("MEUTUBE_DATA_DIR", str(BASE_DIR))
).expanduser().resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)

UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "videos.db"
BACKUP_DB_PATH = DATA_DIR / "videos_backup.db"
RECOVERED_DB_PATH = DATA_DIR / "videos_recovered.db"
UPLOAD_FOLDER = str(UPLOAD_DIR)
VIDEO_DB = str(DB_PATH)

database.PRIMARY_DB = DB_PATH
database.BACKUP_DB = BACKUP_DB_PATH
database.RECOVERED_DB = RECOVERED_DB_PATH
database.CORRUPT_DB = DATA_DIR / "videos.db.corrupt"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {"mp4", "webm", "ogg", "mov", "avi", "mkv", "flv", "wmv", "3gp", "m4v", "mpeg", "mpg", "ts"}
ALLOWED_VIDEO_EXTENSIONS = {f".{extension}" for extension in ALLOWED_EXTENSIONS}
MAX_VIDEO_BATCH_SIZE = 10
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024 * 1024  # 5 GB
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    if (
        DB_PATH.exists()
        or BACKUP_DB_PATH.exists()
        or RECOVERED_DB_PATH.exists()
    ):
        database.ensure_database_ready()

    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS user_preferences (
                user_id INTEGER PRIMARY KEY,
                theme TEXT NOT NULL DEFAULT 'system'
                    CHECK (theme IN ('system', 'light', 'dark')),
                save_history INTEGER NOT NULL DEFAULT 1
                    CHECK (save_history IN (0, 1)),
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS videos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                filename TEXT NOT NULL UNIQUE,
                thumbnail TEXT,
                category TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE SET NULL
            )
        """)
        video_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(videos)")
        }
        if "thumbnail" not in video_columns:
            db.execute("ALTER TABLE videos ADD COLUMN thumbnail TEXT")
        if "category" not in video_columns:
            db.execute(
                "ALTER TABLE videos ADD COLUMN category TEXT NOT NULL DEFAULT ''"
            )
        db.execute("""
            CREATE TABLE IF NOT EXISTS user_videos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                title TEXT NOT NULL,
                description TEXT,
                category TEXT NOT NULL,
                filename TEXT NOT NULL,
                thumbnail TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE SET NULL
            )
        """)
        user_video_columns = {
            row["name"]
            for row in db.execute("PRAGMA table_info(user_videos)")
        }
        if "user_id" not in user_video_columns:
            db.execute("""
                ALTER TABLE user_videos
                ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE SET NULL
            """)
            user_video_columns.add("user_id")
        if {"user_id", "title", "filename"}.issubset(user_video_columns):
            legacy_description = (
                "COALESCE(user_videos.description, '')"
                if "description" in user_video_columns else "''"
            )
            legacy_thumbnail = (
                "user_videos.thumbnail"
                if "thumbnail" in user_video_columns else "NULL"
            )
            legacy_category = (
                "COALESCE(user_videos.category, '')"
                if "category" in user_video_columns else "''"
            )
            legacy_created_at = (
                "COALESCE(user_videos.created_at, CURRENT_TIMESTAMP)"
                if "created_at" in user_video_columns else "CURRENT_TIMESTAMP"
            )
            db.execute(f"""
                INSERT OR IGNORE INTO videos
                    (user_id, title, description, filename, thumbnail,
                     category, created_at)
                SELECT user_videos.user_id, user_videos.title,
                       {legacy_description}, user_videos.filename,
                       {legacy_thumbnail}, {legacy_category},
                       {legacy_created_at}
                FROM user_videos
                WHERE NOT EXISTS (
                    SELECT 1 FROM videos
                    WHERE videos.filename = user_videos.filename
                )
            """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS channel_moderation (
                user_id INTEGER PRIMARY KEY,
                strike_count INTEGER NOT NULL DEFAULT 0,
                blocked_at TEXT,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS video_moderation_jobs (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT '',
                destination TEXT NOT NULL,
                filename TEXT NOT NULL,
                thumbnail TEXT,
                staged_object TEXT NOT NULL,
                operation_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                staged_deleted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_moderation_jobs_pending
            ON video_moderation_jobs(status, created_at)
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS ad_campaigns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                campaign_name TEXT NOT NULL,
                advertiser_name TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                destination_url TEXT NOT NULL,
                contact_email TEXT NOT NULL,
                currency TEXT NOT NULL,
                amount_minor INTEGER NOT NULL,
                payment_status TEXT NOT NULL DEFAULT 'unpaid',
                payment_reference TEXT,
                status TEXT NOT NULL DEFAULT 'pending_review',
                desired_start_date TEXT,
                desired_end_date TEXT,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TIMESTAMP,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_ad_campaigns_status
            ON ad_campaigns(status, payment_status, created_at)
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS video_likes (
                video_id INTEGER NOT NULL,
                viewer_id TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (video_id, viewer_id),
                FOREIGN KEY (video_id)
                    REFERENCES videos(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS video_saves (
                video_id INTEGER NOT NULL,
                viewer_id TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (video_id, viewer_id),
                FOREIGN KEY (video_id)
                    REFERENCES videos(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS video_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id INTEGER NOT NULL,
                viewer_id TEXT NOT NULL,
                reason TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (video_id)
                    REFERENCES videos(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS video_views (
                video_id INTEGER NOT NULL,
                viewer_id TEXT NOT NULL,
                viewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                position_seconds REAL NOT NULL DEFAULT 0,
                duration_seconds REAL NOT NULL DEFAULT 0,
                completed INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (video_id, viewer_id),
                FOREIGN KEY (video_id)
                    REFERENCES videos(id)
                    ON DELETE CASCADE
            )
        """)
        video_view_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(video_views)")
        }
        for column, definition in (
            ("position_seconds", "REAL NOT NULL DEFAULT 0"),
            ("duration_seconds", "REAL NOT NULL DEFAULT 0"),
            ("completed", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if column not in video_view_columns:
                db.execute(
                    f"ALTER TABLE video_views ADD COLUMN {column} {definition}"
                )
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_video_views_viewer_recent
            ON video_views(viewer_id, viewed_at DESC)
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS video_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id INTEGER NOT NULL,
                viewer_id TEXT NOT NULL,
                display_name TEXT NOT NULL,
                comment TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (video_id)
                    REFERENCES videos(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS mini_video_metadata (
                video_id INTEGER PRIMARY KEY,
                song_name TEXT NOT NULL DEFAULT '',
                hashtags TEXT NOT NULL DEFAULT '',
                FOREIGN KEY (video_id)
                    REFERENCES videos(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS terms_acceptances (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                policy_version TEXT NOT NULL,
                accepted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, policy_version),
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS creator_projects (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                state_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_creator_projects_owner
            ON creator_projects(user_id, updated_at DESC)
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS creator_assets (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                project_id TEXT,
                filename TEXT NOT NULL UNIQUE,
                original_name TEXT NOT NULL,
                media_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE,
                FOREIGN KEY (project_id)
                    REFERENCES creator_projects(id)
                    ON DELETE SET NULL
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_creator_assets_owner
            ON creator_assets(user_id, project_id)
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS premium_orders (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                plan_id TEXT NOT NULL,
                amount_paise INTEGER NOT NULL,
                duration_days INTEGER NOT NULL,
                razorpay_order_id TEXT UNIQUE,
                payment_id TEXT UNIQUE,
                status TEXT NOT NULL DEFAULT 'creating',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_premium_orders_user
            ON premium_orders(user_id, created_at DESC)
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS premium_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                order_id TEXT NOT NULL UNIQUE,
                razorpay_order_id TEXT NOT NULL UNIQUE,
                payment_id TEXT NOT NULL UNIQUE,
                plan_id TEXT NOT NULL,
                amount_paise INTEGER NOT NULL,
                purchased_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE,
                FOREIGN KEY (order_id)
                    REFERENCES premium_orders(id)
                    ON DELETE CASCADE
            )
        """)
        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_premium_payments_user_expiry
            ON premium_payments(user_id, expires_at DESC)
        """)


init_db()


def _utc_now():
    return datetime.datetime.now(datetime.timezone.utc)


def _parse_utc_datetime(value):
    parsed = datetime.datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed.astimezone(datetime.timezone.utc)


def _premium_status(user_id, db=None):
    if user_id is None:
        return {"active": False, "expires_at": None, "remaining_days": 0}

    if db is None:
        with get_db() as connection:
            return _premium_status(user_id, connection)

    rows = db.execute(
        """
        SELECT expires_at
        FROM premium_payments
        WHERE user_id = ?
        ORDER BY expires_at DESC
        """,
        (user_id,),
    ).fetchall()
    now = _utc_now()
    expiry = max(
        (_parse_utc_datetime(row["expires_at"]) for row in rows),
        default=None,
    )
    active = expiry is not None and expiry > now
    return {
        "active": active,
        "expires_at": expiry,
        "remaining_days": (
            math.ceil((expiry - now).total_seconds() / 86400)
            if active else 0
        ),
    }


def _active_ad_campaign():
    today = _utc_now().date().isoformat()
    with get_db() as db:
        campaigns = db.execute(
            """
            SELECT campaign_name, advertiser_name, description, destination_url
            FROM ad_campaigns
            WHERE status = 'approved'
              AND payment_status = 'paid'
              AND (desired_start_date IS NULL OR desired_start_date <= ?)
              AND (desired_end_date IS NULL OR desired_end_date >= ?)
            ORDER BY id
            """,
            (today, today),
        ).fetchall()
    for campaign in campaigns:
        parsed_url = urlsplit(campaign["destination_url"])
        if (
            parsed_url.scheme in {"http", "https"}
            and parsed_url.netloc
            and parsed_url.username is None
            and parsed_url.password is None
        ):
            return dict(campaign)
    return None


def _razorpay_credentials():
    key_id = os.environ.get("MEUTUBE_RAZORPAY_KEY_ID", "").strip()
    key_secret = os.environ.get("MEUTUBE_RAZORPAY_KEY_SECRET", "").strip()
    webhook_secret = os.environ.get(
        "MEUTUBE_RAZORPAY_WEBHOOK_SECRET", ""
    ).strip()
    if not key_id or not key_secret:
        raise RuntimeError("Razorpay API credentials are not configured.")
    if app.config["PREMIUM_TEST_MODE"] and not key_id.startswith("rzp_test_"):
        raise RuntimeError("Test mode requires a Razorpay test key.")
    return key_id, key_secret, webhook_secret


def _razorpay_request(method, path, payload=None):
    key_id, key_secret, _ = _razorpay_credentials()
    credentials = base64.b64encode(
        f"{key_id}:{key_secret}".encode("utf-8")
    ).decode("ascii")
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    gateway_request = Request(
        f"{RAZORPAY_API_BASE}{path}",
        data=body,
        method=method,
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(gateway_request, timeout=15) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        error.read()
        LOGGER.warning("Razorpay API returned HTTP %s.", error.code)
        raise RuntimeError("The payment provider rejected the request.") from error
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        LOGGER.warning("Razorpay API request failed: %s", error)
        raise RuntimeError("The payment provider could not be reached.") from error
    if not isinstance(result, dict):
        raise RuntimeError("The payment provider returned an invalid response.")
    return result


def _request_csrf_valid():
    expected = flask.session.get("csrf_token")
    payload = flask.request.get_json(silent=True)
    supplied = (
        flask.request.headers.get("X-CSRF-Token", "")
        or (
            payload.get("csrf_token", "")
            if isinstance(payload, dict) else ""
        )
    )
    return (
        isinstance(expected, str)
        and bool(supplied)
        and secrets.compare_digest(expected, supplied)
    )


def _activate_premium_payment(order_id, payment):
    if not isinstance(payment, dict) or payment.get("status") != "captured":
        raise ValueError("Payment has not been captured.")
    payment_id = payment.get("id")
    razorpay_order_id = payment.get("order_id")
    amount = payment.get("amount")
    currency = payment.get("currency")
    if (
        not isinstance(payment_id, str)
        or not payment_id
        or not re.fullmatch(r"[A-Za-z0-9_]{1,100}", payment_id)
        or not isinstance(razorpay_order_id, str)
        or not re.fullmatch(r"[A-Za-z0-9_]{1,100}", razorpay_order_id)
        or not isinstance(amount, int)
        or currency != "INR"
    ):
        raise ValueError("The captured payment details are invalid.")

    with get_db() as db:
        order = db.execute(
            "SELECT * FROM premium_orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if order is None:
            raise ValueError("The payment order was not found.")
        if (
            order["razorpay_order_id"] != razorpay_order_id
            or order["amount_paise"] != amount
            or order["plan_id"] not in PREMIUM_PLANS
            or PREMIUM_PLANS[order["plan_id"]]["amount_paise"] != amount
            or PREMIUM_PLANS[order["plan_id"]]["duration_days"]
            != order["duration_days"]
        ):
            raise ValueError("The captured payment does not match the order.")

        if order["status"] == "paid":
            existing = db.execute(
                """
                SELECT payment_id FROM premium_payments
                WHERE order_id = ? AND payment_id = ?
                """,
                (order_id, payment_id),
            ).fetchone()
            if existing is None:
                raise ValueError("This order was already paid with another payment.")
            return existing["payment_id"]

        now = _utc_now()
        previous_expiries = db.execute(
            """
            SELECT expires_at FROM premium_payments
            WHERE user_id = ?
            """,
            (order["user_id"],),
        ).fetchall()
        current_expiry = max(
            (
                _parse_utc_datetime(row["expires_at"])
                for row in previous_expiries
            ),
            default=now,
        )
        purchased_at = now
        expires_at = max(current_expiry, now) + datetime.timedelta(
            days=order["duration_days"]
        )
        db.execute(
            """
            INSERT INTO premium_payments
                (user_id, order_id, razorpay_order_id, payment_id, plan_id,
                 amount_paise, purchased_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order["user_id"],
                order_id,
                razorpay_order_id,
                payment_id,
                order["plan_id"],
                amount,
                purchased_at.isoformat(),
                expires_at.isoformat(),
            ),
        )
        db.execute(
            """
            UPDATE premium_orders
            SET status = 'paid', payment_id = ?, updated_at = ?
            WHERE id = ?
            """,
            (payment_id, now.isoformat(), order_id),
        )
    return payment_id


def _verify_and_activate_premium(user_id, order_id, payment_id, signature):
    if (
        not isinstance(order_id, str)
        or not re.fullmatch(r"[a-f0-9]{32}", order_id)
        or not isinstance(payment_id, str)
        or not re.fullmatch(r"[A-Za-z0-9_]{1,100}", payment_id)
        or not isinstance(signature, str)
        or not re.fullmatch(r"[a-f0-9]{64}", signature)
    ):
        raise ValueError("Invalid payment verification details.")

    with get_db() as db:
        order = db.execute(
            """
            SELECT id, razorpay_order_id, status
            FROM premium_orders
            WHERE id = ? AND user_id = ?
            """,
            (order_id, user_id),
        ).fetchone()
    if order is None or not order["razorpay_order_id"]:
        raise ValueError("The payment order was not found.")
    _, key_secret, _ = _razorpay_credentials()
    expected_signature = hmac.new(
        key_secret.encode("utf-8"),
        f"{order['razorpay_order_id']}|{payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_signature, signature):
        raise ValueError("Payment signature verification failed.")
    if order["status"] == "paid":
        with get_db() as db:
            existing = db.execute(
                "SELECT payment_id FROM premium_payments WHERE order_id = ?",
                (order_id,),
            ).fetchone()
        if existing and hmac.compare_digest(existing["payment_id"], payment_id):
            return payment_id
        raise ValueError("This order has already been completed.")

    payment = _razorpay_request("GET", f"/payments/{payment_id}")
    return _activate_premium_payment(order_id, payment)


@app.context_processor
def premium_template_context():
    user_id = flask.session.get("user_id")
    status = _premium_status(user_id)
    show_ads = not status["active"]
    return {
        "premium_active": status["active"],
        "premium_expires_at": status["expires_at"],
        "premium_remaining_days": status["remaining_days"],
        "show_ads": show_ads,
        "current_ad": _active_ad_campaign() if show_ads else None,
    }


@app.route("/premium")
def premium():
    status = _premium_status(flask.session.get("user_id"))
    key_id = os.environ.get("MEUTUBE_RAZORPAY_KEY_ID", "").strip()
    checkout_enabled = bool(key_id and os.environ.get(
        "MEUTUBE_RAZORPAY_KEY_SECRET", ""
    ).strip())
    if app.config["PREMIUM_TEST_MODE"] and not key_id.startswith("rzp_test_"):
        checkout_enabled = False
    return flask.render_template(
        "premium.html",
        plans=PREMIUM_PLANS,
        csrf_token=_csrf_token(),
        razorpay_key_id=key_id if checkout_enabled else "",
        checkout_enabled=checkout_enabled,
        test_mode=app.config["PREMIUM_TEST_MODE"],
        premium_status=status,
    )


@app.route("/premium/order", methods=["POST"])
def create_premium_order():
    user_id = flask.session.get("user_id")
    if user_id is None:
        return flask.jsonify(error="Sign in before subscribing."), 401
    if not _request_csrf_valid():
        return flask.jsonify(error="Your session expired. Reload the page."), 400
    payload = flask.request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return flask.jsonify(error="Invalid subscription request."), 400
    plan_id = payload.get("plan_id")
    if not isinstance(plan_id, str):
        return flask.jsonify(error="Choose a valid subscription plan."), 400
    plan = PREMIUM_PLANS.get(plan_id)
    if plan is None:
        return flask.jsonify(error="Choose a valid subscription plan."), 400

    order_id = uuid.uuid4().hex
    now = _utc_now().isoformat()
    with get_db() as db:
        db.execute(
            """
            INSERT INTO premium_orders
                (id, user_id, plan_id, amount_paise, duration_days, status,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'creating', ?, ?)
            """,
            (
                order_id,
                user_id,
                plan_id,
                plan["amount_paise"],
                plan["duration_days"],
                now,
                now,
            ),
        )

    try:
        response = _razorpay_request(
            "POST",
            "/orders",
            {
                "amount": plan["amount_paise"],
                "currency": "INR",
                "receipt": order_id,
                "notes": {"plan_id": plan_id},
            },
        )
        gateway_order_id = response.get("id")
        if (
            not isinstance(gateway_order_id, str)
            or response.get("amount") != plan["amount_paise"]
            or response.get("currency") != "INR"
        ):
            raise RuntimeError("The payment provider returned an invalid order.")
        with get_db() as db:
            db.execute(
                """
                UPDATE premium_orders
                SET razorpay_order_id = ?, status = 'created', updated_at = ?
                WHERE id = ? AND user_id = ? AND status = 'creating'
                """,
                (gateway_order_id, _utc_now().isoformat(), order_id, user_id),
            )
    except (RuntimeError, URLError, TimeoutError, ValueError) as error:
        with get_db() as db:
            db.execute(
                "UPDATE premium_orders SET status = 'failed', updated_at = ? WHERE id = ?",
                (_utc_now().isoformat(), order_id),
            )
        LOGGER.warning("Could not create premium payment order: %s", error)
        return flask.jsonify(error=str(error)), 502

    return flask.jsonify(
        key_id=os.environ["MEUTUBE_RAZORPAY_KEY_ID"].strip(),
        order_id=gateway_order_id,
        amount=plan["amount_paise"],
        currency="INR",
        plan_name=plan["name"],
        local_order_id=order_id,
        test_mode=app.config["PREMIUM_TEST_MODE"],
    )


@app.route("/premium/verify", methods=["POST"])
def verify_premium_payment():
    user_id = flask.session.get("user_id")
    if user_id is None:
        return flask.jsonify(error="Sign in before verifying payment."), 401
    if not _request_csrf_valid():
        return flask.jsonify(error="Your session expired. Reload the page."), 400
    payload = flask.request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return flask.jsonify(error="Invalid payment verification request."), 400
    try:
        payment_id = _verify_and_activate_premium(
            user_id,
            payload.get("local_order_id"),
            payload.get("razorpay_payment_id"),
            payload.get("razorpay_signature"),
        )
    except (RuntimeError, ValueError) as error:
        LOGGER.warning("Premium payment verification failed: %s", error)
        return flask.jsonify(error=str(error)), 400
    return flask.jsonify(
        success=True,
        payment_id=payment_id,
        redirect_url=flask.url_for("premium_success", payment_id=payment_id),
    )


@app.route("/premium/success")
def premium_success():
    user_id = flask.session.get("user_id")
    payment_id = flask.request.args.get("payment_id", "")
    with get_db() as db:
        payment = db.execute(
            """
            SELECT plan_id, amount_paise, purchased_at, expires_at
            FROM premium_payments
            WHERE user_id = ? AND payment_id = ?
            """,
            (user_id, payment_id),
        ).fetchone() if user_id is not None else None
    if payment is None:
        return flask.redirect(flask.url_for("premium_failure"))
    return flask.render_template(
        "premium_success.html",
        payment=payment,
        payment_id=payment_id,
        plans=PREMIUM_PLANS,
    )


@app.route("/premium/failure")
def premium_failure():
    return flask.render_template("premium_failure.html")


@app.route("/premium/webhook", methods=["POST"])
def premium_webhook():
    try:
        _, _, webhook_secret = _razorpay_credentials()
    except RuntimeError as error:
        LOGGER.warning("Razorpay webhook is unavailable: %s", error)
        return "Razorpay is not configured.", 503
    signature = flask.request.headers.get("X-Razorpay-Signature", "")
    raw_body = flask.request.get_data(cache=True)
    if not webhook_secret:
        return "Razorpay webhook secret is not configured.", 503
    expected_signature = hmac.new(
        webhook_secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    if not signature or not hmac.compare_digest(expected_signature, signature):
        return "Invalid webhook signature.", 400
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return "Invalid webhook payload.", 400

    if not isinstance(payload, dict):
        return "Invalid webhook payload.", 400
    event = payload.get("event")
    event_payload = payload.get("payload")
    payment_payload = (
        event_payload.get("payment")
        if isinstance(event_payload, dict) else None
    )
    payment = (
        payment_payload.get("entity")
        if isinstance(payment_payload, dict) else None
    )
    if not isinstance(payment, dict):
        return "Invalid webhook payment entity.", 400
    gateway_order_id = payment.get("order_id")
    if event == "payment.captured":
        if payment.get("status") != "captured":
            return "Payment is not captured.", 400
        if not isinstance(payment.get("id"), str) or not re.fullmatch(
            r"[A-Za-z0-9_]{1,100}", payment["id"]
        ):
            return "Invalid webhook payment id.", 400
        with get_db() as db:
            order = db.execute(
                "SELECT id FROM premium_orders WHERE razorpay_order_id = ?",
                (gateway_order_id,),
            ).fetchone()
        if order is None:
            return "", 200
        try:
            # Confirm the captured state against the authenticated provider API.
            captured_payment = _razorpay_request(
                "GET", f"/payments/{payment.get('id', '')}"
            )
            _activate_premium_payment(order["id"], captured_payment)
        except (RuntimeError, ValueError) as error:
            LOGGER.warning("Premium webhook activation failed: %s", error)
            return "Payment could not be verified.", 500
    elif event == "payment.failed":
        with get_db() as db:
            db.execute(
                """
                UPDATE premium_orders SET status = 'failed', updated_at = ?
                WHERE razorpay_order_id = ? AND status IN ('creating', 'created')
                """,
                (_utc_now().isoformat(), gateway_order_id),
            )
    return "", 200


_MODERATION_LOCK = threading.Lock()


class VideoUploadValidationError(ValueError):
    pass


def _validated_video_files(files):
    selected_files = [
        file for file in files
        if file and file.filename
    ]
    if not selected_files:
        raise VideoUploadValidationError("Please choose at least one video file.")
    if len(selected_files) > MAX_VIDEO_BATCH_SIZE:
        raise VideoUploadValidationError(
            f"Choose no more than {MAX_VIDEO_BATCH_SIZE} videos at a time."
        )

    for file in selected_files:
        safe_name = secure_filename(file.filename)
        if Path(safe_name).suffix.lower() not in ALLOWED_VIDEO_EXTENSIONS:
            raise VideoUploadValidationError(
                "Unsupported video format. Use MP4, WebM, OGG or MOV."
            )
    return selected_files


def _title_for_video_upload(title, video, batch_size):
    if batch_size == 1:
        return title
    filename_title = Path(secure_filename(video.filename)).stem[:120]
    suffix = f" - {filename_title or 'video'}"
    return f"{title[:200 - len(suffix)].rstrip()}{suffix}"


def _queue_video_uploads(
    files,
    title,
    description,
    destination,
    category="",
    thumbnail=None,
):
    jobs = []
    failures = []
    for video in files:
        filename = secure_filename(video.filename) or "video"
        upload_title = _title_for_video_upload(title, video, len(files))
        try:
            job_id = _start_video_review(
                video,
                upload_title,
                description,
                destination,
                category=category,
                thumbnail=thumbnail,
            )
        except VideoUploadValidationError:
            raise
        except Exception:
            app.logger.exception(
                "Video upload could not be sent for review: %s",
                filename,
            )
            failures.append(filename)
        else:
            if job_id:
                jobs.append({"id": job_id, "title": upload_title})
    return jobs, failures


def _upload_results_response(jobs, failures):
    status_code = 503 if failures and not jobs else 200
    return (
        flask.render_template(
            "upload_results.html",
            jobs=jobs,
            failures=failures,
        ),
        status_code,
    )


def _delete_upload_files(*filenames):
    upload_root = UPLOAD_DIR.resolve()
    for filename in filenames:
        if not filename:
            continue
        path = (UPLOAD_DIR / filename).resolve()
        if path.parent != upload_root:
            app.logger.error("Refusing to delete upload outside storage: %s", path)
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError:
            app.logger.exception("Could not remove moderated upload: %s", path)


def _record_channel_strike(db, user_id):
    db.execute(
        """
        INSERT INTO channel_moderation (user_id, strike_count)
        VALUES (?, 1)
        ON CONFLICT(user_id) DO UPDATE SET
            strike_count = channel_moderation.strike_count + 1
        """,
        (user_id,),
    )
    strike_count = db.execute(
        "SELECT strike_count FROM channel_moderation WHERE user_id = ?",
        (user_id,),
    ).fetchone()["strike_count"]
    blocked = strike_count >= 3
    if blocked:
        db.execute(
            """
            UPDATE channel_moderation
            SET blocked_at = COALESCE(blocked_at, CURRENT_TIMESTAMP)
            WHERE user_id = ?
            """,
            (user_id,),
        )
    return strike_count, blocked


def _remove_channel_videos(db, user_id):
    filenames = [
        filename
        for row in db.execute(
            "SELECT filename, thumbnail FROM videos WHERE user_id = ?",
            (user_id,),
        )
        for filename in (row["filename"], row["thumbnail"])
    ]
    user_videos = db.execute(
        "SELECT filename, thumbnail FROM user_videos WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    for row in user_videos:
        filenames.extend((row["filename"], row["thumbnail"]))
    db.execute("DELETE FROM videos WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM user_videos WHERE user_id = ?", (user_id,))
    return filenames


def _finish_moderation_job(job, explicit_content):
    files_to_remove = []
    with get_db() as db:
        current_job = db.execute(
            "SELECT * FROM video_moderation_jobs WHERE id = ?",
            (job["id"],),
        ).fetchone()
        if current_job is None or current_job["status"] != "pending":
            return

        channel = db.execute(
            "SELECT blocked_at FROM channel_moderation WHERE user_id = ?",
            (job["user_id"],),
        ).fetchone()
        already_blocked = channel is not None and channel["blocked_at"]

        if explicit_content or already_blocked:
            strike_count = 0
            blocked = bool(already_blocked)
            if explicit_content and not already_blocked:
                strike_count, blocked = _record_channel_strike(
                    db,
                    job["user_id"],
                )
            db.execute(
                """
                UPDATE video_moderation_jobs
                SET status = 'rejected'
                WHERE id = ?
                """,
                (job["id"],),
            )
            files_to_remove.extend((job["filename"], job["thumbnail"]))
            if blocked:
                files_to_remove.extend(
                    _remove_channel_videos(db, job["user_id"])
                )
            if explicit_content:
                if already_blocked:
                    app.logger.warning(
                        "Removed queued upload for blocked user %s.",
                        job["user_id"],
                    )
                else:
                    app.logger.warning(
                        "Removed explicit upload for user %s (strike %s/3).",
                        job["user_id"],
                        strike_count,
                    )
        elif job["destination"] == "videos":
            db.execute(
                """
                INSERT INTO videos
                    (user_id, title, description, filename, thumbnail, category)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    job["user_id"],
                    job["title"],
                    job["description"],
                    job["filename"],
                    job["thumbnail"],
                    job["category"],
                ),
            )
            db.execute(
                "UPDATE video_moderation_jobs SET status = 'approved' WHERE id = ?",
                (job["id"],),
            )
        elif job["destination"] == "user_videos":
            db.execute(
                """
                INSERT INTO user_videos
                    (user_id, title, description, category, filename,
                     thumbnail, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job["user_id"],
                    job["title"],
                    job["description"],
                    job["category"],
                    job["filename"],
                    job["thumbnail"],
                    datetime.datetime.now(datetime.timezone.utc).isoformat(),
                ),
            )
            db.execute(
                "UPDATE video_moderation_jobs SET status = 'approved' WHERE id = ?",
                (job["id"],),
            )
        else:
            raise ValueError(
                f"Unknown moderation destination: {job['destination']}"
            )

    _delete_upload_files(*files_to_remove)


def _fail_moderation_job(job, message):
    with get_db() as db:
        db.execute(
            """
            UPDATE video_moderation_jobs
            SET status = 'failed'
            WHERE id = ? AND status = 'pending'
            """,
            (job["id"],),
        )
    _delete_upload_files(job["filename"], job["thumbnail"])
    app.logger.error(
        "Video moderation failed for job %s: %s",
        job["id"],
        message,
    )


def _delete_job_staging_object(job):
    if job["staged_deleted"]:
        return
    try:
        video_moderation.delete_staged_video(job["staged_object"])
    except Exception:
        app.logger.exception(
            "Could not delete staged moderation object for job %s.",
            job["id"],
        )
        return

    with get_db() as db:
        db.execute(
            "UPDATE video_moderation_jobs SET staged_deleted = 1 WHERE id = ?",
            (job["id"],),
        )


def process_pending_moderation():
    """Finalize completed Google moderation operations without publishing early."""
    if not _MODERATION_LOCK.acquire(blocking=False):
        return

    try:
        with get_db() as db:
            jobs = db.execute(
                """
                SELECT * FROM video_moderation_jobs
                WHERE status = 'pending' OR staged_deleted = 0
                ORDER BY created_at
                LIMIT 20
                """
            ).fetchall()

        for job in jobs:
            if job["status"] == "pending":
                try:
                    operation = video_moderation.get_moderation_operation(
                        job["operation_name"]
                    )
                except Exception:
                    app.logger.exception(
                        "Could not check moderation job %s.",
                        job["id"],
                    )
                    continue

                if not operation.get("done"):
                    continue
                if operation.get("error"):
                    _fail_moderation_job(job, str(operation["error"]))
                    _delete_job_staging_object(job)
                    continue

                try:
                    response = operation.get("response")
                    if not isinstance(response, dict):
                        raise ValueError(
                            "Moderation operation has no response."
                        )
                    explicit_content = (
                        video_moderation.contains_explicit_content(response)
                    )
                    _finish_moderation_job(job, explicit_content)
                except Exception:
                    app.logger.exception(
                        "Could not finalize moderation job %s.",
                        job["id"],
                    )
                    _fail_moderation_job(
                        job,
                        "The moderation result could not be verified.",
                    )

            _delete_job_staging_object(job)
    finally:
        _MODERATION_LOCK.release()


def _moderation_worker():
    while True:
        try:
            process_pending_moderation()
        except Exception:
            app.logger.exception("Video moderation worker iteration failed.")
        time.sleep(5)


def _start_moderation_worker():
    if os.environ.get("MEUTUBE_MODERATION_WORKER") != "1":
        return
    worker = threading.Thread(
        target=_moderation_worker,
        name="video-moderation",
        daemon=True,
    )
    worker.start()


@app.before_request
def deny_blocked_channel():
    user_id = flask.session.get("user_id")
    if user_id is None:
        return None

    with get_db() as db:
        channel = db.execute(
            "SELECT blocked_at FROM channel_moderation WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    if channel is not None and channel["blocked_at"]:
        flask.session.clear()
        return "This channel has been blocked for repeated explicit uploads.", 403
    return None


@app.before_request
def require_current_policy_acceptance():
    user_id = flask.session.get("user_id")
    if user_id is None:
        return None

    exempt_endpoints = {
        "static",
        "accept_terms",
        "community_guidelines",
        "privacy_policy",
        "terms_conditions",
        "logout",
    }
    if flask.request.endpoint in exempt_endpoints:
        return None

    if flask.session.get("accepted_policy_version") == POLICY_VERSION:
        return None

    with get_db() as db:
        acceptance = db.execute(
            """
            SELECT 1 FROM terms_acceptances
            WHERE user_id = ? AND policy_version = ?
            """,
            (user_id, POLICY_VERSION),
        ).fetchone()

    if acceptance is None:
        return flask.redirect(flask.url_for("accept_terms"))

    flask.session["accepted_policy_version"] = POLICY_VERSION
    return None


PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<script defer src="{{ url_for('static', filename='video_upload_picker.js') }}"></script>

<title>{{ page_title }} - Meu Play</title>
<meta name="robots" content="index, follow">
{% if canonical_url %}
<link rel="canonical" href="{{ canonical_url }}">
<meta property="og:type" content="video.other">
<meta property="og:site_name" content="Meu Play">
<meta property="og:title" content="{{ page_title }} - Meu Play">
<meta property="og:url" content="{{ canonical_url }}">
{% endif %}
<link rel="icon" type="image/svg+xml" href="{{ url_for('static', filename='favicon.svg') }}">

<style>
* {
    box-sizing: border-box;
}

body {
    margin: 0;
    background: #0f0f0f;
    color: #f1f1f1;
    font-family: Arial, sans-serif;
}

header {
    display: flex;
    align-items: center;
    gap: 22px;
    padding: 15px 5%;
    background: #181818;
    position: sticky;
    top: 0;
    z-index: 2;
}

.watch-header {
    justify-content: space-between;
}

.watch-brand {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    color: #f5f5f5;
    font-size: 24px;
    font-weight: 800;
    letter-spacing: 1px;
    text-decoration: none;
}

.page-badge {
    padding: 8px 14px;
    border-radius: 20px;
    background: #123822;
    color: #31c875;
    font-weight: 700;
}

.logo {
    font-size: 24px;
    font-weight: bold;
    color: #ff4545;
    text-decoration: none;
    white-space: nowrap;
}

.search {
    display: flex;
    flex: 1;
    max-width: 600px;
}

.search input {
    flex: 1;
    min-width: 0;
    padding: 11px;
    background: #101010;
    border: 1px solid #444;
    border-radius: 22px 0 0 22px;
    color: white;
}

.mic-button {
    flex-shrink: 0;
    border-radius: 0;
    background: #303030;
}

button, .btn {
    padding: 11px 17px;
    border: 0;
    border-radius: 20px;
    background: #ff4545;
    color: white;
    cursor: pointer;
    text-decoration: none;
    font-weight: bold;
}

.search button {
    border-radius: 0 22px 22px 0;
}

main {
    padding: 26px 5%;
}

.grid {
    display: grid;
    grid-template-columns: repeat(
        auto-fill, minmax(240px, 1fr)
    );
    gap: 25px 18px;
}

.card {
    min-width: 0;
}

.thumb {
    width: 100%;
    aspect-ratio: 16 / 9;
    background: #272727;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 46px;
    color: #ff4545;
}

.card a {
    color: inherit;
    text-decoration: none;
}

.card h3 {
    font-size: 16px;
    margin: 10px 0 6px;
}

.muted {
    color: #aaa;
    font-size: 13px;
}

form.upload {
    max-width: 650px;
}

.upload input,
.upload textarea {
    display: block;
    width: 100%;
    margin: 12px 0;
    padding: 13px;
    background: #202020;
    color: white;
    border: 1px solid #444;
    border-radius: 8px;
}

.upload textarea {
    min-height: 110px;
}

.video-picker-button {
    display: block;
    width: 100%;
    margin: 12px 0;
    padding: 13px;
    border: 0;
    border-radius: 8px;
    background: #ff4545;
    color: white;
    font: inherit;
    font-weight: 700;
    cursor: pointer;
}

.video-picker-input {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
    clip-path: inset(50%);
}

.upload input.video-picker-input {
    width: 1px;
    height: 1px;
    margin: 0;
    padding: 0;
    border: 0;
}

.player {
    width: 100%;
    max-height: 75vh;
    aspect-ratio: 16 / 9;
    background: black;
    object-fit: contain;
}

.watch {
    width: min(100%, 760px);
    margin: 0 auto;
}

h1 {
    font-size: 25px;
}

.watch-title {
    margin: 24px 0 10px;
    font-size: clamp(22px, 5vw, 30px);
    line-height: 1.25;
}

.video-meta {
    margin: 0;
    color: #aaa;
    font-size: 15px;
}

.notice {
    background: #292929;
    padding: 12px;
    border-radius: 8px;
}

.video-actions {
    display: flex;
    justify-content: space-between;
    gap: 4px;
    margin: 24px 0 20px;
    padding-bottom: 20px;
    border-bottom: 1px solid #444;
}

.video-actions form {
    margin: 0;
}

.video-actions .action-button,
.video-actions .action-link,
.video-actions .report-toggle {
    display: flex;
    min-width: 58px;
    min-height: 64px;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 5px;
    padding: 4px 8px;
    border: 0;
    border-radius: 10px;
    background: transparent;
    color: #f5f5f5;
    font: inherit;
    font-size: 13px;
    text-decoration: none;
    cursor: pointer;
}

.video-actions .action-button:hover,
.video-actions .action-link:hover,
.video-actions .report-toggle:hover {
    background: #292929;
}

.video-actions svg {
    width: 27px;
    height: 27px;
    fill: none;
    stroke: currentColor;
    stroke-linecap: round;
    stroke-linejoin: round;
    stroke-width: 2;
}

.video-actions .is-active {
    color: #ff6868;
}

.report-action {
    position: relative;
}

.report-action > summary {
    list-style: none;
}

.report-action > summary::-webkit-details-marker {
    display: none;
}

.report-popover {
    position: absolute;
    z-index: 3;
    top: 72px;
    right: 0;
    width: min(320px, 85vw);
    padding: 16px;
    border: 1px solid #444;
    border-radius: 12px;
    background: #252525;
    box-shadow: 0 10px 28px #0008;
}

.report-popover label {
    display: block;
    margin: 12px 0 6px;
}

.report-popover select,
.report-popover textarea {
    width: 100%;
    padding: 10px;
    border: 1px solid #444;
    border-radius: 12px;
    background: #181818;
    color: white;
}

.report-popover textarea {
    min-height: 75px;
    resize: vertical;
}

.description-card {
    margin: 20px 0 28px;
    padding: 20px 22px;
    border-radius: 18px;
    background: #292929;
    line-height: 1.6;
}

.description-card > summary {
    list-style: none;
    cursor: pointer;
}

.description-card > summary::-webkit-details-marker {
    display: none;
}

.description-card h2 {
    margin: 0 0 12px;
    font-size: 23px;
}

.description-preview {
    display: -webkit-box;
    margin: 0 0 12px;
    overflow: hidden;
    color: #ccc;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
}

.description-full {
    display: none;
    padding-top: 12px;
    border-top: 1px solid #444;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}

.description-card[open] .description-full {
    display: block;
}

.show-less {
    display: none;
}

.description-card[open] .show-more {
    display: none;
}

.description-card[open] .show-less {
    display: inline;
}

.comments {
    margin: 28px 0;
}

.comments-heading {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
}

.comments-heading h2 {
    margin: 0;
    font-size: 23px;
}

.comments-toggle {
    color: #aaa;
    cursor: pointer;
}

.comment-form {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 20px 0;
}

.comment-form input {
    flex: 1;
    min-width: 0;
    padding: 12px 0;
    border: 0;
    border-bottom: 1px solid #555;
    background: transparent;
    color: white;
    font: inherit;
}

.comment-form button {
    padding: 9px 14px;
}

.comment {
    padding: 12px 0;
    border-bottom: 1px solid #292929;
}

.comment p {
    margin: 7px 0;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}

.comment-meta {
    color: #aaa;
    font-size: 13px;
}

.voice-status {
    min-height: 18px;
    margin: 8px 5%;
    color: #aaa;
    font-size: 13px;
}

@media(max-width: 550px) {
    header {
        padding: 12px;
        gap: 10px;
        flex-wrap: wrap;
    }

    .logo {
        font-size: 20px;
    }

    main {
        padding: 18px 12px;
    }

    main.watch-main {
        padding: 14px 14px 28px;
    }

    .grid {
        grid-template-columns: 1fr;
    }

    .watch-brand {
        font-size: 21px;
    }

    .watch-header {
        padding: 12px 16px;
    }

    .video-actions .action-button,
    .video-actions .action-link,
    .video-actions .report-toggle {
        min-width: 52px;
        padding-right: 4px;
        padding-left: 4px;
        font-size: 12px;
    }

    .description-card {
        padding: 18px;
    }
}
</style>
<link rel="stylesheet"
      href="{{ url_for('static', filename='css/mobile.css') }}">
</head>

<body>

{% if page == 'watch' %}
<header class="watch-header">
    <a class="watch-brand" href="{{ url_for('home') }}">
        <span class="site-logo-mark"><img src="{{ url_for('static', filename='meu-play-logo.svg') }}" alt="" width="100%" height="100%"></span> MEU PLAY
    </a>
    <span class="page-badge">Video</span>
</header>
{% else %}
<header>
    <a class="logo" href="{{ url_for('home') }}">
        <span class="site-logo-mark"><img src="{{ url_for('static', filename='meu-play-logo.svg') }}" alt="" width="100%" height="100%"></span> Meu Play
    </a>
    <form class="search" id="search-form"
          action="{{ url_for('home') }}" method="get">
        <input name="q" placeholder="Search videos..." value="{{ q }}">
        <button class="mic-button" id="mic-button" type="button"
                title="Search videos by voice"
                aria-label="Start voice search">🎤</button>
        <button type="submit">Search</button>
    </form>
    <a class="btn" href="{{ url_for('upload') }}">+ Upload</a>
</header>
{% endif %}

{% if page != 'watch' %}
<p class="voice-status" id="voice-status" role="status"
   aria-live="polite"></p>
{% endif %}

<main class="{{ 'watch-main' if page == 'watch' else '' }}">

    {% for message in get_flashed_messages() %}
        <p class="notice">{{ message }}</p>
    {% endfor %}

    {% if page == 'home' %}

        <h1>
            {% if q %}
                Search results
            {% else %}
                Explore Meu Play
            {% endif %}
        </h1>

        {% if videos %}

        <div class="grid">

            {% for v in videos %}

            <article class="card">

                <a href="{{ url_for('watch', video_id=v['id']) }}">

                    <div class="thumb">▶</div>

                    <h3>{{ v['title'] }}</h3>

                </a>

                <div class="muted">
                    Uploaded {{ v['created_at'] }}
                </div>

            </article>

            {% endfor %}

        </div>

        {% else %}

            <p>No videos found. Upload your first video!</p>

        {% endif %}

    {% elif page == 'upload' %}

        <h1>Upload a video to Meu Play</h1>

        <p class="muted">
            Supported formats: MP4, WebM and OGG.
            Maximum 500 MB.
        </p>

        <form class="upload"
              method="post"
              enctype="multipart/form-data">
            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">

            <input
                name="title"
                placeholder="Video title"
                maxlength="200"
                value="{{ upload_title|default('') }}"
                required
            >

            <textarea
                name="description"
                placeholder="Video description (optional)"
                maxlength="5000"
            >{{ upload_description|default('') }}</textarea>

            <label for="upload-videos">
                Choose up to {{ max_video_batch_size|default(10) }} videos
            </label>
            <button class="video-picker-button" type="button"
                    data-open-video-picker aria-controls="upload-videos">
                Browse Gallery, Photos, Videos, Files or cloud storage
            </button>
            <input
                type="file"
                name="video"
                id="upload-videos"
                class="video-picker-input"
                data-video-picker
                data-max-files="{{ max_video_batch_size|default(10) }}"
                accept="video/*,.mp4,.webm,.ogg,.mov"
                multiple
                required
            >

            <p class="muted" data-video-picker-status role="status"
               aria-live="polite">
                Your device or browser decides which sources are available.
                Drive and other cloud apps appear only if supported by your
                device. If a source is missing, download the video first.
            </p>

            <button type="submit">Upload video</button>

        </form>

    {% elif page == 'watch' %}

        <div class="watch">

            <video class="player"
                   id="watch-player"
                   data-progress-url="{{ url_for(
                       'video_progress', video_id=video['id']
                   ) }}"
                   data-csrf-token="{{ csrf_token }}"
                   controls
                   playsinline
                   preload="metadata"
                   {% if video['thumbnail'] %}poster="{{ url_for('serve_video', filename=video['thumbnail']) }}"{% endif %}>

                <source src="{{ url_for(
                    'serve_video',
                    filename=video['filename']
                ) }}">

                Your browser does not support this video format.

            </video>
            <p id="resume-status" class="muted" role="status"
               aria-live="polite"></p>

            <h1 class="watch-title">{{ video['title'] }}</h1>

            <p class="video-meta">
                {{ view_count }} {{ 'view' if view_count == 1 else 'views' }}
                · {{ video['created_at'] }}
            </p>

            <div class="video-actions">
                <form method="post" action="{{ url_for(
                    'toggle_video_like', video_id=video['id']
                ) }}">
                    <button class="action-button {{ 'is-active' if liked else '' }}"
                            type="submit"
                            aria-pressed="{{ 'true' if liked else 'false' }}">
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                            <path d="M7 10v11H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3Z"/>
                            <path d="M7 10 11 3a2 2 0 0 1 2 2v5h5.2a2 2 0 0 1 2 2.4l-1.5 7a2 2 0 0 1-2 1.6H7"/>
                        </svg>
                        <span>{{ 'Unlike' if liked else 'Like' }} ({{ like_count }})</span>
                    </button>
                </form>

                <a class="action-link" href="{{ url_for(
                    'download_video', video_id=video['id']
                ) }}">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M12 3v12m0 0 5-5m-5 5-5-5"/>
                        <path d="M5 16v4h14v-4"/>
                    </svg>
                    <span>Download</span>
                </a>

                <button class="action-button" id="share-video" type="button"
                        data-title="{{ video['title'] }}">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                        <circle cx="18" cy="5" r="3"/>
                        <circle cx="6" cy="12" r="3"/>
                        <circle cx="18" cy="19" r="3"/>
                        <path d="m8.7 10.7 6.6-4.4m-6.6 7 6.6 4.4"/>
                    </svg>
                    <span>Share</span>
                </button>

                <button class="action-button" id="pip-video" type="button"
                        aria-label="Open floating video player" disabled>
                    <span aria-hidden="true">▣</span>
                    <span>Floating player</span>
                </button>

                <form method="post" action="{{ url_for(
                    'toggle_video_save', video_id=video['id']
                ) }}">
                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                    <button class="action-button {{ 'is-active' if saved else '' }}"
                            type="submit"
                            aria-pressed="{{ 'true' if saved else 'false' }}">
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                            <path d="M6 4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18l-6-4-6 4V4Z"/>
                        </svg>
                        <span>{{ 'Remove from saved' if saved else 'Save' }}</span>
                    </button>
                </form>

                <details class="report-action">
                    <summary class="report-toggle">
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                            <path d="M5 22V3m0 1c6-4 9 4 15 0v11c-6 4-9-4-15 0"/>
                        </svg>
                        <span>Report this video</span>
                    </summary>
                    <div class="report-popover">
                        <form method="post" action="{{ url_for(
                            'report_video', video_id=video['id']
                        ) }}">
                            <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                            <label for="report-reason">Reason</label>
                            <select id="report-reason" name="reason" required>
                                <option value="">Choose a reason</option>
                                <option value="spam">Spam or misleading</option>
                                <option value="harmful">Harmful or abusive content</option>
                                <option value="copyright">Copyright concern</option>
                                <option value="other">Other</option>
                            </select>
                            <label for="report-details">Details (optional)</label>
                            <textarea id="report-details" name="details"
                                      maxlength="1000"></textarea>
                            <button type="submit">Submit report</button>
                        </form>
                    </div>
                </details>
            </div>
            <p id="share-status" class="muted" role="status"
               aria-live="polite"></p>

            <details class="description-card">
                <summary>
                    <h2>Description</h2>
                    <p class="description-preview">
                        {{ video['uploader'] or 'Meu Play creator' }}
                        · {{ video['description'] or 'No description provided.' }}
                        · Uploaded {{ video['created_at'] }}
                    </p>
                    <span class="show-more">Show more ▼</span>
                    <span class="show-less">Show less ▲</span>
                </summary>
                <div class="description-full">
                    <strong>{{ video['uploader'] or 'Meu Play creator' }}</strong>
                    <p>{{ video['description'] or 'No description provided.' }}</p>
                    <p>Uploaded {{ video['created_at'] }}</p>
                </div>
            </details>

            <section class="comments">
                <div class="comments-heading">
                    <h2>Comments {{ comments|length }}</h2>
                    {% if comments|length > 2 %}
                    <details>
                        <summary class="comments-toggle">View all</summary>
                    </details>
                    {% endif %}
                </div>
                <form class="comment-form" method="post"
                      action="{{ url_for('add_video_comment',
                                         video_id=video['id']) }}">
                    <input type="hidden" name="csrf_token" value="{{ csrf_token }}">
                    <input type="text" name="comment"
                           placeholder="Write a comment..."
                           maxlength="1000" required>
                    <button type="submit">Post</button>
                </form>
                {% for comment in comments[:2] %}
                <article class="comment">
                    <div class="comment-meta">{{ comment['display_name'] }}
                        · {{ comment['created_at'] }}</div>
                    <p>{{ comment['comment'] }}</p>
                </article>
                {% endfor %}
                {% if comments|length > 2 %}
                <details class="all-comments">
                    <summary class="comments-toggle">
                        View all {{ comments|length }} comments
                    </summary>
                    {% for comment in comments[2:] %}
                    <article class="comment">
                        <div class="comment-meta">{{ comment['display_name'] }}
                            · {{ comment['created_at'] }}</div>
                        <p>{{ comment['comment'] }}</p>
                    </article>
                    {% endfor %}
                </details>
                {% endif %}
            </section>

        </div>

    {% endif %}

</main>

<script>
(() => {
    const shareButton = document.getElementById("share-video");
    const status = document.getElementById("share-status");

    if (!shareButton || !status) {
        return;
    }

    shareButton.addEventListener("click", async () => {
        const shareData = {
            title: shareButton.dataset.title,
            url: window.location.href
        };

        try {
            if (navigator.share) {
                await navigator.share(shareData);
                status.textContent = "Video shared.";
                return;
            }

            await navigator.clipboard.writeText(shareData.url);
            status.textContent = "Video link copied.";
        } catch (error) {
            if (error.name !== "AbortError") {
                status.textContent =
                    `Sharing failed. Copy this link: ${shareData.url}`;
            }
        }
    });
})();
</script>

<script>
(() => {
    const player = document.getElementById("watch-player");
    const status = document.getElementById("resume-status");
    const pipButton = document.getElementById("pip-video");
    if (!player || !status) return;

    const progressUrl = player.dataset.progressUrl;
    const csrfToken = player.dataset.csrfToken;
    let progressReady = false;
    let lastSavedPosition = 0;
    let saveRequest = null;

    if (pipButton) {
        const supportsPictureInPicture =
            document.pictureInPictureEnabled &&
            typeof player.requestPictureInPicture === "function";
        pipButton.disabled = !supportsPictureInPicture;
        pipButton.title = supportsPictureInPicture
            ? "Open the video in your browser's floating player"
            : "Floating video is not supported by this browser";
        pipButton.addEventListener("click", async () => {
            try {
                await player.requestPictureInPicture();
            } catch (_) {
                status.textContent = "The floating player could not be opened.";
            }
        });
    }

    const restoreProgress = async () => {
        try {
            const response = await fetch(progressUrl, {
                headers: { "Accept": "application/json" },
                cache: "no-store"
            });
            const progress = await response.json();
            if (!response.ok) throw new Error(progress.error || "Request failed.");
            if (progress.save_history === false) {
                status.textContent = "Playback progress sync is off while watch history is disabled.";
            } else if (
                !progress.completed &&
                Number.isFinite(progress.position_seconds) &&
                progress.position_seconds > 5 &&
                progress.position_seconds < player.duration - 5
            ) {
                player.currentTime = progress.position_seconds;
                status.textContent = "Resumed from your saved playback position.";
            }
            lastSavedPosition = player.currentTime;
            progressReady = progress.save_history !== false;
        } catch (_) {
            status.textContent = "Playback progress could not be loaded.";
        }
    };

    const saveProgress = (force = false, keepalive = false) => {
        if (
            !progressReady ||
            !Number.isFinite(player.duration) ||
            player.duration <= 0 ||
            saveRequest
        ) return;

        const position = Math.min(player.currentTime, player.duration);
        if (!force && Math.abs(position - lastSavedPosition) < 8) return;
        saveRequest = fetch(progressUrl, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfToken
            },
            body: JSON.stringify({
                position_seconds: position,
                duration_seconds: player.duration
            }),
            keepalive
        }).then(async response => {
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || "Request failed.");
            if (result.saved) {
                lastSavedPosition = position;
                if (force) status.textContent = "Playback progress saved.";
            } else if (result.reason === "history_disabled") {
                progressReady = false;
                status.textContent = "Playback progress sync is off while watch history is disabled.";
            }
        }).catch(() => {
            status.textContent = "Playback progress could not be saved.";
        }).finally(() => {
            saveRequest = null;
        });
    };

    if (player.readyState >= 1) {
        restoreProgress();
    } else {
        player.addEventListener("loadedmetadata", restoreProgress, { once: true });
    }
    player.addEventListener("timeupdate", () => saveProgress());
    player.addEventListener("pause", () => saveProgress(true));
    player.addEventListener("ended", () => saveProgress(true));
    window.addEventListener("pagehide", () => saveProgress(true, true));
})();
</script>

<script>
(() => {
    const micButton = document.getElementById("mic-button");
    const searchForm = document.getElementById("search-form");
    const searchInput = searchForm?.querySelector('input[name="q"]');
    const status = document.getElementById("voice-status");
    const SpeechRecognition =
        window.SpeechRecognition || window.webkitSpeechRecognition;

    if (!micButton || !searchForm || !searchInput || !status) {
        return;
    }

    if (!SpeechRecognition) {
        micButton.disabled = true;
        micButton.title = "Voice search is not supported in this browser";
        status.textContent =
            "Voice search is not supported in this browser. You can still type a search.";
        return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = "en-IN";
    recognition.interimResults = false;
    recognition.continuous = false;

    micButton.addEventListener("click", () => {
        try {
            recognition.start();
        } catch (error) {
            status.textContent =
                "Voice search could not start. Please try again.";
        }
    });

    recognition.onstart = () => {
        micButton.disabled = true;
        status.textContent = "Listening... Speak your video search.";
    };

    recognition.onresult = event => {
        const transcript = event.results[0][0].transcript.trim();
        if (!transcript) {
            status.textContent = "I did not hear a search. Please try again.";
            return;
        }

        searchInput.value = transcript;
        status.textContent = `Searching for: ${transcript}`;
        searchForm.requestSubmit();
    };

    recognition.onerror = event => {
        const messages = {
            "not-allowed": "Allow microphone access in your browser to use voice search.",
            "no-speech": "No speech was detected. Please try again.",
            "audio-capture": "No microphone was found. Check your microphone connection.",
            "network": "Voice search is unavailable because of a network error."
        };
        status.textContent =
            messages[event.error] || "Voice search failed. Please try again.";
    };

    recognition.onend = () => {
        micButton.disabled = false;
    };
})();
</script>

{% include "_navigation.html" %}

</body>
</html>
"""
@app.route('/meu-play-premium')
@app.route('/meu-tube-premium')
def meu_play_premium():
    return flask.redirect(flask.url_for("premium"))


def _ad_reviewers():
    return {
        email.strip().casefold()
        for email in os.environ.get(
            "MEUTUBE_AD_REVIEWER_EMAILS", ""
        ).split(",")
        if email.strip()
    }


def _current_user_email():
    user_id = flask.session.get("user_id")
    if user_id is None:
        return None
    with get_db() as db:
        user = db.execute(
            "SELECT email FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    return user["email"].casefold() if user else None


def _is_ad_reviewer():
    email = _current_user_email()
    return email is not None and email in _ad_reviewers()


def _ad_price(currency):
    if currency == "INR":
        return 4900
    if currency == "USD":
        return 500
    raise ValueError("Choose INR or USD.")


def _csrf_token():
    token = flask.session.get("csrf_token")
    if not isinstance(token, str):
        token = secrets.token_urlsafe(32)
        flask.session["csrf_token"] = token
    return token


def _valid_csrf_token():
    expected = flask.session.get("csrf_token")
    supplied = flask.request.form.get("csrf_token", "")
    return (
        isinstance(expected, str)
        and bool(supplied)
        and secrets.compare_digest(expected, supplied)
    )


@app.route("/settings/preferences", methods=["POST"])
def save_settings_preferences():
    if not _request_csrf_valid():
        return flask.jsonify(error="Invalid form token. Reload the page and try again."), 400

    preferences = flask.request.get_json(silent=True)
    if not isinstance(preferences, dict) or type(preferences.get("save_history")) is not bool:
        return flask.jsonify(error="A boolean save_history preference is required."), 400

    user_id = flask.session.get("user_id")
    theme = preferences.get("theme")
    if theme is None:
        theme = flask.session.get("theme", "system")
        if user_id is not None:
            with get_db() as db:
                saved = db.execute(
                    "SELECT theme FROM user_preferences WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
            if saved is not None:
                theme = saved["theme"]
    if not isinstance(theme, str) or theme not in {"system", "light", "dark"}:
        return flask.jsonify(error="Choose system, light, or dark theme."), 400

    flask.session["save_history"] = preferences["save_history"]
    flask.session["theme"] = theme
    if user_id is not None:
        with get_db() as db:
            db.execute(
                """
                INSERT INTO user_preferences (user_id, theme, save_history)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    theme = excluded.theme,
                    save_history = excluded.save_history,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, theme, int(preferences["save_history"])),
            )
    return flask.jsonify(
        theme=theme,
        save_history=preferences["save_history"],
    )


@app.route("/history/clear", methods=["POST"])
def clear_watch_history():
    if not _request_csrf_valid():
        return flask.jsonify(error="Invalid form token. Reload the page and try again."), 400

    with get_db() as db:
        result = db.execute(
            "DELETE FROM video_views WHERE viewer_id = ?",
            (get_viewer_id(),),
        )
    return flask.jsonify(deleted=result.rowcount)


@app.route("/profile/ads", methods=["POST"])
def submit_ad_campaign():
    user_id = flask.session.get("user_id")
    if user_id is None:
        return flask.redirect(flask.url_for("login"))
    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400

    campaign_name = flask.request.form.get("campaign_name", "").strip()
    advertiser_name = flask.request.form.get("advertiser_name", "").strip()
    category = flask.request.form.get("category", "").strip()
    description = flask.request.form.get("description", "").strip()
    destination_url = flask.request.form.get("destination_url", "").strip()
    contact_email = flask.request.form.get("contact_email", "").strip().lower()
    currency = flask.request.form.get("currency", "").strip().upper()
    start_date = flask.request.form.get("desired_start_date", "").strip()
    end_date = flask.request.form.get("desired_end_date", "").strip()
    allowed_categories = {
        "app",
        "product",
        "medicine",
        "service",
        "other",
    }

    if not campaign_name or len(campaign_name) > 120:
        flask.flash("Campaign name must be between 1 and 120 characters.")
        return flask.redirect(flask.url_for("profile", _anchor="paid-ads"))
    if not advertiser_name or len(advertiser_name) > 120:
        flask.flash("Enter a company or advertiser name (up to 120 characters).")
        return flask.redirect(flask.url_for("profile", _anchor="paid-ads"))
    if category not in allowed_categories:
        flask.flash("Choose a valid ad category.")
        return flask.redirect(flask.url_for("profile", _anchor="paid-ads"))
    if not description or len(description) > 3000:
        flask.flash("Ad description must be between 1 and 3000 characters.")
        return flask.redirect(flask.url_for("profile", _anchor="paid-ads"))
    if not contact_email or len(contact_email) > 254 or "@" not in contact_email:
        flask.flash("Enter a valid contact email address.")
        return flask.redirect(flask.url_for("profile", _anchor="paid-ads"))

    parsed_url = urlsplit(destination_url)
    if (
        len(destination_url) > 2048
        or parsed_url.scheme not in {"http", "https"}
        or not parsed_url.netloc
        or parsed_url.username is not None
        or parsed_url.password is not None
    ):
        flask.flash("Enter a valid public http or https destination URL.")
        return flask.redirect(flask.url_for("profile", _anchor="paid-ads"))

    for label, date_value in (
        ("start", start_date),
        ("end", end_date),
    ):
        if date_value:
            try:
                datetime.date.fromisoformat(date_value)
            except ValueError:
                flask.flash(f"Enter a valid campaign {label} date.")
                return flask.redirect(flask.url_for("profile", _anchor="paid-ads"))
    if start_date and end_date and end_date < start_date:
        flask.flash("Campaign end date must be on or after its start date.")
        return flask.redirect(flask.url_for("profile", _anchor="paid-ads"))

    try:
        amount_minor = _ad_price(currency)
    except ValueError:
        flask.flash("Choose INR or USD for the campaign fee.")
        return flask.redirect(flask.url_for("profile", _anchor="paid-ads"))

    with get_db() as db:
        db.execute(
            """
            INSERT INTO ad_campaigns
                (user_id, campaign_name, advertiser_name, category,
                 description, destination_url, contact_email, currency,
                 amount_minor, desired_start_date, desired_end_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                campaign_name,
                advertiser_name,
                category,
                description,
                destination_url,
                contact_email,
                currency,
                amount_minor,
                start_date or None,
                end_date or None,
            ),
        )

    flask.flash(
        "Ad campaign request submitted for review. "
        "No payment has been taken and the ad is not live."
    )
    return flask.redirect(flask.url_for("profile", _anchor="paid-ads"))


@app.route("/ad-review", methods=["GET"])
def ad_campaign_review():
    if not _is_ad_reviewer():
        return "Ad campaign reviewer access required.", 403

    with get_db() as db:
        campaigns = db.execute(
            """
            SELECT ad_campaigns.*, users.username
            FROM ad_campaigns
            JOIN users ON users.id = ad_campaigns.user_id
            ORDER BY
                CASE ad_campaigns.status
                    WHEN 'pending_review' THEN 0
                    ELSE 1
                END,
                ad_campaigns.created_at DESC
            LIMIT 200
            """
        ).fetchall()
    return flask.render_template(
        "ad_review.html",
        campaigns=campaigns,
        csrf_token=_csrf_token(),
    )


@app.route("/ad-review/<int:campaign_id>", methods=["POST"])
def update_ad_campaign_review(campaign_id):
    if not _is_ad_reviewer():
        return "Ad campaign reviewer access required.", 403
    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400

    action = flask.request.form.get("action", "")
    with get_db() as db:
        campaign = db.execute(
            "SELECT status, payment_status FROM ad_campaigns WHERE id = ?",
            (campaign_id,),
        ).fetchone()
        if campaign is None:
            return "Campaign not found.", 404
        if campaign["status"] != "pending_review":
            flask.flash("Only pending campaigns can be reviewed.")
            return flask.redirect(flask.url_for("ad_campaign_review"))

        if action == "mark_paid":
            payment_reference = flask.request.form.get(
                "payment_reference", ""
            ).strip()
            if not payment_reference or len(payment_reference) > 200:
                flask.flash(
                    "Enter a payment reference of 1 to 200 characters."
                )
                return flask.redirect(flask.url_for("ad_campaign_review"))
            db.execute(
                """
                UPDATE ad_campaigns
                SET payment_status = 'paid', payment_reference = ?
                WHERE id = ? AND status = 'pending_review'
                """,
                (payment_reference, campaign_id),
            )
            flask.flash("External payment recorded for the campaign.")
        elif action == "approve":
            if campaign["payment_status"] != "paid":
                flask.flash(
                    "Record and verify external payment before approval."
                )
                return flask.redirect(flask.url_for("ad_campaign_review"))
            db.execute(
                """
                UPDATE ad_campaigns
                SET status = 'approved', reviewed_at = CURRENT_TIMESTAMP
                WHERE id = ? AND status = 'pending_review'
                    AND payment_status = 'paid'
                """,
                (campaign_id,),
            )
            flask.flash(
                "Campaign approved. It will be shown to free members during "
                "its scheduled dates."
            )
        elif action == "reject":
            db.execute(
                """
                UPDATE ad_campaigns
                SET status = 'rejected', reviewed_at = CURRENT_TIMESTAMP
                WHERE id = ? AND status = 'pending_review'
                """,
                (campaign_id,),
            )
            flask.flash("Campaign request rejected.")
        else:
            flask.flash("Choose a valid campaign review action.")

    return flask.redirect(flask.url_for("ad_campaign_review"))


@app.route("/profile", methods=["GET"])
def profile():
    viewer_id = get_viewer_id()
    user_id = flask.session.get("user_id")
    user = None
    premium_status = _premium_status(user_id)
    settings_preferences = {
        "theme": flask.session.get("theme", "system"),
        "save_history": flask.session.get("save_history", True),
    }

    with get_db() as conn:
        videos = conn.execute(
            """
            SELECT id, title, filename FROM videos
            WHERE user_id = ? ORDER BY id DESC
            """,
            (user_id if user_id is not None else -1,),
        ).fetchall()
        saved_videos = conn.execute(
            """
            SELECT videos.id, videos.title, videos.filename
            FROM videos
            JOIN video_saves ON video_saves.video_id = videos.id
            WHERE video_saves.viewer_id = ?
            ORDER BY video_saves.created_at DESC
            """,
            (viewer_id,)
        ).fetchall()

        if user_id is not None:
            user = conn.execute(
                "SELECT id, username, email FROM users WHERE id = ?",
                (user_id,)
            ).fetchone()
            saved_preferences = conn.execute(
                """
                SELECT theme, save_history FROM user_preferences
                WHERE user_id = ?
                """,
                (user_id,),
            ).fetchone()
            if saved_preferences is not None:
                settings_preferences = {
                    "theme": saved_preferences["theme"],
                    "save_history": bool(saved_preferences["save_history"]),
                }
            ad_campaigns = conn.execute(
                """
                SELECT id, campaign_name, advertiser_name, category,
                       description, destination_url, currency, amount_minor,
                       payment_status, status, desired_start_date,
                       desired_end_date, created_at
                FROM ad_campaigns
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT 50
                """,
                (user_id,),
            ).fetchall()
        else:
            ad_campaigns = []

        uploaded_count = conn.execute(
            "SELECT COUNT(*) FROM videos WHERE user_id = ?",
            (user_id,) if user_id is not None else (-1,)
        ).fetchone()[0] if user_id is not None else 0

        total_likes = conn.execute(
            "SELECT COUNT(*) FROM video_likes WHERE viewer_id = ?",
            (viewer_id,)
        ).fetchone()[0]

        total_comments = conn.execute(
            "SELECT COUNT(*) FROM video_comments WHERE viewer_id = ?",
            (viewer_id,)
        ).fetchone()[0]

    return flask.render_template(
        "profile.html",
        videos=videos,
        saved_videos=saved_videos,
        user=user,
        uploaded_count=uploaded_count,
        total_saved=len(saved_videos),
        total_likes=total_likes,
        total_comments=total_comments,
        ad_campaigns=ad_campaigns,
        is_ad_reviewer=_is_ad_reviewer(),
        premium_status=premium_status,
        csrf_token=_csrf_token(),
        settings_preferences=settings_preferences,
        settings_user_signed_in=user_id is not None,
        active_tab=(
            flask.request.args.get("tab")
            if flask.request.args.get("tab") in {"profile", "downloads", "settings"}
            else "profile"
        ),
    )

@app.route('/login', methods=['GET', 'POST'])
def login():
    if flask.request.method == 'GET':
        return flask.render_template(
            'login.html',
            csrf_token=_csrf_token()
        )
    if not _valid_csrf_token():
        return flask.render_template(
            "login.html",
            error="Your form session expired. Reload the page and try again.",
            csrf_token=_csrf_token(),
        ), 400

    email = flask.request.form.get('email', '').strip().lower()
    password = flask.request.form.get('password', '')

    if not email or not password:
        return flask.render_template(
            'login.html',
            error='Enter your email and password.',
            csrf_token=_csrf_token()
        ), 400

    with get_db() as conn:
        user = conn.execute(
            """
            SELECT users.id, users.password_hash,
                   user_preferences.theme, user_preferences.save_history
            FROM users
            LEFT JOIN user_preferences ON user_preferences.user_id = users.id
            WHERE email = ?
            """,
            (email,)
        ).fetchone()

    if user is None or not verify_password(
        user['password_hash'], password
    ):
        return flask.render_template(
            'login.html',
            error='Invalid email or password.',
            csrf_token=_csrf_token()
        ), 401

    # Permanent login session
    flask.session.clear()
    flask.session.permanent = True
    flask.session['user_id'] = user['id']
    flask.session["theme"] = user["theme"] or "system"
    flask.session["save_history"] = (
        bool(user["save_history"])
        if user["save_history"] is not None else True
    )

    return flask.redirect(flask.url_for('profile'))


@app.route("/community-guidelines")
def community_guidelines():
    return flask.render_template(
        "community_guidelines.html",
        policy_version=POLICY_VERSION,
    )


@app.route("/privacy-policy")
def privacy_policy():
    return flask.render_template(
        "privacy_policy.html",
        policy_version=POLICY_VERSION,
    )

@app.route("/terms-and-conditions")
def terms_conditions():
    return flask.render_template(
        "terms_conditions.html",
        policy_version=POLICY_VERSION,
    )


@app.route("/accept-terms", methods=["GET", "POST"])
def accept_terms():
    user_id = flask.session.get("user_id")
    if user_id is None:
        return flask.redirect(flask.url_for("login"))

    if flask.request.method == "POST":
        if not _valid_csrf_token():
            return "Invalid form token. Reload the page and try again.", 400
        if flask.request.form.get("policy_version") != POLICY_VERSION:
            flask.flash("The policies have changed. Review the current versions and try again.")
            return flask.render_template(
                "accept_terms.html",
                policy_version=POLICY_VERSION,
                csrf_token=_csrf_token(),
            ), 409
        if flask.request.form.get("accept_terms") != "yes":
            flask.flash("You must accept the Terms and Conditions and Privacy Policy to continue.")
            return flask.render_template(
                "accept_terms.html",
                policy_version=POLICY_VERSION,
                csrf_token=_csrf_token(),
            ), 400

        with get_db() as db:
            user = db.execute(
                "SELECT 1 FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if user is None:
                flask.session.clear()
                return flask.redirect(flask.url_for("login"))
            db.execute(
                """
                INSERT OR IGNORE INTO terms_acceptances
                    (user_id, policy_version)
                VALUES (?, ?)
                """,
                (user_id, POLICY_VERSION),
            )

        flask.session["accepted_policy_version"] = POLICY_VERSION
        flask.flash("Your acceptance has been recorded.")
        return flask.redirect(flask.url_for("profile"))

    return flask.render_template(
        "accept_terms.html",
        policy_version=POLICY_VERSION,
        csrf_token=_csrf_token(),
    )


@app.route('/register', methods=['GET', 'POST'])
def register():
    if flask.request.method == "POST":
        if not _valid_csrf_token():
            return flask.render_template(
                "register.html",
                error="Your form session expired. Reload the page and try again.",
                csrf_token=_csrf_token(),
            ), 400

        username = flask.request.form.get("username", "").strip()
        email = flask.request.form.get("email", "").strip().lower()
        password = flask.request.form.get("password", "")
        confirm_password = flask.request.form.get("confirm_password", "")

        if flask.request.form.get("accept_terms") != "yes":
            return flask.render_template(
                "register.html",
                error="You must accept the Terms and Conditions and Privacy Policy to create an account.",
                csrf_token=_csrf_token(),
            ), 400

        if len(username) < 3 or len(username) > 50:
            return flask.render_template(
                "register.html",
                error="Username must be between 3 and 50 characters long.",
                csrf_token=_csrf_token(),
            ), 400

        if not email or len(email) > 254 or '@' not in email:
            return flask.render_template(
                "register.html",
                error="Please enter a valid email address of 254 characters or fewer.",
                csrf_token=_csrf_token(),
            ), 400

        if len(password) < 8 or len(password) > 1024:
            return flask.render_template(
                "register.html",
                error="Password must be between 8 and 1024 characters long.",
                csrf_token=_csrf_token(),
            ), 400

        if password != confirm_password:
            return flask.render_template(
                "register.html",
                error="Passwords do not match.",
                csrf_token=_csrf_token(),
            ), 400

        with get_db() as conn:
            existing_user = conn.execute(
                "SELECT id FROM users WHERE email = ? OR username = ?",
                (email, username)
            ).fetchone()
            if existing_user is not None:
                return flask.render_template(
                    "register.html",
                    error="An account with that email or username already exists.",
                    csrf_token=_csrf_token(),
                ), 409

            password_hash = hash_password(password)
            user_id = conn.execute(
                "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
                (username, email, password_hash)
            ).lastrowid
            conn.execute(
                """
                INSERT INTO terms_acceptances (user_id, policy_version)
                VALUES (?, ?)
                """,
                (user_id, POLICY_VERSION),
            )

      # Keep newly registered user signed in
            flask.session.clear()
            flask.session.permanent = True
            flask.session["user_id"] = user_id
            flask.session["accepted_policy_version"] = POLICY_VERSION

            flask.flash("Account created successfully.")
            return flask.redirect(flask.url_for("profile"))

    return flask.render_template(
        'register.html',
        csrf_token=_csrf_token(),
    )


@app.route('/logout', methods=['POST'])
def logout():
    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400
    flask.session.clear()
    flask.flash("You have been signed out.")
    return flask.redirect(flask.url_for('home'))

@app.route('/profile/password', methods=['POST'])
def update_profile_password():
    if not flask.session.get("user_id"):
        return flask.redirect(flask.url_for('login'))
    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400

    current_password = flask.request.form.get("current_password", "")
    new_password = flask.request.form.get("new_password", "")
    confirm_password = flask.request.form.get("confirm_password", "")

    if len(new_password) < 8 or len(new_password) > 1024:
        flask.flash("New password must be between 8 and 1024 characters.")
        return flask.redirect(flask.url_for("profile"))

    if new_password != confirm_password:
        flask.flash("New password and confirmation do not match.")
        return flask.redirect(flask.url_for('profile'))

    with get_db() as conn:
        user = conn.execute(
            "SELECT password_hash FROM users WHERE id = ?",
            (flask.session["user_id"],)
        ).fetchone()

    if user is None or not verify_password(user["password_hash"], current_password):
        flask.flash("Current password is incorrect.")
        return flask.redirect(flask.url_for('profile'))

    with get_db() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(new_password), flask.session["user_id"])
        )

    flask.flash("Password updated successfully.")
    return flask.redirect(flask.url_for('profile'))

@app.route("/download/<int:video_id>")
def download_video(video_id):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        video = conn.execute(
            "SELECT filename FROM videos WHERE id = ?",
            (video_id,)
        ).fetchone()

    if video is None:
        return "Video not found", 404

    return send_from_directory(
        UPLOAD_DIR,
        video["filename"],
        as_attachment=True
    )


def get_viewer_id():
    """Return a stable action identity for this user or browser session."""
    user_id = flask.session.get("user_id")
    if user_id is not None:
        return f"user:{user_id}"

    viewer_id = flask.session.get("viewer_id")
    if not isinstance(viewer_id, str) or not viewer_id:
        viewer_id = secrets.token_urlsafe(32)
        flask.session["viewer_id"] = viewer_id
    return f"guest:{viewer_id}"


def render_page(page, page_title, **kwargs):
    canonical_url = kwargs.pop("canonical_url", None)
    return flask.render_template_string(
        PAGE,
        page=page,
        page_title=page_title,
        canonical_url=canonical_url,
        q=flask.request.args.get("q", ""),
        csrf_token=_csrf_token(),
        **kwargs
    )


def _record_immediate_violation(user_id):
    files_to_remove = []
    with get_db() as db:
        channel = db.execute(
            "SELECT blocked_at FROM channel_moderation WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if channel is not None and channel["blocked_at"]:
            return 3, True

        strike_count, blocked = _record_channel_strike(db, user_id)
        if blocked:
            files_to_remove = _remove_channel_videos(db, user_id)

    _delete_upload_files(*files_to_remove)
    app.logger.warning(
        "Removed explicit thumbnail upload for user %s (strike %s/3).",
        user_id,
        strike_count,
    )
    return strike_count, blocked


def _start_video_review(
    video,
    title,
    description,
    destination,
    category="",
    thumbnail=None,
):
    user_id = flask.session.get("user_id")

    if user_id is None:
        raise PermissionError("Please sign in before uploading a video.")

    if not video or not video.filename:
        raise VideoUploadValidationError("Please select a video.")

    # Check moderation configuration
    if os.environ.get("MEUTUBE_MODERATION_WORKER") != "1":
        raise video_moderation.ModerationConfigurationError(
            "Video moderation is not enabled. "
            "Please configure the moderation worker."
        )

    # Validate video extension
    safe_video_name = secure_filename(video.filename)
    video_extension = Path(safe_video_name).suffix.lower()

    allowed_video_extensions = ALLOWED_VIDEO_EXTENSIONS

    if video_extension not in allowed_video_extensions:
        raise VideoUploadValidationError(
            "Supported formats: MP4, WEBM, OGG, MOV, AVI, MKV, FLV, WMV, 3GP, M4V, MPEG, MPG and TS."
        )

    # Maximum video size: 500 MB
    MAX_VIDEO_SIZE = 5 * 1024 * 1024 * 1024

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4().hex}{video_extension}"
    video_path = UPLOAD_DIR / filename

    thumbnail_filename = None
    thumbnail_path = None

    staged_object = f"pending/{uuid.uuid4().hex}{video_extension}"
    staged = False

    try:
        # Save video temporarily
        video.save(video_path)

        if not video_path.exists() or video_path.stat().st_size == 0:
            raise VideoUploadValidationError(
                "The uploaded video is empty."
            )

        if video_path.stat().st_size > MAX_VIDEO_SIZE:
            raise VideoUploadValidationError(
                "Video size must be 5 GB or smaller."
            )

        # Process thumbnail if provided
        if thumbnail and thumbnail.filename:
            safe_thumbnail_name = secure_filename(thumbnail.filename)
            thumbnail_extension = Path(
                safe_thumbnail_name
            ).suffix.lower()

            if thumbnail_extension not in {
                ".jpg", ".jpeg", ".png", ".webp"
            }:
                raise VideoUploadValidationError(
                    "Thumbnail must be JPG, JPEG, PNG or WEBP."
                )

            thumbnail_filename = (
                f"{uuid.uuid4().hex}{thumbnail_extension}"
            )

            thumbnail_path = UPLOAD_DIR / thumbnail_filename
            thumbnail.save(thumbnail_path)

            if thumbnail_path.stat().st_size > 10 * 1024 * 1024:
                raise VideoUploadValidationError(
                    "Thumbnail must be 10 MB or smaller."
                )

            if video_moderation.thumbnail_contains_explicit_content(
                thumbnail_path
            ):
                strike_count, blocked = _record_immediate_violation(
                    user_id
                )

                raise VideoUploadValidationError(
                    "Thumbnail was rejected by safety review. "
                    f"Strike {strike_count} of 3."
                    + (
                        " This channel has been blocked."
                        if blocked else ""
                    )
                )

        # Upload video to moderation storage
        operation_name = video_moderation.upload_for_moderation(
            str(video_path),
            staged_object,
        )

        staged = True

        # Save moderation job in SQLite
        job_id = uuid.uuid4().hex

        with get_db() as db:
            db.execute(
                """
                INSERT INTO video_moderation_jobs
                    (
                        id,
                        user_id,
                        title,
                        description,
                        category,
                        destination,
                        filename,
                        thumbnail,
                        staged_object,
                        operation_name
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    user_id,
                    title,
                    description,
                    category,
                    destination,
                    filename,
                    thumbnail_filename,
                    staged_object,
                    operation_name,
                ),
            )

        return job_id

    except Exception:
        # Remove staged cloud video if upload setup failed
        if staged:
            try:
                video_moderation.delete_staged_video(staged_object)
            except Exception:
                app.logger.exception(
                    "Could not remove staged moderation video."
                )

        # Remove temporary local files
        _delete_upload_files(filename, thumbnail_filename)

        raise


def _moderation_page(job_id):
    return flask.render_template_string(
        """
        <!doctype html>
        <html lang="en">
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Video review - Meu Play</title>
        <body style="font-family:Arial,sans-serif;max-width:640px;margin:48px auto;padding:0 16px">
          <h1>Video safety review</h1>
          <p id="review-status" role="status">Your video is being checked before it is published.</p>
          <p><a href="/">Return to Meu Play</a></p>
          <script>
            const statusUrl = {{ status_url|tojson }};
            const statusText = document.getElementById("review-status");
            async function checkReview() {
              try {
                const response = await fetch(statusUrl, {credentials: "same-origin"});
                if (!response.ok) {
                  statusText.textContent = response.status === 403
                    ? "This channel has been blocked."
                    : "Could not check the review status. Please refresh later.";
                  return;
                }
                const result = await response.json();
                if (result.status === "pending") {
                  setTimeout(checkReview, 4000);
                } else if (result.status === "approved") {
                  statusText.textContent = "Review passed. Your video is now published.";
                } else if (result.status === "rejected") {
                  statusText.textContent = result.blocked
                    ? "The video was removed and this channel has been blocked."
                    : `The video was removed. Strike ${result.strike_count} of 3.`;
                } else {
                  statusText.textContent = "The video could not be verified and was not published. Please try again later.";
                }
              } catch (_error) {
                statusText.textContent = "Review status is temporarily unavailable. Please refresh later.";
              }
            }
            checkReview();
          </script>
        </body>
        </html>
        """,
        status_url=flask.url_for("moderation_status", job_id=job_id),
    )


@app.route("/moderation/<job_id>")
def moderation_review_page(job_id):
    if not flask.session.get("user_id"):
        return flask.redirect(flask.url_for("login"))
    return _moderation_page(job_id)


@app.route("/moderation-status/<job_id>")
def moderation_status(job_id):
    user_id = flask.session.get("user_id")
    if user_id is None:
        return flask.jsonify({"error": "Sign in required."}), 401

    with get_db() as db:
        job = db.execute(
            """
            SELECT status FROM video_moderation_jobs
            WHERE id = ? AND user_id = ?
            """,
            (job_id, user_id),
        ).fetchone()
        if job is None:
            return flask.jsonify({"error": "Review not found."}), 404
        channel = db.execute(
            """
            SELECT strike_count, blocked_at FROM channel_moderation
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

    return flask.jsonify(
        {
            "status": job["status"],
            "strike_count": channel["strike_count"] if channel else 0,
            "blocked": bool(channel and channel["blocked_at"]),
        }
    )


@app.route("/")
def home():
    q = flask.request.args.get("q", "").strip()[:120]
    category = flask.request.args.get("category", "").strip().lower()
    collection = flask.request.args.get("collection", "").strip().lower()
    sort = flask.request.args.get("sort", "newest").strip().lower()
    period = flask.request.args.get("period", "any").strip().lower()
    viewer_id = get_viewer_id()
    category_terms = {
        "music": ("music", "song", "audio", "concert", "singer"),
        "gaming": ("game", "gaming", "playthrough", "esports"),
        "movies": ("movie", "film", "cinema", "trailer"),
        "technology": ("technology", "tech", "software", "computer", "gadget"),
        "education": ("education", "learn", "tutorial", "course", "study"),
        "comedy": ("comedy", "funny", "humor", "stand-up"),
        "sports": ("sport", "cricket", "football", "basketball", "match"),
        "news": ("news", "headline", "current affairs"),
        "entertainment": ("dance", "fun", "entertainment"),
    }
    if category not in category_terms:
        category = ""
    if collection not in {"liked", "history"}:
        collection = ""
    sort_options = {
        "newest": "videos.created_at DESC, videos.id DESC",
        "oldest": "videos.created_at ASC, videos.id ASC",
        "views": "view_count DESC, videos.id DESC",
        "likes": "like_count DESC, videos.id DESC",
    }
    if sort not in sort_options:
        sort = "newest"
    period_conditions = {
        "today": "date(videos.created_at) = date('now')",
        "week": "date(videos.created_at) >= date('now', '-7 days')",
        "month": "date(videos.created_at) >= date('now', '-30 days')",
    }
    if period not in {"any", *period_conditions}:
        period = "any"

    conditions = []
    parameters = [viewer_id, viewer_id, viewer_id, viewer_id]
    if q:
        conditions.append(
            "(videos.title LIKE ? OR videos.description LIKE ? "
            "OR videos.category LIKE ? "
            "OR users.username LIKE ?)"
        )
        parameters.extend((f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%"))

    if category in category_terms:
        terms = category_terms[category]
        conditions.append(
            "(" + " OR ".join(
                "(LOWER(videos.title || ' ' || videos.description || ' ' "
                "|| videos.category) LIKE ?)"
                for _ in terms
            ) + ")"
        )
        parameters.extend(f"%{term}%" for term in terms)

    if period in period_conditions:
        conditions.append(period_conditions[period])

    if collection == "liked":
        conditions.append(
            "EXISTS (SELECT 1 FROM video_likes "
            "WHERE video_likes.video_id = videos.id "
            "AND video_likes.viewer_id = ?)"
        )
        parameters.append(viewer_id)
    elif collection == "history":
        conditions.append(
            "EXISTS (SELECT 1 FROM video_views "
            "WHERE video_views.video_id = videos.id "
            "AND video_views.viewer_id = ?)"
        )
        parameters.append(viewer_id)

    where_clause = " AND ".join(conditions) if conditions else "1 = 1"
    video_select = """
        SELECT videos.*, users.username AS uploader,
               (SELECT COUNT(*) FROM video_views
                WHERE video_views.video_id = videos.id) AS view_count,
               (SELECT COUNT(*) FROM video_likes
                WHERE video_likes.video_id = videos.id) AS like_count,
               (SELECT COUNT(*) FROM video_comments
                WHERE video_comments.video_id = videos.id) AS comment_count,
               EXISTS(
                   SELECT 1 FROM video_likes
                   WHERE video_likes.video_id = videos.id
                     AND video_likes.viewer_id = ?
               ) AS liked,
               EXISTS(
                   SELECT 1 FROM video_saves
                   WHERE video_saves.video_id = videos.id
                     AND video_saves.viewer_id = ?
               ) AS saved,
               COALESCE((
                   SELECT position_seconds FROM video_views
                   WHERE video_views.video_id = videos.id
                     AND video_views.viewer_id = ?
               ), 0) AS resume_seconds,
               COALESCE((
                   SELECT duration_seconds FROM video_views
                   WHERE video_views.video_id = videos.id
                     AND video_views.viewer_id = ?
               ), 0) AS resume_duration
        FROM videos
        LEFT JOIN users ON users.id = videos.user_id
    """

    if collection == "history" and sort in {"newest", "oldest"}:
        direction = "ASC" if sort == "oldest" else "DESC"
        order_clause = (
            "(SELECT MAX(viewed_at) FROM video_views "
            "WHERE video_views.video_id = videos.id "
            "AND video_views.viewer_id = ?) " + direction
        )
        parameters.append(viewer_id)
    else:
        order_clause = sort_options[sort]

    with get_db() as db:
        videos = db.execute(
            f"{video_select} WHERE {where_clause} "
            f"ORDER BY {order_clause}",
            parameters,
        ).fetchall()
        recent_videos = db.execute(
            f"{video_select} "
            "WHERE EXISTS (SELECT 1 FROM video_views "
            "WHERE video_views.video_id = videos.id "
            "AND video_views.viewer_id = ?) "
            "AND NOT EXISTS (SELECT 1 FROM video_views "
            "WHERE video_views.video_id = videos.id "
            "AND video_views.viewer_id = ? "
            "AND video_views.completed = 1) "
            "ORDER BY (SELECT MAX(viewed_at) FROM video_views "
            "WHERE video_views.video_id = videos.id "
            "AND video_views.viewer_id = ?) DESC LIMIT 8",
            (
                viewer_id,
                viewer_id,
                viewer_id,
                viewer_id,
                viewer_id,
                viewer_id,
                viewer_id,
            ),
        ).fetchall()
        user = None
        if flask.session.get("user_id") is not None:
            user = db.execute(
                "SELECT username FROM users WHERE id = ?",
                (flask.session["user_id"],),
            ).fetchone()

    def prepare_video(row):
        video = dict(row)
        searchable_text = (
            f"{video['title']} {video['description']} {video['category']}"
        ).lower()
        video["categories"] = [
            name for name, terms in category_terms.items()
            if any(term in searchable_text for term in terms)
        ]
        return video

    prepared_videos = [prepare_video(row) for row in videos]
    prepared_recent_videos = [
        prepare_video(row) for row in recent_videos
    ]

    def matching_category(name):
        return [
            video for video in prepared_videos
            if name in video["categories"]
        ][:8]

    trending_videos = sorted(
        prepared_videos,
        key=lambda video: (video["view_count"], video["id"]),
        reverse=True,
    )[:8]
    popular_videos = sorted(
        prepared_videos,
        key=lambda video: (video["like_count"], video["id"]),
        reverse=True,
    )[:8]

    return flask.render_template(
        "homepage.html",
        videos=prepared_videos,
        trending_videos=trending_videos,
        popular_videos=popular_videos,
        recent_videos=prepared_recent_videos,
        music_videos=[
            video for video in prepared_videos
            if "music" in video["categories"]
            or "entertainment" in video["categories"]
        ][:8],
        gaming_videos=matching_category("gaming"),
        education_videos=matching_category("education"),
        q=q,
        category=category,
        collection=collection,
        sort=sort,
        period=period,
        user_username=user["username"] if user else "",
        csrf_token=_csrf_token(),
    )


@app.route("/upload", methods=["GET", "POST"])
def upload():
    if not flask.session.get("user_id"):
        return flask.redirect(flask.url_for("login"))

    if flask.request.method == "GET":
        return render_page(
            "upload",
            "Upload",
            max_video_batch_size=MAX_VIDEO_BATCH_SIZE,
        )

    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400

    title = flask.request.form.get("title", "").strip()
    description = flask.request.form.get("description", "").strip()

    if not title or len(title) > 200:
        flask.flash("Enter a title of 1 to 200 characters.")
        return flask.redirect(flask.url_for("upload"))

    if len(description) > 5000:
        flask.flash("Description must be 5000 characters or fewer.")
        return flask.redirect(flask.url_for("upload"))

    try:
        files = _validated_video_files(flask.request.files.getlist("video"))
    except VideoUploadValidationError as error:
        return str(error), 400

    jobs, failures = _queue_video_uploads(
        files,
        title,
        description,
        "videos",
    )
    if len(files) == 1 and jobs:
        return flask.redirect(
            flask.url_for("moderation_review_page", job_id=jobs[0]["id"])
        )
    if len(files) == 1 and not failures:
        return flask.redirect(flask.url_for("home"))
    return _upload_results_response(jobs, failures)

@app.route("/videos")
def show_videos():
    conn = database.get_db_connection()

    try:
        videos = conn.execute(
            "SELECT * FROM videos"
        ).fetchall()

        return {
            "videos": [dict(video) for video in videos]
        }
    finally:
        conn.close()

@app.route("/watch/<int:video_id>")
def watch(video_id):
    viewer_id = get_viewer_id()
    with get_db() as db:
        video = db.execute(
            """
            SELECT videos.*, users.username AS uploader
            FROM videos
            LEFT JOIN users ON users.id = videos.user_id
            WHERE videos.id = ?
            """,
            (video_id,)
        ).fetchone()
        if video is None:
            return "Video not found", 404

        if flask.session.get("save_history", True):
            db.execute(
                """
                INSERT OR IGNORE INTO video_views (video_id, viewer_id)
                VALUES (?, ?)
                """,
                (video_id, viewer_id)
            )
        view_count = db.execute(
            "SELECT COUNT(*) FROM video_views WHERE video_id = ?",
            (video_id,)
        ).fetchone()[0]
        like_count = db.execute(
            "SELECT COUNT(*) FROM video_likes WHERE video_id = ?",
            (video_id,)
        ).fetchone()[0]
        liked = db.execute(
            """
            SELECT 1 FROM video_likes
            WHERE video_id = ? AND viewer_id = ?
            """,
            (video_id, viewer_id)
        ).fetchone() is not None
        saved = db.execute(
            """
            SELECT 1 FROM video_saves
            WHERE video_id = ? AND viewer_id = ?
            """,
            (video_id, viewer_id)
        ).fetchone() is not None
        comments = db.execute(
            """
            SELECT display_name, comment, created_at
            FROM video_comments
            WHERE video_id = ?
            ORDER BY id DESC
            LIMIT 50
            """,
            (video_id,)
        ).fetchall()

    return render_page(
        "watch",
        video["title"],
        canonical_url=f"{CANONICAL_BASE_URL}/watch/{video_id}",
        video=video,
        view_count=view_count,
        like_count=like_count,
        liked=liked,
        saved=saved,
        comments=comments
    )


@app.route(
    "/api/videos/<int:video_id>/progress",
    methods=["GET", "POST"],
)
def video_progress(video_id):
    viewer_id = get_viewer_id()
    if flask.request.method == "POST" and not _request_csrf_valid():
        return flask.jsonify(
            error="Invalid form token. Reload the page and try again."
        ), 400

    with get_db() as db:
        video = db.execute(
            "SELECT id FROM videos WHERE id = ?",
            (video_id,),
        ).fetchone()
        if video is None:
            return flask.jsonify(error="Video not found."), 404

        if flask.request.method == "GET":
            progress = db.execute(
                """
                SELECT position_seconds, duration_seconds, completed
                FROM video_views
                WHERE video_id = ? AND viewer_id = ?
                """,
                (video_id, viewer_id),
            ).fetchone()
            return flask.jsonify(
                position_seconds=progress["position_seconds"] if progress else 0,
                duration_seconds=progress["duration_seconds"] if progress else 0,
                completed=bool(progress["completed"]) if progress else False,
                save_history=flask.session.get("save_history", True),
            )

        payload = flask.request.get_json(silent=True)
        position = payload.get("position_seconds") if isinstance(payload, dict) else None
        duration = payload.get("duration_seconds") if isinstance(payload, dict) else None
        if (
            isinstance(position, bool)
            or not isinstance(position, (int, float))
            or not math.isfinite(position)
            or isinstance(duration, bool)
            or not isinstance(duration, (int, float))
            or not math.isfinite(duration)
            or duration <= 0
            or duration > 7 * 24 * 60 * 60
            or position < 0
            or position > duration
        ):
            return flask.jsonify(
                error="Valid non-negative playback position and duration are required."
            ), 400

        if not flask.session.get("save_history", True):
            return flask.jsonify(saved=False, reason="history_disabled")

        completed = int(position / duration >= 0.95)
        db.execute(
            """
            INSERT INTO video_views
                (video_id, viewer_id, viewed_at, position_seconds,
                 duration_seconds, completed)
            VALUES (?, ?, CURRENT_TIMESTAMP, ?, ?, ?)
            ON CONFLICT(video_id, viewer_id) DO UPDATE SET
                viewed_at = CURRENT_TIMESTAMP,
                position_seconds = excluded.position_seconds,
                duration_seconds = excluded.duration_seconds,
                completed = excluded.completed
            """,
            (video_id, viewer_id, position, duration, completed),
        )

    return flask.jsonify(
        saved=True,
        position_seconds=position,
        duration_seconds=duration,
        completed=bool(completed),
    )


@app.route("/comment/<int:video_id>", methods=["POST"])
def add_video_comment(video_id):
    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400

    comment = flask.request.form.get("comment", "").strip()
    if not comment or len(comment) > 1000:
        flask.flash("Enter a comment of 1 to 1000 characters.")
        return_to = flask.request.form.get("return_to")
        if return_to == "mini":
            return flask.redirect(flask.url_for("mini_videos", _anchor=f"video-{video_id}"))
        if return_to == "home":
            return flask.redirect(flask.url_for("home", _anchor=f"video-{video_id}"))
        return flask.redirect(flask.url_for("watch", video_id=video_id))

    viewer_id = get_viewer_id()
    with get_db() as db:
        video_exists = db.execute(
            "SELECT 1 FROM videos WHERE id = ?",
            (video_id,)
        ).fetchone()
        if video_exists is None:
            return "Video not found", 404

        user_id = flask.session.get("user_id")
        user = None
        if user_id is not None:
            user = db.execute(
                "SELECT username FROM users WHERE id = ?",
                (user_id,)
            ).fetchone()
        display_name = user["username"] if user else "Guest"

        db.execute(
            """
            INSERT INTO video_comments
                (video_id, viewer_id, display_name, comment)
            VALUES (?, ?, ?, ?)
            """,
            (video_id, viewer_id, display_name, comment)
        )

    return_to = flask.request.form.get("return_to")
    if return_to == "mini":
        return flask.redirect(flask.url_for("mini_videos", _anchor=f"video-{video_id}"))
    if return_to == "home":
        return flask.redirect(flask.url_for("home", _anchor=f"video-{video_id}"))
    return flask.redirect(flask.url_for("watch", video_id=video_id))


@app.route("/like/<int:video_id>", methods=["POST"])
def toggle_video_like(video_id):
    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400

    viewer_id = get_viewer_id()
    with get_db() as db:
        video_exists = db.execute(
            "SELECT 1 FROM videos WHERE id = ?",
            (video_id,)
        ).fetchone()
        if video_exists is None:
            return "Video not found", 404

        existing_like = db.execute(
            """
            SELECT 1 FROM video_likes
            WHERE video_id = ? AND viewer_id = ?
            """,
            (video_id, viewer_id)
        ).fetchone()
        if existing_like:
            db.execute(
                "DELETE FROM video_likes WHERE video_id = ? AND viewer_id = ?",
                (video_id, viewer_id)
            )
        else:
            db.execute(
                """
                INSERT INTO video_likes (video_id, viewer_id)
                VALUES (?, ?)
                """,
                (video_id, viewer_id)
            )

    return_to = flask.request.form.get("return_to")
    if return_to == "mini":
        return flask.redirect(flask.url_for("mini_videos", _anchor=f"video-{video_id}"))
    if return_to == "home":
        return flask.redirect(flask.url_for("home", _anchor=f"video-{video_id}"))
    return flask.redirect(flask.url_for("watch", video_id=video_id))


@app.route("/save/<int:video_id>", methods=["POST"])
def toggle_video_save(video_id):
    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400

    viewer_id = get_viewer_id()
    with get_db() as db:
        video_exists = db.execute(
            "SELECT 1 FROM videos WHERE id = ?",
            (video_id,)
        ).fetchone()
        if video_exists is None:
            return "Video not found", 404

        existing_save = db.execute(
            """
            SELECT 1 FROM video_saves
            WHERE video_id = ? AND viewer_id = ?
            """,
            (video_id, viewer_id)
        ).fetchone()
        if existing_save:
            db.execute(
                "DELETE FROM video_saves WHERE video_id = ? AND viewer_id = ?",
                (video_id, viewer_id)
            )
        else:
            db.execute(
                """
                INSERT INTO video_saves (video_id, viewer_id)
                VALUES (?, ?)
                """,
                (video_id, viewer_id)
            )

    return_to = flask.request.form.get("return_to")
    if return_to == "mini":
        return flask.redirect(flask.url_for("mini_videos", _anchor=f"video-{video_id}"))
    if return_to == "home":
        return flask.redirect(flask.url_for("home", _anchor=f"video-{video_id}"))
    if return_to == "watch_later":
        return flask.redirect(flask.url_for("watch_later"))
    return flask.redirect(flask.url_for("watch", video_id=video_id))


@app.route("/report/<int:video_id>", methods=["POST"])
def report_video(video_id):
    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400

    valid_reasons = {"spam", "harmful", "copyright", "other"}
    return_to_mini = flask.request.form.get("return_to") == "mini"

    def report_redirect():
        if return_to_mini:
            return flask.redirect(
                flask.url_for("mini_videos", _anchor=f"video-{video_id}")
            )
        if flask.request.form.get("return_to") == "home":
            return flask.redirect(
                flask.url_for("home", _anchor=f"video-{video_id}")
            )
        return flask.redirect(flask.url_for("watch", video_id=video_id))

    reason = flask.request.form.get("reason", "").strip()
    details = flask.request.form.get("details", "").strip()
    if reason not in valid_reasons or len(details) > 1000:
        flask.flash("Choose a valid report reason and keep details under 1000 characters.")
        return report_redirect()

    with get_db() as db:
        video_exists = db.execute(
            "SELECT 1 FROM videos WHERE id = ?",
            (video_id,)
        ).fetchone()
        if video_exists is None:
            return "Video not found", 404

        db.execute(
            """
            INSERT INTO video_reports (video_id, viewer_id, reason, details)
            VALUES (?, ?, ?, ?)
            """,
            (video_id, get_viewer_id(), reason, details)
        )

    flask.flash("Thank you. Your report has been submitted for review.")
    return report_redirect()


@app.route("/uploads/<path:filename>")
def serve_video(filename):
    return flask.send_from_directory(
        UPLOAD_DIR,
        filename,
        as_attachment=False
    )


@app.errorhandler(413)
def too_large(_error):
    flask.flash("File is too large. Maximum upload size is 5 GB.")
    return flask.redirect(flask.url_for("upload"))


@app.route("/settings")
def settings():
    return flask.redirect(flask.url_for("profile", tab="settings"))

@app.route("/watch-later")
def watch_later():
    viewer_id = get_viewer_id()
    with get_db() as db:
        saved_videos = db.execute(
            """
            SELECT videos.id, videos.title, videos.filename
            FROM videos
            JOIN video_saves ON video_saves.video_id = videos.id
            WHERE video_saves.viewer_id = ?
            ORDER BY video_saves.created_at DESC
            """,
            (viewer_id,)
        ).fetchall()

    return flask.render_template(
        "watch_later.html",
        saved_videos=saved_videos,
        csrf_token=_csrf_token()
    )


@app.route("/downloads")
def downloads():
    return flask.redirect(flask.url_for("profile", tab="downloads"))

@app.route("/mini-videos")
def mini_videos():
    viewer_id = get_viewer_id()
    current_user_id = flask.session.get("user_id")
    with get_db() as db:
        videos = db.execute(
            """
            SELECT videos.id, videos.title, videos.description,
                   videos.filename, videos.thumbnail, videos.created_at,
                   videos.user_id AS owner_id,
                   users.username AS creator_name,
                   COALESCE(mini_video_metadata.song_name, '') AS song_name,
                   COALESCE(mini_video_metadata.hashtags, '') AS hashtags,
                   (SELECT COUNT(*) FROM video_likes
                    WHERE video_likes.video_id = videos.id) AS like_count,
                   (SELECT COUNT(*) FROM video_views
                    WHERE video_views.video_id = videos.id) AS view_count,
                   (SELECT COUNT(*) FROM video_comments
                    WHERE video_comments.video_id = videos.id) AS comment_count,
                   EXISTS(
                       SELECT 1 FROM video_likes
                       WHERE video_likes.video_id = videos.id
                         AND video_likes.viewer_id = ?
                   ) AS liked,
                   EXISTS(
                       SELECT 1 FROM video_saves
                       WHERE video_saves.video_id = videos.id
                         AND video_saves.viewer_id = ?
                   ) AS saved
            FROM videos
            LEFT JOIN users ON users.id = videos.user_id
            LEFT JOIN mini_video_metadata
                ON mini_video_metadata.video_id = videos.id
            ORDER BY videos.id DESC
            LIMIT 8
            """,
            (viewer_id, viewer_id)
        ).fetchall()
        comments_by_video = {}
        for video in videos:
            comments_by_video[video["id"]] = db.execute(
                """
                SELECT display_name, comment, created_at
                FROM video_comments
                WHERE video_id = ?
                ORDER BY id DESC
                LIMIT 3
                """,
                (video["id"],)
            ).fetchall()
    return flask.render_template(
        "mini_videos.html",
        videos=videos,
        comments_by_video=comments_by_video,
        max_video_batch_size=MAX_VIDEO_BATCH_SIZE,
        current_user_id=current_user_id,
        csrf_token=_csrf_token(),
    )


@app.route("/mini-videos/upload", methods=["POST"])
def upload_mini_videos():
    if not flask.session.get("user_id"):
        return flask.redirect(flask.url_for("login"))
    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400

    title = flask.request.form.get("title", "").strip()
    description = flask.request.form.get("description", "").strip()
    if not title or len(title) > 200:
        return "Enter a title of 1 to 200 characters.", 400
    if len(description) > 5000:
        return "Description must be 5000 characters or fewer.", 400

    try:
        files = _validated_video_files(flask.request.files.getlist("video"))
    except VideoUploadValidationError as error:
        return str(error), 400

    jobs, failures = _queue_video_uploads(
        files,
        title,
        description,
        "videos",
    )
    if len(files) == 1 and jobs:
        return flask.redirect(
            flask.url_for("moderation_review_page", job_id=jobs[0]["id"])
        )
    if len(files) == 1 and not failures:
        return flask.redirect(flask.url_for("mini_videos"))
    return _upload_results_response(jobs, failures)


@app.route("/mini-videos/<int:video_id>/metadata", methods=["POST"])
def update_mini_video_metadata(video_id):
    user_id = flask.session.get("user_id")
    if user_id is None:
        return flask.redirect(flask.url_for("login"))
    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400

    song_name = flask.request.form.get("song_name", "").strip()
    description = flask.request.form.get("description", "").strip()
    hashtags = flask.request.form.get("hashtags", "").strip()
    hashtag_items = re.findall(r"#[\w-]+", hashtags)

    if len(song_name) > 120 or len(description.split()) > 100:
        flask.flash("Song name must be 120 characters or less and description 100 words or less.")
        return flask.redirect(
            flask.url_for("mini_videos", _anchor=f"video-{video_id}")
        )
    if len(hashtag_items) > 5 or (hashtags and len(hashtag_items) != len(hashtags.split())):
        flask.flash("Enter up to 5 hashtags, each beginning with #.")
        return flask.redirect(
            flask.url_for("mini_videos", _anchor=f"video-{video_id}")
        )

    with get_db() as db:
        video = db.execute(
            "SELECT user_id FROM videos WHERE id = ?", (video_id,)
        ).fetchone()
        if video is None:
            return "Video not found", 404
        if video["user_id"] != user_id:
            return "You can only edit your own videos.", 403

        db.execute(
            "UPDATE videos SET description = ? WHERE id = ?",
            (description, video_id)
        )
        db.execute(
            """
            INSERT INTO mini_video_metadata (video_id, song_name, hashtags)
            VALUES (?, ?, ?)
            ON CONFLICT(video_id) DO UPDATE SET
                song_name = excluded.song_name,
                hashtags = excluded.hashtags
            """,
            (video_id, song_name, " ".join(hashtag_items))
        )

    flask.flash("Mini video details saved.")
    return flask.redirect(flask.url_for("mini_videos", _anchor=f"video-{video_id}"))


@app.route("/remake/<int:video_id>")
def remake_video(video_id):
    with get_db() as db:
        video = db.execute(
            "SELECT title, description FROM videos WHERE id = ?",
            (video_id,)
        ).fetchone()
    if video is None:
        return "Video not found", 404

    return render_page(
        "upload",
        "Remake video",
        upload_title=f"Remake: {video['title']}",
        upload_description=video["description"] or ""
    )


@app.route("/subscriptions")
def subscriptions():
    return flask.render_template("subscriptions.html")

@app.route("/homepage")
def homepage():
    return home()

@app.route("/you")
def you():
    return flask.redirect(flask.url_for("profile"))

ALLOWED_IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp"
}

@app.route("/create-video", methods=["GET", "POST"])
def create_video():
    if not flask.session.get("user_id"):
        return flask.redirect(flask.url_for("login"))

    if request.method == "GET":
        return flask.render_template(
            "create_video.html",
            csrf_token=_csrf_token(),
        )

    if not _valid_csrf_token():
        return "Invalid form token. Reload the page and try again.", 400

    title = flask.request.form.get("title", "").strip()
    description = flask.request.form.get("description", "").strip()
    category = flask.request.form.get("category", "").strip()
    videos = flask.request.files.getlist("video")
    thumbnail = flask.request.files.get("thumbnail")

    if not title or len(title) > 200 or not category or len(category) > 100:
        return "Please provide a title (up to 200 characters) and category (up to 100 characters).", 400
    if len(description) > 5000:
        return "Description must be 5000 characters or fewer.", 400

    if thumbnail and thumbnail.filename:
        image_ext = os.path.splitext(thumbnail.filename)[1].lower()
        if image_ext not in ALLOWED_IMAGE_EXTENSIONS:
            return "Unsupported thumbnail format.", 400
    else:
        image_ext = ""

    try:
        videos = _validated_video_files(videos)
    except VideoUploadValidationError as error:
        return str(error), 400

    if len(videos) > 1 and thumbnail and thumbnail.filename:
        return "Custom thumbnails are available for one video at a time.", 400

    try:
        jobs, failures = _queue_video_uploads(
            videos,
            title,
            description,
            "videos",
            category=category,
            thumbnail=thumbnail,
        )
    except VideoUploadValidationError as error:
        return str(error), 400
    if len(videos) == 1 and jobs:
        return flask.redirect(
            flask.url_for("moderation_review_page", job_id=jobs[0]["id"])
        )
    if len(videos) == 1 and not failures:
        return flask.redirect(flask.url_for("home"))
    return _upload_results_response(jobs, failures)

@app.route("/check_database")
def check_database_page():
    import sqlite3
    from pathlib import Path

    base_dir = Path(__file__).resolve().parent
    database_files = [
        DB_PATH,
        BACKUP_DB_PATH,
        RECOVERED_DB_PATH,
    ]

    results = []

    for db_path in database_files:
        if not db_path.exists():
            results.append(
                f"<p>{db_path.name}: File not found</p>"
            )
            continue

        try:
            with closing(sqlite3.connect(
                db_path.as_uri() + "?mode=ro",
                uri=True
            )) as connection:
                integrity = connection.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0]

            results.append(
                f"<p>{db_path.name}: {integrity}</p>"
            )
        except sqlite3.Error as error:
            results.append(
                f"<p>{db_path.name}: Error - {error}</p>"
            )

    return (
        "<h1>Meu Play Database Check</h1>"
        + "".join(results)
        + '<p><a href="/">Return to Home</a></p>'
    )

@app.route("/create", methods=["GET", "POST"])
def create():
    if flask.request.method == "POST":
        title = flask.request.form.get("title", "").strip()

        if not title:
            flash("Please enter a video title.", "error")
            return flask.redirect(flask.url_for("create"))

        flash("Your video details were submitted.", "success")
        return flask.redirect(flask.url_for("create"))

    return flask.render_template(
        "creator_studio.html",
        csrf_token=_csrf_token(),
        studio_signed_in=bool(flask.session.get("user_id")),
    )


STUDIO_VIDEO_EXTENSIONS = {".mp4", ".webm", ".ogg", ".mov"}
STUDIO_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
STUDIO_AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".m4a", ".aac"}
STUDIO_ASSET_LIMITS = {
    "video": 250 * 1024 * 1024,
    "image": 25 * 1024 * 1024,
    "audio": 50 * 1024 * 1024,
}
STUDIO_PROJECT_STATE_LIMIT = 500 * 1024
STUDIO_ASSET_DIR = DATA_DIR / "creator_studio"


def _studio_json_error(message, status):
    return flask.jsonify(error=message), status


def _studio_authenticated_user():
    user_id = flask.session.get("user_id")
    if user_id is None:
        return None
    try:
        return int(user_id)
    except (TypeError, ValueError):
        return None


def _studio_request_is_valid():
    expected = flask.session.get("csrf_token")
    supplied = flask.request.headers.get("X-CSRF-Token", "")
    return (
        isinstance(expected, str)
        and bool(supplied)
        and secrets.compare_digest(expected, supplied)
    )


def _studio_asset_response(asset, user_id):
    asset_path = (
        STUDIO_ASSET_DIR / str(user_id) / asset["filename"]
    ).resolve()
    owner_directory = (STUDIO_ASSET_DIR / str(user_id)).resolve()
    if asset_path.parent != owner_directory or not asset_path.is_file():
        return None
    return flask.send_file(
        asset_path,
        mimetype=asset["media_type"],
        as_attachment=False,
        download_name=asset["original_name"],
        conditional=True,
    )


class _StudioNoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def _studio_open_ai_request(ai_request):
    opener = build_opener(_StudioNoRedirectHandler())
    return opener.open(ai_request, timeout=30)


@app.route("/api/studio/projects", methods=["GET", "POST"])
def studio_projects():
    user_id = _studio_authenticated_user()
    if user_id is None:
        return _studio_json_error("Sign in to use Creator Studio.", 401)

    if flask.request.method == "GET":
        with get_db() as db:
            projects = db.execute(
                """
                SELECT id, title, created_at, updated_at
                FROM creator_projects
                WHERE user_id = ?
                ORDER BY updated_at DESC, id
                """,
                (user_id,),
            ).fetchall()
        return flask.jsonify(projects=[dict(project) for project in projects])

    if not _studio_request_is_valid():
        return _studio_json_error("Your session token expired. Reload and try again.", 400)
    if flask.request.content_length is not None and (
        flask.request.content_length > STUDIO_PROJECT_STATE_LIMIT + 16 * 1024
    ):
        return _studio_json_error("Project data is too large to save.", 413)

    payload = flask.request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _studio_json_error("A project payload is required.", 400)

    title = str(payload.get("title", "")).strip()
    state = payload.get("state", {})
    if not title or len(title) > 120:
        return _studio_json_error("Project title must be 1 to 120 characters.", 400)
    if not isinstance(state, dict):
        return _studio_json_error("Project state must be an object.", 400)

    try:
        state_json = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return _studio_json_error("Project state must contain valid JSON data.", 400)
    if len(state_json.encode("utf-8")) > STUDIO_PROJECT_STATE_LIMIT:
        return _studio_json_error("Project data is too large to save.", 413)

    asset_ids = state.get("asset_ids", [])
    if (
        not isinstance(asset_ids, list)
        or len(asset_ids) > 100
        or any(not isinstance(asset_id, str) or len(asset_id) > 64
               for asset_id in asset_ids)
        or len(set(asset_ids)) != len(asset_ids)
    ):
        return _studio_json_error("Project media references are invalid.", 400)

    project_id = payload.get("id")
    if project_id is not None and (
        not isinstance(project_id, str)
        or not re.fullmatch(r"[a-f0-9]{32}", project_id)
    ):
        return _studio_json_error("Project ID is invalid.", 400)
    project_id = project_id or uuid.uuid4().hex

    try:
        with get_db() as db:
            existing = db.execute(
                "SELECT id FROM creator_projects WHERE id = ? AND user_id = ?",
                (project_id, user_id),
            ).fetchone()
            if payload.get("id") and existing is None:
                return _studio_json_error("Project not found.", 404)

            if asset_ids:
                placeholders = ",".join("?" for _ in asset_ids)
                assets = db.execute(
                    f"""
                    SELECT id, project_id FROM creator_assets
                    WHERE user_id = ? AND id IN ({placeholders})
                    """,
                    (user_id, *asset_ids),
                ).fetchall()
                if len(assets) != len(asset_ids):
                    return _studio_json_error(
                        "One or more media files are unavailable to this account.",
                        404,
                    )
                if any(
                    asset["project_id"] not in (None, project_id)
                    for asset in assets
                ):
                    return _studio_json_error(
                        "Media already belongs to another project.",
                        409,
                    )

            if existing is None:
                db.execute(
                    """
                    INSERT INTO creator_projects (id, user_id, title, state_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (project_id, user_id, title, state_json),
                )
            else:
                db.execute(
                    """
                    UPDATE creator_projects
                    SET title = ?, state_json = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ? AND user_id = ?
                    """,
                    (title, state_json, project_id, user_id),
                )
            if asset_ids:
                db.execute(
                    "UPDATE creator_assets SET project_id = ? "
                    "WHERE user_id = ? AND id IN (" + placeholders + ")",
                    (project_id, user_id, *asset_ids),
                )
            db.execute(
                """
                UPDATE creator_assets SET project_id = NULL
                WHERE user_id = ? AND project_id = ?
                """
                + (
                    " AND id NOT IN (" + placeholders + ")"
                    if asset_ids
                    else ""
                ),
                (user_id, project_id, *asset_ids),
            )
    except sqlite3.Error:
        app.logger.exception("Could not save Creator Studio project.")
        return _studio_json_error("Could not save the project. Please try again.", 500)

    return flask.jsonify(id=project_id, title=title), 201 if existing is None else 200


@app.route("/api/studio/projects/<project_id>", methods=["GET"])
def studio_project(project_id):
    user_id = _studio_authenticated_user()
    if user_id is None:
        return _studio_json_error("Sign in to use Creator Studio.", 401)
    if not re.fullmatch(r"[a-f0-9]{32}", project_id):
        return _studio_json_error("Project not found.", 404)

    with get_db() as db:
        project = db.execute(
            """
            SELECT id, title, state_json, created_at, updated_at
            FROM creator_projects WHERE id = ? AND user_id = ?
            """,
            (project_id, user_id),
        ).fetchone()
        if project is None:
            return _studio_json_error("Project not found.", 404)
        assets = db.execute(
            """
            SELECT id, original_name, media_type, size_bytes
            FROM creator_assets
            WHERE project_id = ? AND user_id = ?
            ORDER BY created_at, id
            """,
            (project_id, user_id),
        ).fetchall()

    project_data = dict(project)
    try:
        project_data["state"] = json.loads(project_data.pop("state_json"))
    except (TypeError, ValueError):
        app.logger.error("Invalid saved state for Creator Studio project %s.", project_id)
        return _studio_json_error("Saved project data is invalid.", 500)
    project_data["assets"] = [
        {
            **dict(asset),
            "url": flask.url_for("studio_asset", asset_id=asset["id"]),
        }
        for asset in assets
    ]
    return flask.jsonify(project=project_data)


@app.route("/api/studio/assets", methods=["POST"])
def studio_upload_asset():
    user_id = _studio_authenticated_user()
    if user_id is None:
        return _studio_json_error("Sign in to use Creator Studio.", 401)
    if not _studio_request_is_valid():
        return _studio_json_error("Your session token expired. Reload and try again.", 400)

    media_files = flask.request.files.getlist("file")
    if len(media_files) != 1:
        return _studio_json_error("Choose one media file to upload at a time.", 400)
    media = media_files[0]
    if media is None or not media.filename:
        return _studio_json_error("Choose a media file to upload.", 400)

    original_name = secure_filename(media.filename)
    extension = Path(original_name).suffix.lower()
    if extension in STUDIO_VIDEO_EXTENSIONS:
        media_type = "video"
        mime_type = {
            ".mp4": "video/mp4",
            ".webm": "video/webm",
            ".ogg": "video/ogg",
            ".mov": "video/quicktime",
        }[extension]
    elif extension in STUDIO_IMAGE_EXTENSIONS:
        media_type = "image"
        mime_type = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
        }[extension]
    elif extension in STUDIO_AUDIO_EXTENSIONS:
        media_type = "audio"
        mime_type = {
            ".mp3": "audio/mpeg",
            ".wav": "audio/wav",
            ".ogg": "audio/ogg",
            ".m4a": "audio/mp4",
            ".aac": "audio/aac",
        }[extension]
    else:
        return _studio_json_error(
            "Unsupported file type. Use MP4, WebM, OGG, MOV, JPG, PNG, WebP, MP3, WAV, M4A or AAC.",
            400,
        )
    try:
        media.stream.seek(0, os.SEEK_END)
        size_bytes = media.stream.tell()
        media.stream.seek(0)
        header = media.stream.read(16)
        media.stream.seek(0)
    except (OSError, AttributeError):
        return _studio_json_error("Could not read the uploaded file.", 400)

    if size_bytes <= 0:
        return _studio_json_error("The selected file is empty.", 400)
    if size_bytes > STUDIO_ASSET_LIMITS[media_type]:
        limit_mb = STUDIO_ASSET_LIMITS[media_type] // (1024 * 1024)
        return _studio_json_error(
            f"This {media_type} file exceeds the {limit_mb} MB limit.",
            413,
        )
    valid_content = {
        ".mp4": header[4:8] == b"ftyp",
        ".mov": header[4:8] == b"ftyp",
        ".webm": header.startswith(b"\x1a\x45\xdf\xa3"),
        ".ogg": header.startswith(b"OggS"),
        ".jpg": header.startswith(b"\xff\xd8\xff"),
        ".jpeg": header.startswith(b"\xff\xd8\xff"),
        ".png": header.startswith(b"\x89PNG\r\n\x1a\n"),
        ".webp": header.startswith(b"RIFF") and header[8:12] == b"WEBP",
        ".mp3": header.startswith(b"ID3") or (
            len(header) > 1 and header[0] == 0xff and header[1] & 0xe0 == 0xe0
        ),
        ".wav": header.startswith(b"RIFF") and header[8:12] == b"WAVE",
        ".m4a": header[4:8] == b"ftyp",
        ".aac": len(header) > 1 and header[0] == 0xff and header[1] & 0xf6 == 0xf0,
    }.get(extension, False)
    if not valid_content:
        return _studio_json_error(
            "The file content does not match its filename or is not a supported media file.",
            400,
        )

    asset_id = uuid.uuid4().hex
    stored_name = f"{asset_id}{extension}"
    owner_directory = STUDIO_ASSET_DIR / str(user_id)
    asset_path = owner_directory / stored_name
    try:
        owner_directory.mkdir(parents=True, exist_ok=True)
        media.save(asset_path)
        with get_db() as db:
            db.execute(
                """
                INSERT INTO creator_assets
                    (id, user_id, filename, original_name, media_type, size_bytes)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    asset_id,
                    user_id,
                    stored_name,
                    original_name[:255],
                    mime_type,
                    size_bytes,
                ),
            )
    except (OSError, sqlite3.Error):
        try:
            asset_path.unlink(missing_ok=True)
        except OSError:
            app.logger.exception("Could not clean up failed Creator Studio upload.")
        app.logger.exception("Could not save a Creator Studio upload.")
        return _studio_json_error("Could not store this media file.", 500)

    return flask.jsonify(
        asset={
            "id": asset_id,
            "name": original_name[:255],
            "media_type": media_type,
            "size_bytes": size_bytes,
            "url": flask.url_for("studio_asset", asset_id=asset_id),
        }
    ), 201


@app.route("/creator-studio/assets/<asset_id>")
def studio_asset(asset_id):
    user_id = _studio_authenticated_user()
    if user_id is None:
        return "Sign in to access Creator Studio media.", 401
    if not re.fullmatch(r"[a-f0-9]{32}", asset_id):
        return "Media not found.", 404

    with get_db() as db:
        asset = db.execute(
            """
            SELECT filename, original_name, media_type
            FROM creator_assets WHERE id = ? AND user_id = ?
            """,
            (asset_id, user_id),
        ).fetchone()
    if asset is None:
        return "Media not found.", 404

    response = _studio_asset_response(asset, user_id)
    return response if response is not None else ("Media not found.", 404)


STUDIO_AI_ACTIONS = {
    "titles": "Create five concise, distinct, audience-friendly video titles.",
    "description": "Write an engaging, accurate video description with a short call to action.",
    "script": "Write a concise, original video script with a strong opening and clear sections.",
    "recommendations": "Suggest practical editing improvements based only on the supplied project notes.",
}


@app.route("/api/studio/ai", methods=["POST"])
def studio_ai_assistant():
    if _studio_authenticated_user() is None:
        return _studio_json_error("Sign in to use Creator Studio.", 401)
    if not _studio_request_is_valid():
        return _studio_json_error("Your session token expired. Reload and try again.", 400)
    if flask.request.content_length is not None and flask.request.content_length > 12 * 1024:
        return _studio_json_error("The AI request is too large.", 413)

    payload = flask.request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _studio_json_error("An AI request payload is required.", 400)
    action = payload.get("action")
    prompt = str(payload.get("prompt", "")).strip()
    if not isinstance(action, str) or action not in STUDIO_AI_ACTIONS:
        return _studio_json_error("This AI feature is not available.", 400)
    if not prompt or len(prompt) > 5000:
        return _studio_json_error("Enter a topic or notes of up to 5,000 characters.", 400)

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return _studio_json_error(
            "AI text tools are unavailable until OPENAI_API_KEY is configured on the server.",
            503,
        )

    api_url = os.environ.get(
        "OPENAI_API_URL",
        "https://api.openai.com/v1/chat/completions",
    ).strip()
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip()
    if not api_url or not model:
        return _studio_json_error("The server AI provider is not configured.", 503)
    parsed_api_url = urlsplit(api_url)
    if (
        not parsed_api_url.hostname
        or parsed_api_url.username
        or parsed_api_url.password
        or (
            parsed_api_url.scheme != "https"
            and not (
                parsed_api_url.scheme == "http"
                and parsed_api_url.hostname in {"localhost", "127.0.0.1", "::1"}
            )
        )
    ):
        return _studio_json_error(
            "The AI endpoint must be a valid HTTPS URL (local HTTP is allowed for development).",
            503,
        )

    request_body = json.dumps(
        {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are the Meu Play Creator Studio assistant. "
                        + STUDIO_AI_ACTIONS[action]
                        + " Do not invent facts about the creator's video."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        }
    ).encode("utf-8")
    ai_request = Request(
        api_url,
        data=request_body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with _studio_open_ai_request(ai_request) as response:
            result = json.loads(response.read(1024 * 1024).decode("utf-8"))
    except HTTPError as error:
        app.logger.warning("Creator Studio AI provider returned HTTP %s.", error.code)
        return _studio_json_error(
            "The AI provider could not complete this request. Please try again later.",
            502,
        )
    except (URLError, TimeoutError, OSError):
        app.logger.exception("Creator Studio AI provider request failed.")
        return _studio_json_error(
            "The AI provider could not be reached. Please try again later.",
            502,
        )
    except (UnicodeDecodeError, json.JSONDecodeError):
        app.logger.exception("Creator Studio AI provider returned invalid JSON.")
        return _studio_json_error("The AI provider returned an invalid response.", 502)

    try:
        text = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        app.logger.error("Creator Studio AI provider response did not contain text.")
        return _studio_json_error("The AI provider returned no text.", 502)
    if not isinstance(text, str) or not text.strip():
        return _studio_json_error("The AI provider returned no text.", 502)
    return flask.jsonify(text=text.strip())

@app.route("/creator-studio", methods=["GET", "POST"])
def creator_studio():
    if not flask.session.get("user_id"):
        return flask.redirect(flask.url_for("login"))
    title = ""
    description = ""
    hashtags = ""
    message = ""

    if flask.request.method == "POST":
        topic = flask.request.form.get("topic", "").strip()
        category = flask.request.form.get("category", "General")

        if not topic:
            message = "Please enter a video topic."
        else:
            title = f"{topic} | {category} Video"
            description = (
                f"Watch this {category.lower()} video about {topic}. "
                "Enjoy the video and share your thoughts in the comments!"
            )

            tag = "".join(
                ch for ch in topic.title().replace(" ", "")
                if ch.isalnum()
            )
            hashtags = f"#MeuPlay #{tag} #{category.replace(' ', '')}"

    return flask.render_template_string("""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport"
              content="width=device-width, initial-scale=1">
        <title>Meu Play - Creator Studio</title>
        <style>
            body {
                background: #101010;
                color: white;
                font-family: Arial, sans-serif;
                padding: 20px;
                max-width: 750px;
                margin: auto;
            }
            input, select, button, textarea {
                box-sizing: border-box;
                width: 100%;
                padding: 12px;
                margin: 8px 0 16px;
                border-radius: 8px;
                border: 1px solid #555;
                font-size: 16px;
            }
            input, select, textarea {
                background: #222;
                color: white;
            }
            button {
                background: #ff4545;
                color: white;
                border: none;
                cursor: pointer;
            }
            .result {
                background: #252525;
                padding: 15px;
                border-radius: 10px;
                margin-top: 15px;
                overflow-wrap: anywhere;
            }
            a { color: #ff7777; }
        </style>
        <link rel="stylesheet"
              href="{{ url_for('static', filename='css/mobile.css') }}">
    </head>
    <body>
        <h1>✨ Meu Play Creator Studio</h1>
        <p>Create video titles, descriptions and hashtags.</p>

        <form method="POST">
            <label>Video topic</label>
            <input name="topic"
                   placeholder="Example: Telugu comedy reels"
                   required>

            <label>Video category</label>
            <select name="category">
                <option>General</option>
                <option>Music</option>
                <option>Gaming</option>
                <option>Education</option>
                <option>Comedy</option>
                <option>Mini Drama</option>
                <option>Technology</option>
            </select>

            <button type="submit">Generate Content</button>
        </form>

        {% if message %}
            <p>{{ message }}</p>
        {% endif %}

        {% if title %}
            <div class="result">
                <h2>Suggested Title</h2>
                <p id="title">{{ title }}</p>
                <button onclick="copyText('title')">Copy Title</button>

                <h2>Description</h2>
                <p id="description">{{ description }}</p>
                <button onclick="copyText('description')">
                    Copy Description
                </button>

                <h2>Hashtags</h2>
                <p id="hashtags">{{ hashtags }}</p>
                <button onclick="copyText('hashtags')">
                    Copy Hashtags
                </button>
            </div>
        {% endif %}

        <p><a href="/">← Back to Meu Play</a></p>

        <script>
            function copyText(id) {
                const text = document.getElementById(id).innerText;
                navigator.clipboard.writeText(text)
                    .then(() => alert("Copied successfully!"))
                    .catch(() => alert("Please copy the text manually."));
            }
        </script>
    </body>
    </html>
    """, title=title, description=description,
       hashtags=hashtags, message=message)

@app.route("/ai-assistant", methods=["GET", "POST"])
def ai_assistant_page():
    summary = ""
    explanation = ""
    transcript = ""
    question = ""

    if request.method == "POST":
        transcript = request.form.get("transcript", "").strip()
        question = request.form.get("question", "").strip()
        action = request.form.get("action", "")

        if action == "summary":
            summary = ai_assistant.generate_summary(transcript)

        elif action == "question":
            explanation = ai_assistant.explain_video(transcript, question)

    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Meu Play AI Assistant</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">

        <style>
            body {
                font-family: Arial, sans-serif;
                max-width: 800px;
                margin: 30px auto;
                padding: 20px;
                background: #f4f4f4;
            }

            .card {
                background: white;
                padding: 20px;
                margin-bottom: 20px;
                border-radius: 12px;
            }

            textarea, input {
                width: 100%;
                box-sizing: border-box;
                padding: 12px;
                margin: 10px 0;
            }

            button {
                padding: 12px 20px;
                background: #e62117;
                color: white;
                border: none;
                border-radius: 6px;
                cursor: pointer;
            }

            .result {
                white-space: pre-wrap;
                overflow-wrap: anywhere;
                background: #eee;
                padding: 15px;
            }
        </style>
        <link rel="stylesheet"
              href="{{ url_for('static', filename='css/mobile.css') }}">
    </head>

    <body>
        <h1>🎬 Meu Play AI Assistant</h1>

        <div class="card">
            <h2>📝 Video Summary</h2>

            <form method="POST">
                <textarea name="transcript"
                    rows="6"
                    placeholder="Paste video transcript here"
                    required>{{ transcript }}</textarea>

                <button name="action" value="summary">
                    Generate Summary
                </button>
            </form>

            {% if summary %}
                <h3>Summary</h3>
                <div class="result">{{ summary }}</div>
            {% endif %}
        </div>

        <div class="card">
            <h2>❓ Ask About a Video</h2>

            <form method="POST">
                <textarea name="transcript"
                    rows="6"
                    placeholder="Paste video transcript here"
                    required>{{ transcript }}</textarea>

                <input name="question"
                    placeholder="Enter your question"
                    value="{{ question }}"
                    required>

                <button name="action" value="question">
                    Ask Question
                </button>
            </form>

            {% if explanation %}
                <h3>Explanation</h3>
                <div class="result">{{ explanation }}</div>
            {% endif %}
        </div>

        <a href="/">← Back to Meu Play</a>
    </body>
    </html>
    """,
    summary=summary,
    explanation=explanation,
    transcript=transcript,
    question=question)

@app.route("/test-ai")
def test_ai_page():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Meu Play AI Test</title>
    </head>
    <body>
        <h1>Meu Play AI Assistant</h1>
        <p>Welcome to Meu Play AI testing page!</p>
        <p>Your Flask route is working.</p>
        <a href="/">Return Home</a>
    </body>
    </html>
    """

@app.route("/check_recovered_db", methods=["GET"])
def check_recovered_db():
    """Check the recovered database."""
    db_path = RECOVERED_DB_PATH
    if not db_path.is_file():
        return "Recovered database not found.", 404

    try:
        with closing(sqlite3.connect(
            f"{db_path.as_uri()}?mode=ro",
            uri=True
        )) as conn:
            result = conn.execute("PRAGMA integrity_check").fetchall()

        return f"""
        <h1>Meu Play - Recovered Database</h1>
        <p>Database: {db_path.name}</p>
        <p>Integrity: {", ".join(row[0] for row in result)}</p>
        <a href="/">Return to Home</a>
        """
    except sqlite3.Error as error:
        return f"Database check failed: {error}", 500


_start_moderation_worker()


if __name__ == "__main__":
    host = "0.0.0.0"
    port = int(os.environ.get("PORT", 5000))

    if platform.system() == "Windows":
        from waitress import serve

        serve(app, host=host, port=port)
    else:
        app.run(debug=False, host=host, port=port)

