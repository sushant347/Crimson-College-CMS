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


