"""The AI assistant's data (ddd.md 4.1.11): the usage log behind the daily limits, the cache of answers,
and the context the prompts are built from.

Privacy: the context never carries a name, an email address or a phone number. Profiles are described
by role, department, years, skills and experience; a CV's text is read from the PDF and scrubbed of
email addresses, phone numbers, web links and the person's own name before it is used.
"""
import hashlib
import io
import json
import re
from datetime import date, datetime

from sqlalchemy import TIMESTAMP, Boolean, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import get_engine
from app.models.base import Base


class AiUsage(Base):
    __tablename__ = "ai_usage"
    __table_args__ = (Index("ix_ai_usage_user_id_created_at", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", name="fk_ai_usage_user_id", ondelete="SET NULL"))
    feature: Mapped[str] = mapped_column(String(30))
    cached: Mapped[bool] = mapped_column(Boolean(), server_default=text("false"))
    ok: Mapped[bool] = mapped_column(Boolean(), server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(), server_default=text("CURRENT_TIMESTAMP"))


class AiCache(Base):
    __tablename__ = "ai_cache"
    __table_args__ = (UniqueConstraint("cache_key", name="uq_ai_cache_cache_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    cache_key: Mapped[str] = mapped_column(String(64))
    feature: Mapped[str] = mapped_column(String(30))
    content: Mapped[str] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(), server_default=text("CURRENT_TIMESTAMP"))


def _rows(sql: str, **params) -> list[dict]:
    with get_engine().connect() as conn:
        return [dict(r) for r in conn.execute(text(sql), params).mappings().all()]


# --------------------------------------------------------------------------- usage and limits
def used_today(user_id: int) -> int:
    """Requests that reached the AI service today (cached answers do not count)."""
    return _rows(
        "SELECT COUNT(*) AS n FROM ai_usage WHERE user_id = :id AND NOT cached AND created_at >= CURRENT_DATE", id=user_id
    )[0]["n"]


def log_use(user_id: int | None, feature: str, cached: bool, ok: bool) -> None:
    with get_engine().begin() as conn:
        conn.execute(
            text("INSERT INTO ai_usage (user_id, feature, cached, ok) VALUES (:u, :f, :c, :o)"),
            {"u": user_id, "f": feature, "c": cached, "o": ok},
        )


def usage_summary() -> dict:
    rows = _rows(
        "SELECT feature, COUNT(*) FILTER (WHERE created_at >= CURRENT_DATE AND NOT cached) AS today, "
        "COUNT(*) FILTER (WHERE NOT cached) AS calls, COUNT(*) FILTER (WHERE cached) AS cached, "
        "COUNT(*) FILTER (WHERE NOT ok) AS failed FROM ai_usage GROUP BY feature ORDER BY feature"
    )
    people = _rows("SELECT COUNT(DISTINCT user_id) AS n FROM ai_usage WHERE created_at >= CURRENT_DATE")[0]["n"]
    cache = _rows("SELECT COUNT(*) AS n FROM ai_cache")[0]["n"]
    return {"features": rows, "people_today": people, "cached_answers": cache}


# --------------------------------------------------------------------------- cache
def cache_key(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def cache_get(key: str) -> dict | None:
    rows = _rows("SELECT content FROM ai_cache WHERE cache_key = :k", k=key)
    return json.loads(rows[0]["content"]) if rows else None


def cache_put(key: str, feature: str, value: dict) -> None:
    with get_engine().begin() as conn:
        conn.execute(
            text("INSERT INTO ai_cache (cache_key, feature, content) VALUES (:k, :f, :c) ON CONFLICT (cache_key) DO NOTHING"),
            {"k": key, "f": feature, "c": json.dumps(value, ensure_ascii=False)},
        )


def clear_cache() -> int:
    with get_engine().begin() as conn:
        return conn.execute(text("DELETE FROM ai_cache")).rowcount


# --------------------------------------------------------------------------- privacy
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
PHONE_RE = re.compile(r"(\+?\d[\d\s().-]{7,}\d)")
URL_RE = re.compile(r"(https?://\S+|www\.\S+)")


def scrub(textual: str | None, name: str = "") -> str:
    """Take email addresses, phone numbers, links and the person's name parts out of a text."""
    out = textual or ""
    out = EMAIL_RE.sub("[email]", out)
    out = URL_RE.sub("[link]", out)
    out = PHONE_RE.sub("[phone]", out)
    for part in (name or "").split():
        if len(part) >= 3:
            out = re.sub(re.escape(part), "[name]", out, flags=re.IGNORECASE)
    return re.sub(r"[ \t]+", " ", out).strip()


def cv_text(user_id: int, name: str = "", limit: int = 3500) -> str:
    """The text of the person's current CV (PDF), scrubbed and cut to `limit` characters, or ""."""
    rows = _rows(
        "SELECT content FROM cv_files WHERE user_id = :id AND replaced_at IS NULL ORDER BY id DESC LIMIT 1", id=user_id
    )
    if not rows:
        return ""
    return _pdf_text(rows[0]["content"], name, limit)


def cv_text_by_id(cv_id: int | None, name: str = "", limit: int = 2500) -> str:
    if not cv_id:
        return ""
    rows = _rows("SELECT content FROM cv_files WHERE id = :id", id=cv_id)
    return _pdf_text(rows[0]["content"], name, limit) if rows else ""


def _pdf_text(content, name: str, limit: int) -> str:
    if content is None:
        return ""
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(bytes(content)))
        raw = "\n".join((page.extract_text() or "") for page in reader.pages[:4])
    except Exception:  # not installed, unreadable or a scanned image: the profile is still used
        return ""
    return scrub(raw, name)[:limit]


# --------------------------------------------------------------------------- context for the prompts
def person(user_id: int, with_cv: bool = True) -> dict:
    """A person without name, email or phone: role, department, years, career profile, story, CV text."""
    rows = _rows(
        "SELECT name, role, department, graduation_year, job_title, company, city, bio FROM users WHERE id = :id", id=user_id
    )
    if not rows:
        return {}
    u = rows[0]
    name = u.pop("name")
    exp = _rows("SELECT title, company, city, start_date, end_date, description FROM experiences WHERE user_id = :id "
                "ORDER BY start_date DESC LIMIT 8", id=user_id)
    edu = _rows("SELECT school, degree, field, start_year, end_year FROM educations WHERE user_id = :id "
                "ORDER BY start_year DESC LIMIT 5", id=user_id)
    cert = _rows("SELECT name, issuer FROM certificates WHERE user_id = :id LIMIT 10", id=user_id)
    return {
        "role": u["role"], "department": u["department"], "graduation_year": u["graduation_year"],
        "current_job": " at ".join(x for x in (u["job_title"], u["company"]) if x) or None,
        "city": u["city"], "about": scrub(u["bio"], name) or None,
        "experience": [{"title": e["title"], "company": e["company"],
                        "from": e["start_date"].strftime("%Y-%m") if e["start_date"] else None,
                        "to": e["end_date"].strftime("%Y-%m") if e["end_date"] else "now",
                        "what": scrub(e["description"], name)[:400] or None} for e in exp],
        "education": [{"school": e["school"], "degree": e["degree"], "field": e["field"],
                       "years": f"{e['start_year']}-{e['end_year'] or 'now'}"} for e in edu],
        "certificates": [f"{c['name']} ({c['issuer']})" for c in cert],
        "cv_text": cv_text(user_id, name) if with_cv else "",
    }


def posting(posting_id: int) -> dict | None:
    rows = _rows(
        "SELECT id, title, company, city, employment_type, description, deadline, is_active, posted_by_user_id "
        "FROM job_postings WHERE id = :id", id=posting_id
    )
    if not rows:
        return None
    p = rows[0]
    p["deadline"] = p["deadline"].isoformat() if p["deadline"] else None
    p["description"] = scrub(p["description"])[:3000] if p["description"] else None
    return p


def announcement(announcement_id: int) -> dict | None:
    rows = _rows("SELECT id, title, content FROM announcements WHERE id = :id", id=announcement_id)
    return rows[0] if rows else None


def open_postings_brief(limit: int = 30) -> list[dict]:
    rows = _rows(
        "SELECT id, title, company, city, employment_type, deadline, LEFT(COALESCE(description, ''), 220) AS summary "
        "FROM job_postings WHERE is_active AND (deadline IS NULL OR deadline >= CURRENT_DATE) "
        "ORDER BY created_at DESC LIMIT :n", n=limit
    )
    for r in rows:
        r["deadline"] = r["deadline"].isoformat() if r["deadline"] else None
        r["summary"] = scrub(r["summary"])
    return rows


def applications_for(posting_id: int) -> list[dict]:
    """The applications to a posting, each with its applicant described without name (for the summary)."""
    rows = _rows(
        "SELECT a.id, a.status, a.cover_letter, a.cv_file_id, a.created_at, u.id AS user_id, u.name "
        "FROM applications a JOIN users u ON u.id = a.user_id WHERE a.job_posting_id = :p ORDER BY a.created_at",
        p=posting_id,
    )
    out = []
    for r in rows:
        who = person(r["user_id"], with_cv=False)
        who["cv_text"] = cv_text_by_id(r["cv_file_id"], r["name"])
        out.append({"application_id": r["id"], "name": r["name"], "status": r["status"],
                    "cover_letter": scrub(r["cover_letter"], r["name"])[:1500] or None, "applicant": who})
    return out


# --------------------------------------------------------------------------- who the person is, which postings fit them
# The level of a posting and of a person is decided here, by rules, not by the AI: the AI only explains
# and adds advice, so a student is never offered a senior role because a model guessed wrong.
EXPERIENCED_WORDS = ("senior", "specialist", "lead", "manager", "head", "principal", "expert", "consultant",
                     "architect", "kıdemli", "uzman", "müdür", "yönetici", "danışman", "sorumlu", "şef")
ENTRY_WORDS = ("intern", "trainee", "junior", "assistant", "graduate", "entry", "stajyer", "staj", "yardımcı",
               "asistan", "yeni mezun", "jr")
LEVEL_ORDER = {"entry": 0, "mid": 1, "experienced": 2}


def posting_level(p: dict) -> str:
    """entry, mid or experienced, from the title's words and the employment type."""
    title = f" {(p.get('title') or '').lower()} "
    if any(w in title for w in EXPERIENCED_WORDS):
        return "experienced"
    if p.get("employment_type") == "internship" or any(f" {w}" in title for w in ENTRY_WORDS):
        return "entry"
    return "mid"


def _months(start, end) -> int:
    if not start:
        return 0
    end = end or datetime.now().date()
    return max(0, (end.year - start.year) * 12 + end.month - start.month)


def career_stage(user_id: int) -> dict:
    """Role, years of work (internships count half), and the level of posting that suits the person."""
    u = _rows("SELECT role, graduation_year FROM users WHERE id = :id", id=user_id)
    if not u:
        return {}
    role, year = u[0]["role"], u[0]["graduation_year"]
    exp = _rows("SELECT title, start_date, end_date FROM experiences WHERE user_id = :id", id=user_id)
    def weight(title: str | None) -> int:  # internships, volunteering and projects count half
        t = (title or "").lower()
        return 2 if posting_level({"title": t}) == "entry" or any(w in t for w in ("volunteer", "gönüllü", "project", "proje")) else 1

    months = sum(_months(e["start_date"], e["end_date"]) // weight(e["title"]) for e in exp)
    years = round(months / 12, 1)
    if role == "student":
        level = "entry"
        stage = ("a student: internships, part-time work and entry level roles; a full-time role only when it is "
                 "entry level and they graduate within a year")
    elif role == "alumni":
        level = "entry" if years < 1 else "mid" if years < 3 else "experienced"
        stage = f"a graduate with about {years} years of work experience"
    else:
        level, stage = None, "does not apply to job postings"
    return {"role": role, "graduation_year": year, "work_years": years, "suits_level": level, "stage": stage}


def fit_level(stage: dict, p: dict) -> str:
    """yes, maybe or no: does the posting's level suit the person's stage? n/a for those who do not apply."""
    level, mine = posting_level(p), stage.get("suits_level")
    if not mine:
        return "n/a"
    if stage["role"] == "student":
        if level == "experienced":
            return "no"
        if p.get("employment_type") in ("internship", "part_time"):
            return "yes"
        grad = stage.get("graduation_year")
        soon = bool(grad) and grad <= datetime.now().year + 1
        return "maybe" if level == "entry" and (soon or p.get("employment_type") == "contract") else "no"
    if p.get("employment_type") == "internship" and mine != "entry":
        return "no"  # a graduate with work experience is past internships
    gap = LEVEL_ORDER[level] - LEVEL_ORDER[mine]
    if gap == 0:
        return "yes"
    if gap == 1:
        return "maybe"
    if gap < 0:  # an experienced person and an internship or an entry role
        return "no" if p.get("employment_type") == "internship" or gap <= -2 else "maybe"
    return "no"


def postings_for(user_id: int, limit: int = 30) -> list[dict]:
    """The open postings, each with its level, whether it suits this person, and whether they applied or saved it.
    The ones that suit come first."""
    stage = career_stage(user_id)
    rows = _rows(
        "SELECT p.id, p.title, p.company, p.city, p.employment_type, p.deadline, "
        "LEFT(COALESCE(p.description, ''), 160) AS summary, "
        "EXISTS (SELECT 1 FROM applications a WHERE a.job_posting_id = p.id AND a.user_id = :u "
        "        AND a.status <> 'withdrawn') AS applied, "
        "EXISTS (SELECT 1 FROM saved_postings s WHERE s.job_posting_id = p.id AND s.user_id = :u) AS saved "
        "FROM job_postings p WHERE p.is_active AND (p.deadline IS NULL OR p.deadline >= CURRENT_DATE) "
        "ORDER BY p.created_at DESC LIMIT :n", u=user_id, n=limit,
    )
    order = {"yes": 0, "maybe": 1, "no": 2, "n/a": 3}
    for r in rows:
        r["deadline"] = r["deadline"].isoformat() if r["deadline"] else None
        r["summary"] = scrub(r["summary"]) or None
        r["level"] = posting_level(r)
        r["suits_you"] = fit_level(stage, r)
    return sorted(rows, key=lambda r: (order[r["suits_you"]], r["applied"]))


def current_cv(user_id: int) -> dict | None:
    rows = _rows("SELECT id, original_name, uploaded_at FROM cv_files WHERE user_id = :id AND replaced_at IS NULL "
                 "ORDER BY id DESC LIMIT 1", id=user_id)
    return rows[0] if rows else None


def profile_gaps(user_id: int) -> list[str]:
    """What is missing from a student's or graduate's career profile, so they can be told what to fill in."""
    u = _rows("SELECT bio, city FROM users WHERE id = :id", id=user_id)
    if not u:
        return []

    def count(table: str) -> int:
        return _rows(f"SELECT COUNT(*) AS n FROM {table} WHERE user_id = :id", id=user_id)[0]["n"]

    gaps = []
    if not (u[0]["bio"] or "").strip():
        gaps.append("about text (skills, interests)")
    if not count("experiences"):
        gaps.append("experience (internships, projects, part-time work)")
    if not count("educations"):
        gaps.append("education")
    if not count("certificates"):
        gaps.append("certificates")
    if not current_cv(user_id):
        gaps.append("a CV (PDF)")
    if not u[0]["city"]:
        gaps.append("city")
    return gaps


def community_stats() -> dict:
    """Numbers about the graduates and the postings, without a single name (for academics, staff and admins)."""
    def one(sql: str) -> int:
        return _rows(sql)[0]["n"]

    def top(column: str) -> list[str]:
        rows = _rows(f"SELECT {column} AS k, COUNT(*) AS n FROM users WHERE role = 'alumni' AND status = 'active' "
                     f"AND COALESCE({column}, '') <> '' GROUP BY {column} ORDER BY n DESC, k LIMIT 8")
        return [f"{r['k']} ({r['n']})" for r in rows]

    by_type = _rows("SELECT employment_type AS k, COUNT(*) AS n FROM job_postings WHERE is_active "
                    "AND (deadline IS NULL OR deadline >= CURRENT_DATE) GROUP BY employment_type ORDER BY n DESC")
    return {
        "active_graduates": one("SELECT COUNT(*) AS n FROM users WHERE role = 'alumni' AND status = 'active'"),
        "active_students": one("SELECT COUNT(*) AS n FROM users WHERE role = 'student' AND status = 'active'"),
        "graduates_with_a_company": one("SELECT COUNT(*) AS n FROM users WHERE role = 'alumni' AND status = 'active' "
                                        "AND COALESCE(company, '') <> ''"),
        "graduates_top_companies": top("company"),
        "graduates_top_job_titles": top("job_title"),
        "graduates_top_cities": top("city"),
        "open_postings_by_type": [f"{r['k']} ({r['n']})" for r in by_type],
        "applications_last_30_days": one("SELECT COUNT(*) AS n FROM applications "
                                         "WHERE created_at >= CURRENT_DATE - INTERVAL '30 days'"),
    }


def my_postings(user_id: int) -> list[dict]:
    """The postings this person published, with their application counts (for those who publish)."""
    rows = _rows(
        "SELECT p.id, p.title, p.employment_type, p.is_active, p.deadline, "
        "COUNT(a.id) FILTER (WHERE a.status <> 'withdrawn') AS applications, "
        "COUNT(a.id) FILTER (WHERE a.status = 'submitted') AS waiting_for_a_decision "
        "FROM job_postings p LEFT JOIN applications a ON a.job_posting_id = p.id "
        "WHERE p.posted_by_user_id = :u GROUP BY p.id ORDER BY p.id DESC LIMIT 10", u=user_id)
    for r in rows:
        r["deadline"] = r["deadline"].isoformat() if r["deadline"] else None
    return rows


# --------------------------------------------------------------------------- what the assistant knows about a page
def admin_stats() -> dict:
    """The site's numbers for an admin, without a single name: accounts, registrations, content, AI use."""
    roles = _rows("SELECT role AS k, COUNT(*) AS n FROM users WHERE status = 'active' GROUP BY role ORDER BY role")
    status = _rows("SELECT status AS k, COUNT(*) AS n FROM users GROUP BY status ORDER BY status")
    pending = _rows(
        "SELECT COUNT(*) FILTER (WHERE email_verified_at IS NOT NULL) AS verified, "
        "COUNT(*) FILTER (WHERE email_verified_at IS NULL) AS not_verified, "
        "MIN(created_at)::date AS oldest FROM users WHERE status = 'pending'")[0]
    apps = _rows("SELECT status AS k, COUNT(*) AS n FROM applications GROUP BY status ORDER BY status")
    usage = usage_summary()
    return {
        "today": date.today().isoformat(),
        "active_accounts_by_role": {r["k"]: r["n"] for r in roles},
        "accounts_by_status": {r["k"]: r["n"] for r in status},
        "pending_registrations": {
            "ready_to_approve_email_verified": pending["verified"],
            "waiting_for_email_verification": pending["not_verified"],
            "oldest_since": pending["oldest"].isoformat() if pending["oldest"] else None,
        },
        "open_postings": _rows("SELECT COUNT(*) AS n FROM job_postings WHERE is_active "
                               "AND (deadline IS NULL OR deadline >= CURRENT_DATE)")[0]["n"],
        "applications_by_status": {r["k"]: r["n"] for r in apps},
        "announcements_last_30_days": _rows("SELECT COUNT(*) AS n FROM announcements "
                                            "WHERE created_at >= CURRENT_DATE - INTERVAL '30 days'")[0]["n"],
        "ai_use_today": {"people": usage["people_today"],
                         "requests": sum(f["today"] for f in usage["features"]),
                         "failed_all_time": sum(f["failed"] for f in usage["features"])},
    }


def member_card(user_id: int) -> dict | None:
    """Another member's public career card (what /users/<id> shows every member), without name or CV."""
    p = person(user_id, with_cv=False)
    if not p or p.get("role") == "admin":
        return None
    p.pop("cv_text", None)
    return p
