"""Email verification (ddd.md 4.1.9): after registering, the person gets a link with a single-use
token; opening it marks the email as verified. An admin approves a registration only after that.

Like the session cookie, the token itself is never stored: the database keeps its SHA-256.
"""
import hashlib
import secrets
from datetime import datetime

from sqlalchemy import TIMESTAMP, CheckConstraint, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import get_engine
from app.models.base import Base

TOKEN_HOURS = 48
RESET_HOURS = 1
RESEND_SECONDS = 60       # at most one new link a minute per account
RESENDS_PER_DAY = 5


class EmailToken(Base):
    __tablename__ = "email_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_email_tokens_token_hash"),
        CheckConstraint("purpose IN ('verify_email', 'reset_password')", name="ck_email_tokens_purpose"),
        Index("ix_email_tokens_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", name="fk_email_tokens_user_id", ondelete="CASCADE"))
    purpose: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(), server_default=text("CURRENT_TIMESTAMP"))
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMP())
    used_at: Mapped[datetime | None] = mapped_column(TIMESTAMP())


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii", "ignore")).hexdigest()


def new_token(user_id: int, purpose: str = "verify_email") -> str:
    """A fresh link token for the account; older unused ones of the same purpose stop working.
    A verification link lasts 48 hours, a password reset link 1 hour."""
    token = secrets.token_urlsafe(32)
    hours = RESET_HOURS if purpose == "reset_password" else TOKEN_HOURS
    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE email_tokens SET used_at = CURRENT_TIMESTAMP "
                 "WHERE user_id = :id AND purpose = :p AND used_at IS NULL"),
            {"id": user_id, "p": purpose},
        )
        conn.execute(
            text(
                "INSERT INTO email_tokens (user_id, purpose, token_hash, expires_at) VALUES "
                "(:id, :p, :h, CURRENT_TIMESTAMP + make_interval(hours => :hours))"
            ),
            {"id": user_id, "p": purpose, "h": _hash(token), "hours": hours},
        )
    return token


def verify(token: str) -> tuple[str, dict | None]:
    """Use a link. Returns (result, user): "ok", "already" (the email was verified before), "expired"
    or "invalid"; the user (id, name, email, status) when the token was known."""
    if not token or len(token) > 100:
        return "invalid", None
    with get_engine().begin() as conn:
        row = conn.execute(
            text(
                "SELECT t.id, t.used_at, t.expires_at < CURRENT_TIMESTAMP AS expired, u.id AS user_id, u.name, "
                "u.email, u.status, u.email_verified_at FROM email_tokens t JOIN users u ON u.id = t.user_id "
                "WHERE t.token_hash = :h AND t.purpose = 'verify_email'"
            ),
            {"h": _hash(token)},
        ).mappings().first()
        if row is None:
            return "invalid", None
        user = {"id": row["user_id"], "name": row["name"], "email": row["email"], "status": row["status"]}
        if row["email_verified_at"] is not None:
            return "already", user
        if row["used_at"] is not None:
            return "invalid", user
        if row["expired"]:
            return "expired", user
        conn.execute(text("UPDATE email_tokens SET used_at = CURRENT_TIMESTAMP WHERE id = :id"), {"id": row["id"]})
        conn.execute(
            text("UPDATE users SET email_verified_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE id = :id"),
            {"id": row["user_id"]},
        )
    return "ok", user


def may_resend(user_id: int, purpose: str = "verify_email") -> bool:
    """Not more than one link a minute, and five a day, for one account."""
    with get_engine().connect() as conn:
        row = conn.execute(
            text(
                "SELECT COUNT(*) FILTER (WHERE created_at > CURRENT_TIMESTAMP - make_interval(secs => :s)) AS recent, "
                "COUNT(*) FILTER (WHERE created_at > CURRENT_TIMESTAMP - interval '1 day') AS today "
                "FROM email_tokens WHERE user_id = :id AND purpose = :p"
            ),
            {"id": user_id, "s": RESEND_SECONDS, "p": purpose},
        ).mappings().one()
    return row["recent"] == 0 and row["today"] < RESENDS_PER_DAY


def unverified_pending(email: str) -> dict | None:
    """The account a "send the link again" request is for: pending, email not verified yet."""
    with get_engine().connect() as conn:
        row = conn.execute(
            text(
                "SELECT id, name, email FROM users WHERE lower(email) = :e AND status = 'pending' "
                "AND email_verified_at IS NULL"
            ),
            {"e": (email or "").strip().lower()},
        ).mappings().first()
    return dict(row) if row else None


def is_verified(user_id: int) -> bool:
    with get_engine().connect() as conn:
        return conn.execute(
            text("SELECT email_verified_at IS NOT NULL FROM users WHERE id = :id"), {"id": user_id}
        ).scalar_one_or_none() is True


# --------------------------------------------------------------------------- password reset ("Şifremi unuttum")
def reset_account(email: str) -> dict | None:
    """The account a "forgot my password" request is for: active accounts only."""
    with get_engine().connect() as conn:
        row = conn.execute(
            text("SELECT id, name, email FROM users WHERE lower(email) = :e AND status = 'active'"),
            {"e": (email or "").strip().lower()},
        ).mappings().first()
    return dict(row) if row else None


def reset_user(token: str) -> dict | None:
    """The active account of a valid, unused, unexpired reset link, or None."""
    if not token or len(token) > 100:
        return None
    with get_engine().connect() as conn:
        row = conn.execute(
            text(
                "SELECT u.id, u.name, u.email FROM email_tokens t JOIN users u ON u.id = t.user_id "
                "WHERE t.token_hash = :h AND t.purpose = 'reset_password' AND t.used_at IS NULL "
                "AND t.expires_at > CURRENT_TIMESTAMP AND u.status = 'active'"
            ),
            {"h": _hash(token)},
        ).mappings().first()
    return dict(row) if row else None


def reset_password(token: str, new: str, confirm: str) -> dict:
    """Set the new password with a reset link: the link is used up, every session of the account is
    ended (whoever had the old password is signed out), and the owner gets a "password changed" mail."""
    from fastapi import HTTPException

    from app.models.account import password_problem
    from app.security import hash_password
    from app.services import notifications

    user = reset_user(token)
    if user is None:
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired.")
    problem = password_problem(new or "", confirm or "")
    if problem:
        raise HTTPException(status_code=422, detail=problem)
    with get_engine().begin() as conn:
        used = conn.execute(
            text("UPDATE email_tokens SET used_at = CURRENT_TIMESTAMP WHERE token_hash = :h AND used_at IS NULL "
                 "RETURNING id"),
            {"h": _hash(token)},
        ).first()
        if used is None:  # used in the meantime
            raise HTTPException(status_code=400, detail="This reset link is invalid or has expired.")
        conn.execute(
            text("UPDATE users SET password_hash = :ph, updated_at = CURRENT_TIMESTAMP WHERE id = :id"),
            {"ph": hash_password(new), "id": user["id"]},
        )
        conn.execute(text("DELETE FROM sessions WHERE user_id = :id"), {"id": user["id"]})
    notifications.password_changed(user)
    return user
