"""Outbound service: email over SMTP (ddd.md 4.1.9, README "Outbound services: mailing").

The settings come from the environment (.env, never committed):

    MAIL_HOST, MAIL_PORT      the SMTP server, e.g. live.smtp.mailtrap.io and 587 (STARTTLS)
    MAIL_USERNAME, MAIL_PASSWORD
    MAIL_FROM                 "Name <address>" the mail comes from
    MAIL_REDIRECT_TO          optional: send every mail to this one address instead (for testing)

Sending happens on a background thread, so a page never waits for the mail server, and a failure
never breaks the request: it is written to the log (stdout and logs/mail.log). Without MAIL_HOST the
mail is not sent at all, only logged, so the app also runs without a mail account.
"""
import logging
import os
import queue
import smtplib
import ssl
import sys
import threading
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, parseaddr
from pathlib import Path

LOG_FILE = Path(__file__).resolve().parents[2] / "logs" / "mail.log"

logger = logging.getLogger("alumni.mail")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    out = logging.StreamHandler(sys.stdout)
    out.setFormatter(logging.Formatter("%(asctime)s  MAIL %(message)s", "%H:%M:%S"))
    logger.addHandler(out)
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        file = logging.FileHandler(LOG_FILE, encoding="utf-8")
        file.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%Y-%m-%d %H:%M:%S"))
        logger.addHandler(file)
    except OSError:
        pass


@dataclass
class Mail:
    to: str            # one address
    subject: str
    text: str          # plain text version
    html: str          # HTML version
    kind: str = ""     # what it is, for the log (e.g. "verify_email")


def settings() -> dict:
    return {
        "host": os.environ.get("MAIL_HOST", "").strip(),
        "port": int(os.environ.get("MAIL_PORT", "587") or 587),
        "username": os.environ.get("MAIL_USERNAME", "").strip(),
        "password": os.environ.get("MAIL_PASSWORD", "").strip(),
        "sender": os.environ.get("MAIL_FROM", "Alumni Tracking <no-reply@alumni-tracking.local>").strip(),
        "redirect": os.environ.get("MAIL_REDIRECT_TO", "").strip(),
    }


def enabled() -> bool:
    return bool(settings()["host"])


def status() -> dict:
    """The settings for the admin panel: everything but the password, which is only "set" or not."""
    cfg = settings()
    return {
        "enabled": bool(cfg["host"]), "host": cfg["host"], "port": cfg["port"], "username": cfg["username"],
        "password_set": bool(cfg["password"]), "sender": cfg["sender"], "redirect": cfg["redirect"],
        "base_url": os.environ.get("APP_BASE_URL", "http://localhost:8000"),
    }


def recent(limit: int = 20) -> list[str]:
    """The latest lines of logs/mail.log, newest first."""
    try:
        lines = LOG_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [line for line in reversed(lines) if line.strip()][:limit]


def _mask(address: str) -> str:
    """In the log only the first letters of the name part: "ay***@example.com"."""
    name, _, domain = address.partition("@")
    return f"{name[:2]}***@{domain}" if domain else "***"


def _build(mail: Mail, cfg: dict) -> tuple[EmailMessage, str]:
    to = mail.to
    subject = mail.subject
    if cfg["redirect"]:
        # Testing: everything goes to one address; the subject says who it was meant for.
        subject = f"[{to}] {subject}"
        to = cfg["redirect"]
    msg = EmailMessage()
    name, address = parseaddr(cfg["sender"])
    msg["From"] = formataddr((name or "Alumni Tracking", address))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain=address.partition("@")[2] or "alumni-tracking.local")
    if cfg["redirect"]:
        msg["X-Original-To"] = mail.to
    msg.set_content(mail.text)
    msg.add_alternative(mail.html, subtype="html")
    return msg, to


def _send_now(mail: Mail) -> bool:
    cfg = settings()
    if not cfg["host"]:
        logger.info(f"not sent (no MAIL_HOST): {mail.kind} to {_mask(mail.to)}: {mail.subject}")
        return False
    msg, to = _build(mail, cfg)
    try:
        if cfg["port"] == 465:
            server = smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=20, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(cfg["host"], cfg["port"], timeout=20)
        with server as smtp:
            if cfg["port"] != 465:
                smtp.starttls(context=ssl.create_default_context())
            if cfg["username"]:
                smtp.login(cfg["username"], cfg["password"])
            smtp.send_message(msg)
    except Exception as error:  # never let a mail break the request; the reason goes to the log
        logger.info(f"FAILED {mail.kind} to {_mask(mail.to)}: {type(error).__name__}: {str(error)[:160]}")
        return False
    via = f" (redirected to {_mask(to)})" if cfg["redirect"] else ""
    logger.info(f"sent {mail.kind} to {_mask(mail.to)}{via}: {mail.subject}")
    return True


# --------------------------------------------------------------------------- the background sender
_queue: "queue.Queue[Mail]" = queue.Queue()
_worker: threading.Thread | None = None
_lock = threading.Lock()


def _run() -> None:
    while True:
        mail = _queue.get()
        try:
            _send_now(mail)
        finally:
            _queue.task_done()


def send(mail: Mail) -> None:
    """Queue a mail; it is sent on the background thread. Returns at once."""
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, name="mailer", daemon=True)
            _worker.start()
    _queue.put(mail)


def send_and_wait(mail: Mail) -> bool:
    """Send right now and say whether it went (the CLI test command uses this)."""
    return _send_now(mail)
