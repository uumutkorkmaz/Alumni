"""Sending a stored file (a CV or a registration document) to the browser.

The bytes come from the database (migration 0016), so this is FileResponse without a path: the file
opens in the browser (inline) under its original name.
"""
from urllib.parse import quote

from fastapi.responses import Response


def inline_file(content: bytes, media_type: str, filename: str, headers: dict | None = None) -> Response:
    quoted = quote(filename)
    disposition = (f"inline; filename*=utf-8''{quoted}" if quoted != filename
                   else f'inline; filename="{filename}"')
    return Response(content, media_type=media_type, headers={"Content-Disposition": disposition, **(headers or {})})
