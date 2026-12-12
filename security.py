import os
import secrets
import time
from pathlib import Path
from werkzeug.security import (
    generate_password_hash,
    check_password_hash,
)


def hash_password(password):
    """Store a password hash, never the plain password."""
    return generate_password_hash(password)


def verify_password(stored_hash, password):
    """Check a submitted password against its stored hash."""
    return check_password_hash(stored_hash, password)


def get_secret_key():
    """Use a configured key or create a persistent user-local key."""
    key = os.environ.get("FLASK_SECRET_KEY")
    if key:
        return key

    app_data = os.environ.get("LOCALAPPDATA")
    key_directory = (
        Path(app_data) if app_data else Path.home() / ".config"
    ) / "MeuTube"
    key_directory.mkdir(parents=True, exist_ok=True)
    key_file = key_directory / "flask_secret_key"

    try:
        with key_file.open("x", encoding="utf-8") as key_output:
            key_output.write(generate_secret_key())
    except FileExistsError:
        pass

    for _ in range(20):
        key = key_file.read_text(encoding="utf-8").strip()
        if key:
            return key
        time.sleep(0.01)

    raise RuntimeError(f"The Flask secret key file is empty: {key_file}")


def generate_secret_key():
    """Run once to generate a strong secret key."""
    return secrets.token_hex(32)