from fastapi import APIRouter, Form
from fastapi.responses import HTMLResponse

from app.models import verification
from app.services import notifications
from app.views.register_view import render_verify_result


class VerifyController:
    """Email verification (ddd.md 4.1.9). Public: the person is not signed in yet.

    GET  /verify-email?token=...   the link in the mail
    POST /verify-email/resend      a new link (at most one a minute and five a day per account); the answer
                                   is the same whether the email is known or not, so it reveals no account
    """

    def __init__(self) -> None:
        self.router = APIRouter(prefix="/verify-email", tags=["Register"])
        self.router.add_api_route("", self.verify, methods=["GET"])
        self.router.add_api_route("/resend", self.resend, methods=["POST"])

    def verify(self, token: str = "") -> HTMLResponse:
        result, user = verification.verify(token)
        status = 200 if result in ("ok", "already") else 400
        return HTMLResponse(render_verify_result(result, (user or {}).get("email", "")), status_code=status)

    def resend(self, email: str = Form("")) -> HTMLResponse:
        user = verification.unverified_pending(email)
        if user and verification.may_resend(user["id"]):
            notifications.verification_link(user, verification.new_token(user["id"]))
        return HTMLResponse(render_verify_result("sent"))
