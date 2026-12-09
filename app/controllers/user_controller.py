from fastapi import APIRouter, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError

from app import policy
from app.images import picture_response
from app.models import profile as profile_model
from app.models import registration as registration_model
from app.models import user as user_model
from app.models.user import UserCreate, UserUpdate
from app.views.user_view import render_user_detail, render_user_edit_form, render_user_list


def _year(value: str) -> int | None:
    """The year field of the form: empty means no year (allowed for academic, staff and admin)."""
    value = value.strip()
    if not value:
        return None
    if not value.isdigit():
        raise HTTPException(status_code=422, detail="graduation_year must be a whole number")
    return int(value)


class UserController:
    """Independent controller: full CRUD for users under /users, managed through the HTML view layer."""

    def __init__(self) -> None:
        self.router = APIRouter(prefix="/users", tags=["User"])
        self.router.add_api_route("", self.list, methods=["GET"])
        self.router.add_api_route("", self.create, methods=["POST"])
        self.router.add_api_route("/{user_id}/photo", self.photo, methods=["GET"])
        self.router.add_api_route("/{user_id}", self.get, methods=["GET"])
        self.router.add_api_route("/{user_id}/edit", self.edit_form, methods=["GET"])
        self.router.add_api_route("/{user_id}/edit", self.update, methods=["POST"])
        self.router.add_api_route("/{user_id}/delete", self.delete, methods=["POST"])

    def list(self) -> HTMLResponse:
        """GET /users -> listing (R): renders the users table."""
        users = policy.hide_emails(user_model.get_users())
        return HTMLResponse(render_user_list(users, registration_model.pending_count()))

    def create(
        self,
        name: str = Form(...),
        email: str = Form(...),
        role: str = Form("alumni"),
        graduation_year: str = Form(""),
        department: str = Form(...),
    ) -> RedirectResponse:
        """POST /users -> creating (C): creates the user then redirects back to the listing."""
        policy.check_role_change(None, role)
        try:
            data = UserCreate(
                name=name, email=email, role=role, graduation_year=_year(graduation_year), department=department
            )
        except ValidationError as error:
            raise HTTPException(status_code=422, detail=error.errors(include_url=False, include_context=False))
        user_model.create_user(data)
        return RedirectResponse(url="/users", status_code=303)

    def photo(self, user_id: int, v: str = "") -> Response:
        """GET /users/{id}/photo -> the profile photo (signed-in members only, see the auth middleware)."""
        found = profile_model.photo_of(user_id)
        if found is None:
            raise HTTPException(status_code=404, detail="No photo")
        content, kind, _stamp = found
        return picture_response(content, kind, v)

    def get(self, user_id: int) -> HTMLResponse:
        """GET /users/{id} -> detail page (R)."""
        user = policy.hide_emails([user_model.get_user(user_id)])[0]
        # The public profile (ddd.md 4.1.7): experience, education, certificates and activity.
        return HTMLResponse(render_user_detail(user, profile_model.sections(user_id), profile_model.activity(user_id)))

    def edit_form(self, user_id: int) -> HTMLResponse:
        """GET /users/{id}/edit -> pre-filled edit form."""
        user = user_model.get_user(user_id)
        return HTMLResponse(render_user_edit_form(user))

    def update(
        self,
        user_id: int,
        name: str = Form(...),
        email: str = Form(...),
        role: str = Form(...),
        graduation_year: str = Form(""),
        department: str = Form(...),
    ) -> RedirectResponse:
        """POST /users/{id}/edit -> updating (U): HTML forms can't send PUT/PATCH,
        so the edit form submits here instead; redirects back to the detail page."""
        policy.check_role_change(user_model.get_user(user_id)["role"], role)
        try:
            data = UserUpdate(
                name=name, email=email, role=role, graduation_year=_year(graduation_year), department=department
            )
        except ValidationError as error:
            raise HTTPException(status_code=422, detail=error.errors(include_url=False, include_context=False))
        user_model.partial_update_user(user_id, data)
        return RedirectResponse(url=f"/users/{user_id}", status_code=303)

    def delete(self, user_id: int) -> RedirectResponse:
        """POST /users/{id}/delete -> deleting (D): HTML forms can't send DELETE,
        so the delete button submits here instead; redirects back to the listing."""
        user_model.delete_user(user_id)
        return RedirectResponse(url="/users", status_code=303)
