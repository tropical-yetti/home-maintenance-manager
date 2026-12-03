import os
from pathlib import Path
from uuid import uuid4

# Uploaded manuals are stored on disk rather than in SQLite (better suited to
# occasional multi-MB PDFs) under the same "data/" directory already used for the
# SQLite file, so the existing Docker volume (backend_data:/app/data) persists both
# without any extra compose configuration.
UPLOADS_DIR = Path(os.environ.get("UPLOADS_DIR", "./data/uploads"))

MAX_MANUAL_SIZE_BYTES = 20 * 1024 * 1024  # 20MB
ALLOWED_MANUAL_CONTENT_TYPE = "application/pdf"

MAX_RECEIPT_SIZE_BYTES = 20 * 1024 * 1024  # 20MB
# PDFs (scanned/emailed invoices) as well as photos (PLAN.md §5.1's camera capture of
# a paper receipt on the spot) — unlike manuals, a receipt is commonly a phone photo.
ALLOWED_RECEIPT_CONTENT_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
}


def stored_file_path(stored_name: str) -> Path:
    return UPLOADS_DIR / stored_name


def save_manual(contents: bytes) -> str:
    """Writes a PDF's bytes under a fresh server-generated name and returns it."""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid4().hex}.pdf"
    (UPLOADS_DIR / stored_name).write_bytes(contents)
    return stored_name


def delete_manual(stored_name: str) -> None:
    stored_file_path(stored_name).unlink(missing_ok=True)


def save_receipt(contents: bytes, content_type: str) -> str:
    """Writes a receipt's bytes (PDF or photo) under a fresh server-generated name,
    keeping the real extension so it still opens correctly when downloaded later."""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    extension = ALLOWED_RECEIPT_CONTENT_TYPES[content_type]
    stored_name = f"{uuid4().hex}{extension}"
    (UPLOADS_DIR / stored_name).write_bytes(contents)
    return stored_name


def delete_receipt(stored_name: str) -> None:
    stored_file_path(stored_name).unlink(missing_ok=True)
