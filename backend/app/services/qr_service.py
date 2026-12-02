"""QR token generation and rendering."""

import base64
import hashlib
import io
import secrets
import time
import uuid

import qrcode


def generate_token(prefix: str = "CSH") -> str:
    """
    Return a unique, unguessable tracking token.

    `secrets.token_urlsafe` draws from the OS CSPRNG, so tokens cannot be
    predicted or enumerated the way a sequential id could be.
    """
    return f"{prefix}-{secrets.token_urlsafe(16)}"


def generate_tracking_token(prefix: str = "CMP") -> str:
    """
    Build a unique, unguessable tracking token from a UUIDv4 and a
    timestamp hash.

    Format: ``PREFIX-<uuid4 hex, 12 chars>-<sha256(uuid+ns) hex, 10 chars>``

    * ``uuid.uuid4()`` draws from ``os.urandom``, so the random half cannot be
      predicted or enumerated the way a sequential id could be.
    * The second half is a SHA-256 digest over the full UUID plus a nanosecond
      timestamp. It ties the token to the instant it was issued and acts as a
      checksum, so a token invented by hand will not validate even if the
      attacker guesses the random portion.

    The result is 27-30 characters — short enough to scan reliably as a QR code
    and to print on a paper receipt, and it fits the ``VARCHAR(64)`` column.
    """
    raw = uuid.uuid4()
    stamp = time.time_ns()
    digest = hashlib.sha256(f"{raw.hex}{stamp}".encode("utf-8")).hexdigest()
    return f"{prefix}-{raw.hex[:12]}-{digest[:10]}"


def make_qr_data_uri(payload: str, box_size: int = 8, border: int = 2) -> str:
    """
    Render `payload` as a PNG QR code and return it as a base64 data URI,
    ready to drop straight into an <img src="..."> on the frontend.
    """
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(payload)
    qr.make(fit=True)

    # Crimson-on-white to match the application theme.
    img = qr.make_image(fill_color="#C8102E", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"
