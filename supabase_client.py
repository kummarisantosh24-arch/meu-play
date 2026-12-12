import os
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_SECRET_KEY")
BUCKET = os.getenv("SUPABASE_BUCKET", "meu-tube")

if not url or not key:
    raise RuntimeError("Supabase URL or secret key missing!")

supabase = create_client(url, key)

print("Meu Play cloud storage client initialized!")
