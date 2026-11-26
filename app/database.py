"""Small SQLite data-access layer for CloudDoc file metadata."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import DATABASE_PATH


def _connect() -> sqlite3.Connection:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(DATABASE_PATH), timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def initialize_database() -> None:
    """Create the documents table and index when they do not exist."""
    connection = _connect()
    try:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                original_filename TEXT NOT NULL,
                storage_key TEXT NOT NULL UNIQUE,
                content_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL CHECK (size_bytes > 0),
                uploaded_at TEXT NOT NULL,
                storage_backend TEXT NOT NULL CHECK (storage_backend IN ('local', 's3'))
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_documents_uploaded_at "
            "ON documents(uploaded_at DESC)"
        )
        connection.commit()
    finally:
        connection.close()


def create_document(
    *,
    document_id: str,
    original_filename: str,
    storage_key: str,
    content_type: str,
    size_bytes: int,
    storage_backend: str,
) -> dict[str, Any]:
    uploaded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    connection = _connect()
    try:
        connection.execute(
            """
            INSERT INTO documents (
                id, original_filename, storage_key, content_type,
                size_bytes, uploaded_at, storage_backend
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                document_id,
                original_filename,
                storage_key,
                content_type,
                size_bytes,
                uploaded_at,
                storage_backend,
            ),
        )
        connection.commit()
    finally:
        connection.close()

    return get_document(document_id)  # type: ignore[return-value]


def list_documents(search: str | None = None) -> list[dict[str, Any]]:
    connection = _connect()
    try:
        if search:
            rows = connection.execute(
                """
                SELECT * FROM documents
                WHERE original_filename LIKE ?
                ORDER BY uploaded_at DESC
                """,
                (f"%{search}%",),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM documents ORDER BY uploaded_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def get_document(document_id: str) -> dict[str, Any] | None:
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT * FROM documents WHERE id = ?", (document_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        connection.close()


def delete_document_record(document_id: str) -> bool:
    connection = _connect()
    try:
        cursor = connection.execute(
            "DELETE FROM documents WHERE id = ?", (document_id,)
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()
