import os
import uuid
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import UniqueConstraint, Index

# Shared database object.
# If your existing database.py already defines db,
# reuse that object instead of creating another one.
db = SQLAlchemy()


# ==========================================
# DATABASE MODELS
# ==========================================

class Content(db.Model):
    __tablename__ = "contents"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(100), nullable=False, index=True)
    content_type = db.Column(db.String(30), nullable=False, index=True)
    title = db.Column(db.String(255))
    description = db.Column(db.Text)
    caption = db.Column(db.Text)
    media_id = db.Column(db.String(36), db.ForeignKey("media_assets.id"))
    visibility = db.Column(db.String(20), nullable=False, default="public")
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    deleted_at = db.Column(db.DateTime(timezone=True))

    media = db.relationship("MediaAsset", foreign_keys=[media_id])


class MediaAsset(db.Model):
    __tablename__ = "media_assets"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(100), nullable=False, index=True)
    object_key = db.Column(db.String(1024), nullable=False, unique=True)
    original_filename = db.Column(db.String(255))
    mime_type = db.Column(db.String(100), nullable=False)
    file_size = db.Column(db.BigInteger, nullable=False)
    checksum_sha256 = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Interaction(db.Model):
    __tablename__ = "interactions"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(100), nullable=False, index=True)
    content_id = db.Column(db.String(36), db.ForeignKey("contents.id"), nullable=False, index=True)
    interaction_type = db.Column(db.String(30), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint(
            "user_id", "content_id", "interaction_type",
            name="uq_user_content_interaction"
        ),
    )


class Comment(db.Model):
    __tablename__ = "comments"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(100), nullable=False, index=True)
    content_id = db.Column(db.String(36), db.ForeignKey("contents.id"), nullable=False, index=True)
    parent_id = db.Column(db.String(36), db.ForeignKey("comments.id"))
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    deleted_at = db.Column(db.DateTime(timezone=True))


class Follow(db.Model):
    __tablename__ = "follows"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    follower_id = db.Column(db.String(100), nullable=False)
    followed_id = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("follower_id", "followed_id", name="uq_follower_followed"),
    )


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(100), nullable=False, index=True)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


# ==========================================
# CLOUD STORAGE
# ==========================================

MAX_UPLOAD_SIZE = 500 * 1024 * 1024

ALLOWED_TYPES = {
    "video/mp4",
    "video/webm",
    "audio/mpeg",
    "audio/mp4",
    "audio/wav",
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
}

ALLOWED_EXTENSIONS = {
    ".mp4", ".webm", ".mp3", ".m4a", ".wav",
    ".jpg", ".jpeg", ".png", ".webp", ".gif"
}


def get_s3_client():
    required = [
        "S3_ENDPOINT_URL",
        "S3_ACCESS_KEY_ID",
        "S3_SECRET_ACCESS_KEY",
        "S3_BUCKET_NAME",
    ]

    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError(
            "Missing cloud storage environment variables: " + ", ".join(missing)
        )

    return boto3.client(
        "s3",
        endpoint_url=os.environ["S3_ENDPOINT_URL"],
        aws_access_key_id=os.environ["S3_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["S3_SECRET_ACCESS_KEY"],
        region_name=os.getenv("S3_REGION", "auto"),
    )


def upload_media(file, user_id):
    if not file or not file.filename:
        raise ValueError("No file was selected.")

    extension = Path(file.filename).suffix.lower()
    mime_type = (file.mimetype or "").lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("This file extension is not supported.")

    if mime_type not in ALLOWED_TYPES:
        raise ValueError("This media type is not supported.")

    data = file.read(MAX_UPLOAD_SIZE + 1)

    if not data:
        raise ValueError("The uploaded file is empty.")

    if len(data) > MAX_UPLOAD_SIZE:
        raise ValueError("Maximum upload size is 500 MB.")

    checksum = hashlib.sha256(data).hexdigest()
    object_key = f"users/{user_id}/{uuid.uuid4()}{extension}"

    client = get_s3_client()
    bucket = os.environ["S3_BUCKET_NAME"]

    try:
        client.put_object(
            Bucket=bucket,
            Key=object_key,
            Body=data,
            ContentType=mime_type,
        )

        # Verify that the cloud object exists before recording it.
        response = client.head_object(Bucket=bucket, Key=object_key)

        if response.get("ContentLength") != len(data):
            raise RuntimeError("Cloud upload verification failed.")

        asset = MediaAsset(
            user_id=str(user_id),
            object_key=object_key,
            original_filename=Path(file.filename).name[:255],
            mime_type=mime_type,
            file_size=len(data),
            checksum_sha256=checksum,
        )

        db.session.add(asset)
        db.session.commit()

        return asset

    except Exception:
        db.session.rollback()

        # Do not silently leave an untracked uploaded object.
        try:
            client.delete_object(Bucket=bucket, Key=object_key)
        except (BotoCoreError, ClientError):
            pass

        raise


def create_media_url(asset, expires_in=900):
    if not asset:
        raise ValueError("Media asset not found.")

    client = get_s3_client()

    return client.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": os.environ["S3_BUCKET_NAME"],
            "Key": asset.object_key,
        },
        ExpiresIn=expires_in,
    )