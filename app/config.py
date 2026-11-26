"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _resolve_path(value: str, default: Path) -> Path:
    path = Path(value).expanduser() if value else default
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()


STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local").strip().lower()
if STORAGE_BACKEND not in {"local", "s3"}:
    raise ValueError("STORAGE_BACKEND must be either 'local' or 's3'.")

AWS_REGION = os.getenv("AWS_REGION", "ap-south-1").strip()
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME", "").strip()
AWS_PROFILE = os.getenv("AWS_PROFILE", "").strip() or None

DATABASE_PATH = _resolve_path(
    os.getenv("DATABASE_PATH", ""), PROJECT_ROOT / "data" / "clouddoc.db"
)
LOCAL_STORAGE_DIR = _resolve_path(
    os.getenv("LOCAL_STORAGE_DIR", ""), PROJECT_ROOT / "data" / "uploads"
)

try:
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
except ValueError as exc:
    raise ValueError("MAX_UPLOAD_MB must be a positive integer.") from exc

if MAX_UPLOAD_MB < 1 or MAX_UPLOAD_MB > 100:
    raise ValueError("MAX_UPLOAD_MB must be between 1 and 100.")

MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".txt"}
