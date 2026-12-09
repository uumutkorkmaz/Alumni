from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError

from app import images, policy
from app.models import announcement as announcement_model
from app.models import user as user_model
from app.models.user import AUTHOR_ROLES
from app.models.announcement import AnnouncementCreate, AnnouncementUpdate
from app.views.announcement_view import (
    render_announcement_detail,
    render_announcement_edit_form,
    render_announcement_list,
)


def _authors() -> list[dict]:
    """The accounts that may publish (academic, staff, admin), for the author list of the forms."""
    return [u for u in user_model.get_users() if u["role"] in AUTHOR_ROLES]


def read_image(upload: UploadFile | None) -> tuple[bytes | None, str | None, str | None]:
    """(bytes, type, None) for a chosen picture, (None, None, None) when none was chosen, or
    (None, None, error) when it is not a good picture. Reads at most one byte over the limit."""
    if upload is None or not upload.filename:
        return None, None, None
    content = upload.file.read(images.IMAGE_MAX_BYTES + 1)
    if not content:
        return None, None, None
    kind, error = images.check(content, images.IMAGE_MAX_BYTES)
    return (content, kind, None) if error is None else (None, None, error)


class AnnouncementController:
    """Independent controller: full CRUD for announcements under /announcements, via HTML pages."""

    def __init__(self) -> None:
        self.router = APIRouter(prefix="/announcements", tags=["Announcement"])
        self.router.add_api_route("", self.list, methods=["GET"])
        self.router.add_api_route("", self.create, methods=["POST"])
        self.router.add_api_route("/{announcement_id}", self.get, methods=["GET"])
        self.router.add_api_route("/{announcement_id}/image", self.image, methods=["GET"])
        self.router.add_api_route("/{announcement_id}/edit", self.edit_form, methods=["GET"])
        self.router.add_api_route("/{announcement_id}/edit", self.update, methods=["POST"])
        self.router.add_api_route("/{announcement_id}/delete", self.delete, methods=["POST"])

    def list(self) -> HTMLResponse:
        return HTMLResponse(
            render_announcement_list(announcement_model.get_feed(), _authors())
        )

    def create(
        self,
        title: str = Form(...),
        content: str = Form(...),
        author_id: str = Form(""),
        image: UploadFile | None = File(None),
    ) -> Response:
        content_bytes, content_type, error = read_image(image)
        if error:  # show the form again with what was typed
            draft = {"title": title, "content": content, "author_id": int(author_id) if author_id.isdigit() else None}
            return HTMLResponse(
                render_announcement_list(announcement_model.get_feed(), _authors(), error, draft), status_code=422
            )
        try:
            data = AnnouncementCreate(
                title=title, content=content, author_id=policy.author_for(int(author_id) if author_id.isdigit() else None)
            )
        except ValidationError as error:
            raise HTTPException(status_code=422, detail=error.errors(include_url=False, include_context=False))
        created = announcement_model.create_announcement(data)
        if content_bytes:
            announcement_model.set_image(created["id"], content_bytes, content_type)
        return RedirectResponse(url="/announcements", status_code=303)

    def get(self, announcement_id: int) -> HTMLResponse:
        announcement = announcement_model.get_post(announcement_id)
        return HTMLResponse(render_announcement_detail(announcement))

    def image(self, announcement_id: int) -> Response:
        found = announcement_model.get_image(announcement_id)
        if found is None:
            raise HTTPException(status_code=404, detail="This announcement has no image")
        content, content_type, version = found
        return images.picture_response(content, content_type, version)

    def edit_form(self, announcement_id: int) -> HTMLResponse:
        announcement = announcement_model.get_announcement(announcement_id)
        return HTMLResponse(render_announcement_edit_form(announcement, _authors()))

    # HTML forms can only send GET/POST, so update and delete use POST sub-routes.
    def update(
        self,
        announcement_id: int,
        title: str = Form(...),
        content: str = Form(...),
        author_id: str = Form(""),
        image: UploadFile | None = File(None),
        remove_image: str = Form(""),
    ) -> Response:
        content_bytes, content_type, error = read_image(image)
        if error:
            draft = {"title": title, "content": content, "author_id": int(author_id) if author_id.isdigit() else None,
                     "remove_image": bool(remove_image)}
            return HTMLResponse(
                render_announcement_edit_form(
                    announcement_model.get_announcement(announcement_id), _authors(), error, draft
                ),
                status_code=422,
            )
        try:
            data = AnnouncementUpdate(
                title=title, content=content,
                author_id=int(author_id) if (policy.is_admin() and author_id.isdigit())
                else announcement_model.get_announcement(announcement_id)["author_id"],
            )
        except ValidationError as error:
            raise HTTPException(status_code=422, detail=error.errors(include_url=False, include_context=False))
        announcement_model.partial_update_announcement(announcement_id, data)
        if content_bytes:
            announcement_model.set_image(announcement_id, content_bytes, content_type)
        elif remove_image:
            announcement_model.clear_image(announcement_id)
        return RedirectResponse(url=f"/announcements/{announcement_id}", status_code=303)

    def delete(self, announcement_id: int) -> RedirectResponse:
        announcement_model.delete_announcement(announcement_id)
        return RedirectResponse(url="/announcements", status_code=303)
