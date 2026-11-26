"""CloudDoc: a simple document manager backed by local storage or Amazon S3."""

from __future__ import annotations

import io
import logging
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import BinaryIO, Iterator
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app import config, database
from app.storage import StorageError, build_storage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("clouddoc")

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    database.initialize_database()
    if config.STORAGE_BACKEND == "local":
        config.LOCAL_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    logger.info("CloudDoc started with %s storage", config.STORAGE_BACKEND)
    yield
    logger.info("CloudDoc stopped")


app = FastAPI(
    title="CloudDoc API",
    description="A small document management application using FastAPI and cloud object storage.",
    version="1.0.0",
    lifespan=lifespan,
)

storage = build_storage()
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _clean_filename(filename: str | None) -> str:
    """Keep a display-safe basename and remove control characters."""
    raw = (filename or "").replace("\\", "/")
    name = Path(raw).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    if not name or name in {".", ".."}:
        raise HTTPException(status_code=400, detail="Please choose a valid filename.")
    return name[:180]


def _validate_file(filename: str, data: bytes) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in config.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Unsupported file type. Please upload a PDF or TXT file.",
        )
    if not data:
        raise HTTPException(status_code=400, detail="The selected file is empty.")
    if extension == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise HTTPException(status_code=400, detail="This file does not appear to be a valid PDF.")
        return "application/pdf"

    # Reject obvious binary files while allowing ordinary UTF-8 text documents.
    if b"\x00" in data:
        raise HTTPException(status_code=400, detail="The TXT file contains binary data.")
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail="Please upload a UTF-8 encoded TXT file.",
        ) from exc
    return "text/plain; charset=utf-8"


def _file_response_stream(body: BinaryIO) -> Iterator[bytes]:
    try:
        while True:
            chunk = body.read(1024 * 1024)
            if not chunk:
                break
            yield chunk
    finally:
        body.close()


def _public_document(record: dict) -> dict:
    return {
        "id": record["id"],
        "filename": record["original_filename"],
        "content_type": record["content_type"],
        "size_bytes": record["size_bytes"],
        "uploaded_at": record["uploaded_at"],
        "storage": "Amazon S3" if record["storage_backend"] == "s3" else "Local (development)",
    }


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "application": "CloudDoc",
        "storage_backend": config.STORAGE_BACKEND,
        "max_upload_mb": config.MAX_UPLOAD_MB,
    }


@app.get("/api/files")
def get_files(search: str | None = Query(default=None, max_length=100)) -> dict:
    search = search.strip() if search else None
    records = database.list_documents(search)
    return {"files": [_public_document(record) for record in records], "count": len(records)}


@app.post("/api/files", status_code=status.HTTP_201_CREATED)
def upload_file(file: UploadFile = File(...)) -> dict:
    filename = _clean_filename(file.filename)
    # The upload is read once with a strict limit before it reaches storage.
    data = file.file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File is too large. Maximum allowed size is {config.MAX_UPLOAD_MB} MB.",
        )
    content_type = _validate_file(filename, data)

    document_id = str(uuid.uuid4())
    extension = Path(filename).suffix.lower()
    storage_key = f"{document_id}{extension}"
    buffer = io.BytesIO(data)

    try:
        storage.save(buffer, storage_key, content_type)
        record = database.create_document(
            document_id=document_id,
            original_filename=filename,
            storage_key=storage_key,
            content_type=content_type,
            size_bytes=len(data),
            storage_backend=config.STORAGE_BACKEND,
        )
    except StorageError as exc:
        logger.exception("Storage upload failed")
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        # Best-effort cleanup if the object was saved but the metadata insert failed.
        try:
            storage.delete(storage_key)
        except Exception:
            logger.exception("Could not clean up object after metadata failure")
        logger.exception("Could not save file metadata")
        raise HTTPException(status_code=500, detail="The file could not be registered in the database.") from exc
    finally:
        buffer.close()
        file.file.close()

    logger.info("Uploaded %s (%s bytes)", filename, len(data))
    return {"message": "File uploaded successfully.", "file": _public_document(record)}


def _document_response(document_id: str, disposition_type: str) -> StreamingResponse:
    """Stream a stored document with either inline preview or attachment disposition."""
    record = database.get_document(document_id)
    if not record:
        raise HTTPException(status_code=404, detail="File not found.")

    try:
        body = storage.open(record["storage_key"])
    except StorageError as exc:
        logger.exception("Storage read failed for %s", document_id)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    filename = record["original_filename"]
    content_type = record["content_type"]
    disposition = f"{disposition_type}; filename*=UTF-8''{quote(filename)}"
    return StreamingResponse(
        _file_response_stream(body),
        media_type=content_type,
        headers={
            "Content-Disposition": disposition,
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@app.get("/api/files/{document_id}/view")
def view_file(document_id: str) -> StreamingResponse:
    """Open PDF/TXT documents inline in the browser when supported."""
    return _document_response(document_id, "inline")


@app.get("/api/files/{document_id}/download")
def download_file(document_id: str) -> StreamingResponse:
    """Download a document as an attachment."""
    return _document_response(document_id, "attachment")


@app.delete("/api/files/{document_id}")
def remove_file(document_id: str) -> JSONResponse:
    record = database.get_document(document_id)
    if not record:
        raise HTTPException(status_code=404, detail="File not found.")

    try:
        storage.delete(record["storage_key"])
    except StorageError as exc:
        logger.exception("Storage deletion failed for %s", document_id)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    database.delete_document_record(document_id)
    logger.info("Deleted %s", record["original_filename"])
    return JSONResponse({"message": "File deleted successfully."})
