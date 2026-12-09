"""Uploaded pictures (ddd.md 4.1.12): profile photos and announcement images.

The type comes from the file's first bytes, never from its name or the browser, and only JPEG, PNG
and WebP pass (no SVG: it can carry script). The bytes are stored in the database row (migration 0017)
and served with nosniff, so a picture can never run as a page.
"""
from fastapi.responses import Response

PHOTO_MAX_BYTES = 2 * 1024 * 1024       # a profile photo
IMAGE_MAX_BYTES = 4 * 1024 * 1024       # an announcement image
TYPES = ("image/jpeg", "image/png", "image/webp")


def sniff(content: bytes) -> str | None:
    """image/jpeg, image/png or image/webp from the magic bytes, or None."""
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def check(content: bytes, max_bytes: int) -> tuple[str | None, str | None]:
    """(content type, None) for a good picture, or (None, error message in English)."""
    if not content:
        return None, "Choose a picture."
    if len(content) > max_bytes:
        return None, f"The picture can be at most {max_bytes // (1024 * 1024)} MB."
    kind = sniff(content)
    if kind is None:
        return None, "The picture must be a JPEG, PNG or WebP file."
    return kind, None


def picture_response(content: bytes, content_type: str, version: str = "") -> Response:
    """A stored picture. With a version in the address (?v=...) the browser may keep it for a day."""
    cache = "private, max-age=86400" if version else "private, no-cache"
    return Response(bytes(content), media_type=content_type,
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": cache})
