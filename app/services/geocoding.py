"""Outbound service: place names to coordinates with OpenStreetMap Nominatim (ddd.md 4.1.10, README
"Outbound services: Maps").

Nominatim is free and needs no key, under its usage policy (operations.osmfoundation.org/policies/nominatim):
at most one request a second, an identifying User-Agent, and results cached instead of asked again.
So every place is looked up once, on one background thread, one second apart, and the answer is kept in
the geo_places table. Pages never wait for it: they show what is known and say how many are still
being located. Settings (all optional):

    GEOCODER_ENABLED      1 (default) or 0 to never call the service
    GEOCODER_URL          https://nominatim.openstreetmap.org/search
    GEOCODER_USER_AGENT   how the app introduces itself to the service
"""
import json
import logging
import os
import queue
import sys
import threading
import time
import urllib.parse
import urllib.request

from app.models import geo

logger = logging.getLogger("alumni.geo")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    out = logging.StreamHandler(sys.stdout)
    out.setFormatter(logging.Formatter("%(asctime)s  GEO %(message)s", "%H:%M:%S"))
    logger.addHandler(out)

MIN_GAP_SECONDS = 1.1  # the usage policy: at most one request a second


def settings() -> dict:
    return {
        "enabled": os.environ.get("GEOCODER_ENABLED", "1") != "0",
        "url": os.environ.get("GEOCODER_URL", "https://nominatim.openstreetmap.org/search"),
        "user_agent": os.environ.get("GEOCODER_USER_AGENT", "AlumniTrackingSystem/1.0 (university course project)"),
    }


_last_call = 0.0
_call_lock = threading.Lock()


def lookup(name: str) -> dict | None:
    """Ask Nominatim for one place. {"lat", "lon", "display_name"}, None when nothing matches.
    Raises on a network or service error (the caller keeps the name to try later)."""
    global _last_call
    cfg = settings()
    params = urllib.parse.urlencode({"q": name, "format": "jsonv2", "limit": 1, "addressdetails": 0})
    request = urllib.request.Request(
        f"{cfg['url']}?{params}",
        headers={"User-Agent": cfg["user_agent"], "Accept-Language": "tr,en"},
    )
    with _call_lock:  # one request at a time, one second apart
        wait = MIN_GAP_SECONDS - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(request, timeout=10) as answer:
                data = json.loads(answer.read().decode("utf-8"))
        finally:
            _last_call = time.monotonic()
    if not data:
        return None
    first = data[0]
    return {"lat": float(first["lat"]), "lon": float(first["lon"]), "display_name": first.get("display_name", "")}


def locate_now(name: str) -> str:
    """Look one place up and store the answer. Returns "found", "not found" or "error: ..."."""
    try:
        result = lookup(name)
    except Exception as error:  # network or service problem: not stored, so it is tried again later
        logger.info(f"FAILED {name!r}: {type(error).__name__}: {str(error)[:120]}")
        return f"error: {type(error).__name__}"
    geo.store(name, result)
    logger.info(f"{'found' if result else 'not found'} {name!r}"
                + (f" -> {result['lat']:.4f}, {result['lon']:.4f}" if result else ""))
    return "found" if result else "not found"


# --------------------------------------------------------------------------- the background worker
_queue: "queue.Queue[str]" = queue.Queue()
_queued: set[str] = set()
_set_lock = threading.Lock()
_worker: threading.Thread | None = None


def _run() -> None:
    while True:
        name = _queue.get()
        try:
            locate_now(name)
        finally:
            with _set_lock:
                _queued.discard(geo.place_key(name))
            _queue.task_done()


def enqueue(names: list[str]) -> int:
    """Queue the places that are not known yet; returns how many were added. Returns at once."""
    global _worker
    if not settings()["enabled"]:
        return 0
    added = 0
    with _set_lock:
        for name in names:
            key = geo.place_key(name)
            if key and key not in _queued:
                _queued.add(key)
                _queue.put(name)
                added += 1
        if added and (_worker is None or not _worker.is_alive()):
            _worker = threading.Thread(target=_run, name="geocoder", daemon=True)
            _worker.start()
    return added


def queued() -> int:
    with _set_lock:
        return len(_queued)
