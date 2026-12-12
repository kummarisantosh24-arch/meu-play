import os
import uuid
import mimetypes
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client

# Load the main project .env file
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

URL = os.getenv("SUPABASE_URL")
KEY = os.getenv("SUPABASE_SECRET_KEY")
BUCKET = os.getenv("SUPABASE_BUCKET", "meu-tube")

if not URL or not KEY:
    raise RuntimeError("Supabase URL or secret key is missing!")

supabase = create_client(URL, KEY)


def upload_video(file_path):
    file_path = Path(file_path)

    if not file_path.is_file():
        raise FileNotFoundError(file_path)

    content_type = mimetypes.guess_type(file_path.name)[0]

    if content_type not in ("video/mp4", "video/webm"):
        raise ValueError("Only MP4 and WebM videos are supported.")

    object_name = f"videos/{uuid.uuid4().hex}_{file_path.name}"

    with file_path.open("rb") as video:
        supabase.storage.from_(BUCKET).upload(
            object_name,
            video,
            file_options={
                "content-type": content_type,
                "upsert": "false"
            }
        )

    return object_name


if __name__ == "__main__":
    buckets = supabase.storage.list_buckets()
    names = [
        b.get("name") if isinstance(b, dict) else b.name
        for b in buckets
    ]

    print("Supabase connection successful!")
    print("Available buckets:", names)

    if BUCKET in names:
        print("Meu Play storage bucket found!")
    else:
        print("Bucket not found. Check SUPABASE_BUCKET.")
