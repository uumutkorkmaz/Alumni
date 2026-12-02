from fastapi import APIRouter, Form, HTTPException
from fastapi.responses import HTMLResponse

from app.models import verification
from app.services import notifications
from app.views.password_reset_view import render_forgot_page, render_reset_done, render_reset_page


class PasswordResetController:
    """"Forgot my password" by email (ddd.md 4.1.9). Public: the person cannot sign in.

    GET  /forgot-password          the form (email)
    POST /forgot-password          sends a reset link to an active account (at most one a minute, five a day);
                                   the answer is the same whether the email is known or not
    GET  /reset-password?token=    the new password form, or "invalid link"
    POST /reset-password           sets the password, uses up the link, ends every session, mails the owner
    """

    def __init__(self) -> None:
        self.router = APIRouter(tags=["Login"])
        r = self.router.add_api_route
        r("/forgot-password", self.form, methods=["GET"])
        r("/forgot-password", self.send, methods=["POST"])
        r("/reset-password", self.reset_form, methods=["GET"])
        r("/reset-password", self.reset, methods=["POST"])

    def form(self, email: str = "") -> HTMLResponse:
        return HTMLResponse(render_forgot_page(email))

    def send(self, email: str = Form("")) -> HTMLResponse:
        user = verification.reset_account(email)
        if user and verification.may_resend(user["id"], "reset_password"):
            notifications.password_reset_link(user, verification.new_token(user["id"], "reset_password"))
        return HTMLResponse(render_forgot_page(sent=True))

    def reset_form(self, token: str = "") -> HTMLResponse:
        valid = verification.reset_user(token) is not None
        return HTMLResponse(render_reset_page(token, valid), status_code=200 if valid else 400)

    def reset(self, token: str = Form(""), new: str = Form(""), confirm: str = Form("")) -> HTMLResponse:
        try:
            verification.reset_password(token, new, confirm)
        except HTTPException as error:
            valid = verification.reset_user(token) is not None
            return HTMLResponse(render_reset_page(token, valid, str(error.detail)), status_code=error.status_code)
        return HTMLResponse(render_reset_done())
