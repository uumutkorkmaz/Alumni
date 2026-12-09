"""A person's round picture (ddd.md 4.1.12): their profile photo, or their initials when they have none.

Used by the users page, the profile, the navbar and the announcements feed, so every face looks the same.
`photo_version` is the user's photo_updated_at (any value that changes when the photo changes), or
None/"" when they have no photo. The address carries it (?v=...), so a new photo shows at once while an
unchanged one may stay in the browser's cache.
"""
from html import escape

from app.views.layout import initials

SIZES = ("xs", "sm", "md", "lg", "xl")  # 28, 36, 48, 72, 112 px (people.css)


def photo_url(user_id: int, photo_version) -> str:
    stamp = str(photo_version).replace(" ", "T") if photo_version else ""
    return f"/users/{int(user_id)}/photo?v={escape(stamp, quote=True)}"


def avatar(user_id: int | None, name: str, photo_version=None, size: str = "md", extra_class: str = "") -> str:
    size = size if size in SIZES else "md"
    cls = f"avatar avatar-{size}" + (f" {extra_class}" if extra_class else "")
    if user_id and photo_version:
        return (f'<img class="{cls}" src="{photo_url(user_id, photo_version)}" alt="{escape(name or "", quote=True)}" '
                f'loading="lazy" decoding="async" />')
    return f'<span class="{cls} avatar-initials" aria-hidden="true">{initials(name or "?")}</span>'
