import os
import boto3
from dotenv import load_dotenv

load_dotenv()

def get_storage_client():
    required = [
        "STORAGE_ENDPOINT",
        "STORAGE_ACCESS_KEY",
        "STORAGE_SECRET_KEY",
    ]

    missing = [key for key in required if not os.getenv(key)]

    if missing:
        raise RuntimeError(
            "Cloudflare R2 configuration missing: "
            + ", ".join(missing)
        )

    return boto3.client(
        "s3",
        endpoint_url=os.environ["STORAGE_ENDPOINT"],
        aws_access_key_id=os.environ["STORAGE_ACCESS_KEY"],
        aws_secret_access_key=os.environ["STORAGE_SECRET_KEY"],
        region_name=os.getenv("STORAGE_REGION", "auto"),
    )

def upload_video_to_r2(file_path, object_name, content_type):
    client = get_storage_client()
    bucket = os.environ.get("STORAGE_BUCKET")

    if not bucket:
        raise RuntimeError("STORAGE_BUCKET is missing.")

    client.upload_file(
        str(file_path),
        bucket,
        object_name,
        ExtraArgs={"ContentType": content_type},
    )

    return object_name

def delete_video_from_r2(object_name):
    client = get_storage_client()
    bucket = os.environ.get("STORAGE_BUCKET")

    if not bucket:
        raise RuntimeError("STORAGE_BUCKET is missing.")

    client.delete_object(
        Bucket=bucket,
        Key=object_name,
    )
