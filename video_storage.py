import uuid
from pathlib import Path
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_FOLDER = BASE_DIR / "uploads"

ALLOWED_EXTENSIONS = {".mp4", ".webm", ".mov", ".m4v"}


def save_video(file):
    """Validate a filename and save the video with a unique name."""
    if file is None or not file.filename:
        raise ValueError("Please choose a video.")

    original_name = secure_filename(file.filename)
    extension = Path(original_name).suffix.lower()

    if not original_name or extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported video file type.")

    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

    # A random filename prevents collisions and unsafe user filenames.
    filename = f"{uuid.uuid4().hex}{extension}"
    destination = UPLOAD_FOLDER / filename

    file.save(destination)

    return filename