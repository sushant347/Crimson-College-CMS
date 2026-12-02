"""
Secure local file storage for user uploads.

Threat model and the mitigation for each item
---------------------------------------------
**Path traversal.** A client controls ``UploadFile.filename`` completely and can
send ``../../../etc/passwd`` or ``..\\..\\windows\\system32``. The original name
is therefore *never* used on disk: every file is stored under a freshly
generated UUID, and the resolved destination is asserted to sit inside the upload
root before anything is written.

**Content-type spoofing.** The browser-supplied ``content_type`` header is
attacker-controlled, so it is treated as a hint only. The real check is the
file's **magic bytes** — a ``.png`` whose first bytes are ``MZ`` is rejected no
matter what the extension or header claims.

**Decompression / disk exhaustion.** The stream is copied in fixed-size chunks
and aborted the moment it exceeds the cap, so an oversized or endless upload
cannot fill the disk. A partially written file is removed on failure.

**Stored XSS via SVG.** SVG is a script-bearing format that browsers execute
when served inline, so it is excluded from the image allow-list entirely.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Dict, Final, Iterable, Optional, Tuple

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings

# ── Limits ───────────────────────────────────────────────────────────────────
MAX_IMAGE_BYTES: Final[int] = 5 * 1024 * 1024        # 5 MB
MAX_DOCUMENT_BYTES: Final[int] = 10 * 1024 * 1024    # 10 MB
CHUNK_SIZE: Final[int] = 64 * 1024                   # 64 KB

# ── Allow-lists ──────────────────────────────────────────────────────────────
# SVG is deliberately absent: it can carry <script> and would execute if served
# inline from our own origin.
IMAGE_EXTENSIONS: Final[frozenset[str]] = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif"})
DOCUMENT_EXTENSIONS: Final[frozenset[str]] = frozenset(
    {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".txt", ".zip"}
)

# Magic-byte signatures, checked against the real first bytes of the stream.
IMAGE_SIGNATURES: Final[Dict[bytes, Tuple[str, ...]]] = {
    b"\xff\xd8\xff": (".jpg", ".jpeg"),                  # JPEG
    b"\x89PNG\r\n\x1a\n": (".png",),                     # PNG
    b"GIF87a": (".gif",),                                # GIF
    b"GIF89a": (".gif",),                                # GIF
}
# WEBP is "RIFF" + 4 size bytes + "WEBP", so it needs an offset check.
WEBP_PREFIX: Final[bytes] = b"RIFF"
WEBP_TAG: Final[bytes] = b"WEBP"


def _bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def _safe_extension(filename: Optional[str], allowed: Iterable[str]) -> str:
    """
    Extract and validate the extension, ignoring any directory component.

    ``Path(...).name`` discards everything up to the last separator, so
    ``../../evil.png`` collapses to ``evil.png`` before the suffix is read.
    """
    name = Path(filename or "").name
    extension = Path(name).suffix.lower()
    allowed = set(allowed)
    if extension not in allowed:
        raise _bad_request(
            f"File type '{extension or 'unknown'}' is not allowed. "
            f"Permitted: {', '.join(sorted(allowed))}"
        )
    return extension


def _verify_image_magic(head: bytes, extension: str) -> None:
    """Reject a file whose real bytes disagree with its claimed image type."""
    for signature, extensions in IMAGE_SIGNATURES.items():
        if head.startswith(signature):
            if extension in extensions:
                return
            raise _bad_request(
                f"File content does not match the '{extension}' extension"
            )

    # WEBP: RIFF....WEBP
    if head[:4] == WEBP_PREFIX and head[8:12] == WEBP_TAG:
        if extension == ".webp":
            return
        raise _bad_request(f"File content does not match the '{extension}' extension")

    raise _bad_request(
        "The uploaded file is not a recognised image (JPEG, PNG, GIF or WEBP)"
    )


def save_upload(
    file: UploadFile,
    subdirectory: str,
    *,
    allowed_extensions: Iterable[str] = IMAGE_EXTENSIONS,
    max_bytes: int = MAX_IMAGE_BYTES,
    verify_image: bool = True,
) -> str:
    """
    Persist an upload and return the public URL path it is served from.

    Args:
        file: the incoming ``UploadFile``.
        subdirectory: folder beneath ``UPLOAD_DIR`` (e.g. ``"images"``).
        allowed_extensions: extension allow-list.
        max_bytes: hard size cap, enforced while streaming.
        verify_image: check magic bytes against the extension.

    Returns:
        A URL such as ``/static/images/6f1c….png`` for images or
        ``/api/uploads/documents/6f1c….pdf`` for protected documents.
    """
    if file is None or not file.filename:
        raise _bad_request("No file was supplied")

    extension = _safe_extension(file.filename, allowed_extensions)

    # ── Resolve and confine the destination ──────────────────────────────────
    root = Path(settings.UPLOAD_DIR).resolve()
    target_dir = (root / subdirectory).resolve()
    # Defence in depth: even though `subdirectory` is supplied by our own code,
    # assert the resolved path really is inside the upload root.
    if root not in target_dir.parents and target_dir != root:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Invalid upload destination",
        )
    target_dir.mkdir(parents=True, exist_ok=True)

    # The client's filename is discarded entirely — no traversal, no collision,
    # no overwriting someone else's file.
    stored_name = f"{uuid.uuid4().hex}{extension}"
    destination = target_dir / stored_name

    written = 0
    head = b""
    try:
        file.file.seek(0)
        with open(destination, "wb") as out:
            while True:
                chunk = file.file.read(CHUNK_SIZE)
                if not chunk:
                    break
                if not head:
                    head = chunk[:16]
                    if verify_image:
                        _verify_image_magic(head, extension)
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds the "
                               f"{max_bytes // (1024 * 1024)} MB limit",
                    )
                out.write(chunk)

        if written == 0:
            raise _bad_request("The uploaded file is empty")

    except Exception:
        # Never leave a partial or rejected file on disk.
        destination.unlink(missing_ok=True)
        raise
    finally:
        file.file.close()

    if subdirectory == "documents":
        return f"/api/uploads/documents/{stored_name}"
    return f"/static/{subdirectory}/{stored_name}"


def delete_upload(url: str) -> bool:
    """
    Remove a previously stored file given the URL returned by `save_upload`.

    Refuses anything that does not resolve to a path inside the upload root, so
    a tampered URL in the database cannot be used to delete arbitrary files.
    """
    if not url or not url.startswith("/static/"):
        return False

    root = Path(settings.UPLOAD_DIR).resolve()
    candidate = (root / url[len("/static/"):]).resolve()
    if root not in candidate.parents:
        return False
    if not candidate.is_file():
        return False

    candidate.unlink()
    return True
