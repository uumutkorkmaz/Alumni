from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.models import geo
from app.services import geocoding
from app.views.map_view import render_map_page


def _data() -> dict:
    """The map's data; places not known yet are queued for OpenStreetMap (the page fills in later)."""
    data = geo.map_data()
    geocoding.enqueue(data.pop("pending_names"))
    return data


class MapController:
    """The map (ddd.md 4.1.10). Signed-in members only, like the user list (it shows names).

    GET /map       the page (Leaflet + OpenStreetMap tiles)
    GET /api/map   places with their people and open postings, as JSON
    """

    def __init__(self) -> None:
        self.router = APIRouter(tags=["Map"])
        self.router.add_api_route("/map", self.page, methods=["GET"])
        self.router.add_api_route("/api/map", self.api, methods=["GET"], tags=["ApiMap"])

    def page(self) -> HTMLResponse:
        return HTMLResponse(render_map_page(_data()))

    def api(self) -> dict:
        return _data()
