"""
Generic file upload endpoints for images and documents.

All validation — extension allow-list, magic-byte verification, streamed size
cap, and UUID-only stored filenames — lives in ``app.utils.storage``, the same
module ``routers/lost_found.py`` uses. This router used to carry a second,
weaker copy of that logic (no magic-byte check, no confined-destination
assertion); it now just calls ``save_upload``, so there is exactly one place
that decides whether an upload is safe to write to disk.
"""

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from app.dependencies import get_current_user
from app.models import User
from app.core.config import settings
from app.utils.storage import (
    DOCUMENT_EXTENSIONS,
    IMAGE_EXTENSIONS,
    MAX_DOCUMENT_BYTES,
    save_upload,
)

router = APIRouter(prefix="/uploads", tags=["Uploads"])


@router.post("/image", summary="Upload an image")
def upload_image(file: UploadFile = File(...), _: User = Depends(get_current_user)):
    return {"url": save_upload(file, "images", allowed_extensions=IMAGE_EXTENSIONS)}


@router.post("/document", summary="Upload a document")
def upload_document(file: UploadFile = File(...), _: User = Depends(get_current_user)):
    return {"url": save_upload(
        file, "documents",
        allowed_extensions=DOCUMENT_EXTENSIONS,
        max_bytes=MAX_DOCUMENT_BYTES,
        verify_image=False,
    )}


@router.get("/documents/{filename}", summary="Download an uploaded document")
def download_document(filename: str, _: User = Depends(get_current_user)):
    """Serve a document only after the caller has authenticated."""
    safe_name = Path(filename).name
    if safe_name != filename or Path(filename).suffix.lower() not in DOCUMENT_EXTENSIONS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")

    root = Path(settings.UPLOAD_DIR).resolve()
    candidate = (root / "documents" / safe_name).resolve()
    if root not in candidate.parents or not candidate.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")

    return FileResponse(candidate, filename=safe_name, content_disposition_type="attachment")
