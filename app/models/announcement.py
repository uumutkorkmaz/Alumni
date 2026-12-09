from datetime import datetime

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import TIMESTAMP, CheckConstraint, ForeignKey, Index, LargeBinary, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import get_engine
from app.models.base import Base
from app.models.user import AUTHOR_ROLES, require_role

# Reads join the author's account, so pages keep showing a name ("By Department Office").
# An announcement whose author account was deleted (ON DELETE SET NULL) shows "Department".
SELECT = (
    "SELECT a.id, a.title, a.content, a.author_id, COALESCE(u.name, 'Department') AS author, a.created_at, "
    "(a.image IS NOT NULL) AS has_image, a.updated_at AS image_version "
    "FROM announcements a LEFT JOIN users u ON u.id = a.author_id"
)
# The feed also shows who wrote the post (photo, title or position); never the photo bytes.
FEED_SELECT = (
    "SELECT a.id, a.title, a.content, a.author_id, COALESCE(u.name, 'Department') AS author, a.created_at, "
    "(a.image IS NOT NULL) AS has_image, a.updated_at AS image_version, "
    "u.role AS author_role, u.title AS author_title, u.position AS author_position, "
    "u.department AS author_department, u.photo_updated_at AS author_photo, "
    # the age is worked out by the database: created_at was written with the database's own clock
    "EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - a.created_at))::bigint AS age_seconds "
    "FROM announcements a LEFT JOIN users u ON u.id = a.author_id"
)


class Announcement(Base):
    """ORM model for the announcements table (ddd.md sections 4.2 and 4.1.1)."""

    __tablename__ = "announcements"
    __table_args__ = (
        Index("ix_announcements_author_id", "author_id"),
        CheckConstraint(
            "(image IS NULL AND image_type IS NULL) OR "
            "(image IS NOT NULL AND image_type IN ('image/jpeg', 'image/png', 'image/webp'))",
            name="ck_announcements_image",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text())
    # Who published it: an academic, staff or admin account (checked by the model, ddd.md 4.1.1).
    author_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_announcements_author_id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(), server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(TIMESTAMP(), server_default=text("CURRENT_TIMESTAMP"))
    # The picture of the post (migration 0017, ddd.md 4.1.12): the bytes in the row.
    image: Mapped[bytes | None] = mapped_column(LargeBinary(), deferred=True)
    image_type: Mapped[str | None] = mapped_column(String(20))

    def __repr__(self) -> str:
        return f"<Announcement id={self.id} title={self.title!r}>"


class AnnouncementCreate(BaseModel):
    title: str = Field(max_length=200)
    content: str
    # Filled by the controller with the signed-in user; only an admin may name another author.
    author_id: int | None = None


class AnnouncementUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    content: str | None = None
    author_id: int | None = None


def _to_dict(row) -> dict:
    announcement = dict(row)
    announcement["created_dt"] = announcement["created_at"]
    announcement["created_at"] = announcement["created_at"].strftime("%Y-%m-%d %H:%M")
    return announcement


def _public(announcement: dict) -> dict:
    """The JSON object of an announcement: the image is named, never sent inline."""
    version = announcement.pop("image_version", None)
    announcement.pop("created_dt", None)
    announcement["image_url"] = (
        f"/announcements/{announcement['id']}/image?v={int(version.timestamp())}"
        if announcement["has_image"] and version else None
    )
    return announcement


def _check_author(author_id: int) -> None:
    require_role(author_id, AUTHOR_ROLES, "publish an announcement")


def create_announcement(data: AnnouncementCreate) -> dict:
    if data.author_id is None:
        raise HTTPException(status_code=422, detail="author_id is required")
    _check_author(data.author_id)
    with get_engine().begin() as conn:
        new_id = conn.execute(
            text(
                "INSERT INTO announcements (title, content, author_id) "
                "VALUES (:title, :content, :author_id) RETURNING id"
            ),
            data.model_dump(),
        ).scalar_one()
    return get_announcement(new_id)


def get_announcements() -> list[dict]:
    with get_engine().connect() as conn:
        rows = conn.execute(text(f"{SELECT} ORDER BY a.id")).mappings().all()
    return [_public(_to_dict(row)) for row in rows]


def get_announcement(announcement_id: int) -> dict:
    with get_engine().connect() as conn:
        row = conn.execute(text(f"{SELECT} WHERE a.id = :id"), {"id": announcement_id}).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    return _public(_to_dict(row))


def get_feed() -> list[dict]:
    """The posts of the feed page, newest first, with the author's details (no image bytes)."""
    with get_engine().connect() as conn:
        rows = conn.execute(text(f"{FEED_SELECT} ORDER BY a.created_at DESC, a.id DESC")).mappings().all()
    return [_public_keep(_to_dict(row)) for row in rows]


def get_post(announcement_id: int) -> dict:
    """One post for the detail page, with the author's details."""
    with get_engine().connect() as conn:
        row = conn.execute(text(f"{FEED_SELECT} WHERE a.id = :id"), {"id": announcement_id}).mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    return _public_keep(_to_dict(row))


def _public_keep(announcement: dict) -> dict:
    """Like _public, but keeps created_dt (the pages show "2 hours ago")."""
    created = announcement["created_dt"]
    announcement = _public(announcement)
    announcement["created_dt"] = created
    return announcement


def get_image(announcement_id: int) -> tuple[bytes, str, str] | None:
    """(bytes, type, version) of the picture, or None when the post has none. 404 for an unknown post."""
    with get_engine().connect() as conn:
        row = conn.execute(
            text("SELECT image, image_type, updated_at FROM announcements WHERE id = :id"), {"id": announcement_id}
        ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    if row[0] is None:
        return None
    return bytes(row[0]), row[1], str(int(row[2].timestamp()))


def set_image(announcement_id: int, content: bytes, content_type: str) -> dict:
    with get_engine().begin() as conn:
        done = conn.execute(
            text(
                "UPDATE announcements SET image = :image, image_type = :type, updated_at = CURRENT_TIMESTAMP "
                "WHERE id = :id RETURNING id"
            ),
            {"image": content, "type": content_type, "id": announcement_id},
        ).first()
    if done is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    return get_announcement(announcement_id)


def clear_image(announcement_id: int) -> dict:
    with get_engine().begin() as conn:
        done = conn.execute(
            text(
                "UPDATE announcements SET image = NULL, image_type = NULL, updated_at = CURRENT_TIMESTAMP "
                "WHERE id = :id RETURNING id"
            ),
            {"id": announcement_id},
        ).first()
    if done is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    return get_announcement(announcement_id)


def _update(announcement_id: int, fields: dict) -> dict:
    if not fields:
        return get_announcement(announcement_id)
    for key in ("title", "content", "author_id"):
        if key in fields and fields[key] is None:
            raise HTTPException(status_code=422, detail=f"{key} cannot be empty")
    if "author_id" in fields:
        _check_author(fields["author_id"])
    # Keys come from the Pydantic model's own field names, never from user input.
    assignments = ", ".join(f"{key} = :{key}" for key in fields)
    with get_engine().begin() as conn:
        updated = conn.execute(
            text(
                f"UPDATE announcements SET {assignments}, updated_at = CURRENT_TIMESTAMP "
                "WHERE id = :id RETURNING id"
            ),
            {**fields, "id": announcement_id},
        ).first()
    if updated is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
    return get_announcement(announcement_id)


def update_announcement(announcement_id: int, data: AnnouncementCreate) -> dict:
    return _update(announcement_id, data.model_dump())


def partial_update_announcement(announcement_id: int, data: AnnouncementUpdate) -> dict:
    return _update(announcement_id, data.model_dump(exclude_unset=True))


def delete_announcement(announcement_id: int) -> None:
    with get_engine().begin() as conn:
        deleted = conn.execute(
            text("DELETE FROM announcements WHERE id = :id RETURNING id"), {"id": announcement_id}
        ).first()
    if deleted is None:
        raise HTTPException(status_code=404, detail="Announcement not found")
