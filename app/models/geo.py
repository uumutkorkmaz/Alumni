"""The map's data (ddd.md 4.1.10): where people and open job postings are, and a cache of the
coordinates OpenStreetMap gave for each place name, so every place is looked up only once.

Only graduates are placed (students are not: the map answers "where are our graduates?"). A
graduate's place is the city on their profile, or else the city of their current job (Experience
without an end). A posting's place is its city; "Remote" and the like are counted, not mapped.
"""
import re
import unicodedata
from datetime import datetime

from sqlalchemy import TIMESTAMP, Boolean, CheckConstraint, Float, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import get_engine
from app.models.base import Base

REMOTE_WORDS = {"remote", "uzaktan", "online", "anywhere", "worldwide", "hybrid", "hibrit", "evden"}
RETRY_NOT_FOUND_DAYS = 7


class GeoPlace(Base):
    __tablename__ = "geo_places"
    __table_args__ = (
        UniqueConstraint("place_key", name="uq_geo_places_place_key"),
        CheckConstraint("NOT found OR (lat BETWEEN -90 AND 90 AND lon BETWEEN -180 AND 180)", name="ck_geo_places_coordinates"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    place_key: Mapped[str] = mapped_column(String(150))      # normalised name: "istanbul" for "İstanbul"
    query: Mapped[str] = mapped_column(String(150))          # the name as it was asked
    display_name: Mapped[str | None] = mapped_column(String(300))
    lat: Mapped[float | None] = mapped_column(Float())
    lon: Mapped[float | None] = mapped_column(Float())
    found: Mapped[bool] = mapped_column(Boolean())
    looked_up_at: Mapped[datetime] = mapped_column(TIMESTAMP(), server_default=text("CURRENT_TIMESTAMP"))


def place_key(name: str | None) -> str:
    """One key for the spellings of a place: "İstanbul", "Istanbul" and " istanbul " are the same."""
    s = (name or "").strip().replace("İ", "i").replace("I", "i").replace("ı", "i")
    s = unicodedata.normalize("NFKD", s.casefold())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s,-]", "", s)).strip()[:150]


def is_remote(name: str | None) -> bool:
    return place_key(name) in REMOTE_WORDS


def _rows(sql: str, **params) -> list[dict]:
    with get_engine().connect() as conn:
        return [dict(r) for r in conn.execute(text(sql), params).mappings().all()]


# --------------------------------------------------------------------------- the cache
def cached(keys: list[str]) -> dict[str, dict]:
    if not keys:
        return {}
    rows = _rows("SELECT place_key, query, display_name, lat, lon, found FROM geo_places WHERE place_key = ANY(:k)", k=keys)
    return {r["place_key"]: r for r in rows}


def missing(names: list[str]) -> list[str]:
    """The names to look up: never asked, or not found more than a week ago."""
    by_key = {}
    for n in names:
        k = place_key(n)
        if k and not is_remote(n):
            by_key.setdefault(k, n.strip())
    if not by_key:
        return []
    known = _rows(
        "SELECT place_key FROM geo_places WHERE place_key = ANY(:k) AND "
        "(found OR looked_up_at > CURRENT_TIMESTAMP - make_interval(days => :d))",
        k=list(by_key), d=RETRY_NOT_FOUND_DAYS,
    )
    done = {r["place_key"] for r in known}
    return [name for key, name in by_key.items() if key not in done]


def store(name: str, result: dict | None) -> None:
    """Save an answer: coordinates, or "not found" (asked again after a week)."""
    with get_engine().begin() as conn:
        conn.execute(
            text(
                "INSERT INTO geo_places (place_key, query, display_name, lat, lon, found) "
                "VALUES (:k, :q, :d, :lat, :lon, :f) "
                "ON CONFLICT (place_key) DO UPDATE SET query = EXCLUDED.query, display_name = EXCLUDED.display_name, "
                "lat = EXCLUDED.lat, lon = EXCLUDED.lon, found = EXCLUDED.found, looked_up_at = CURRENT_TIMESTAMP"
            ),
            {"k": place_key(name), "q": name[:150], "d": (result or {}).get("display_name", "")[:300] or None,
             "lat": (result or {}).get("lat"), "lon": (result or {}).get("lon"), "f": result is not None},
        )


def all_places() -> list[dict]:
    rows = _rows("SELECT place_key, query, display_name, lat, lon, found, looked_up_at FROM geo_places ORDER BY query")
    for r in rows:
        r["looked_up_at"] = r["looked_up_at"].strftime("%Y-%m-%d %H:%M")
    return rows


def forget_not_found() -> int:
    with get_engine().begin() as conn:
        return conn.execute(text("DELETE FROM geo_places WHERE NOT found")).rowcount


# --------------------------------------------------------------------------- what goes on the map
def people() -> list[dict]:
    """Active graduates with a place (profile city, else the current job's city)."""
    return _rows(
        "SELECT u.id, u.name, u.role, u.graduation_year, u.department, u.company, u.job_title, "
        "COALESCE(NULLIF(TRIM(u.city), ''), (SELECT e.city FROM experiences e WHERE e.user_id = u.id "
        "  AND e.end_date IS NULL AND NULLIF(TRIM(e.city), '') IS NOT NULL ORDER BY e.start_date DESC LIMIT 1)) AS city "
        "FROM users u WHERE u.status = 'active' AND u.role = 'alumni'"
    )


def open_postings() -> list[dict]:
    rows = _rows(
        "SELECT id, title, company, city, employment_type, deadline FROM job_postings "
        "WHERE is_active AND (deadline IS NULL OR deadline >= CURRENT_DATE) ORDER BY created_at DESC"
    )
    for r in rows:
        r["deadline"] = r["deadline"].isoformat() if r["deadline"] else None
    return rows


def map_data() -> dict:
    """Places with their people and postings, for the map. Also what could not be placed."""
    persons = [p for p in people() if p["city"]]
    postings = open_postings()
    names = [p["city"] for p in persons] + [j["city"] for j in postings if not is_remote(j["city"])]
    known = cached(list({place_key(n) for n in names}))
    places: dict[str, dict] = {}
    unplaced = {"people": 0, "postings": 0}

    def at(name: str) -> dict | None:
        hit = known.get(place_key(name))
        if not hit or not hit["found"]:
            return None
        return places.setdefault(hit["place_key"], {
            "key": hit["place_key"], "name": hit["query"], "full_name": hit["display_name"],
            "lat": hit["lat"], "lon": hit["lon"], "people": [], "postings": [],
        })

    for p in persons:
        spot = at(p["city"])
        if spot is None:
            unplaced["people"] += 1
            continue
        spot["people"].append({k: p[k] for k in ("id", "name", "role", "graduation_year", "company", "job_title")})
    remote = 0
    for j in postings:
        if is_remote(j["city"]):
            remote += 1
            continue
        spot = at(j["city"])
        if spot is None:
            unplaced["postings"] += 1
            continue
        spot["postings"].append({k: j[k] for k in ("id", "title", "company", "employment_type", "deadline")})
    pending = missing(names)
    return {
        "places": sorted(places.values(), key=lambda s: -(len(s["people"]) + len(s["postings"]))),
        "totals": {"people": sum(len(s["people"]) for s in places.values()),
                   "postings": sum(len(s["postings"]) for s in places.values()),
                   "remote_postings": remote, "places": len(places)},
        "unplaced": unplaced,
        "pending": len(pending),
        "pending_names": pending,
    }
