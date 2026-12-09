from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import i18n, policy
from app.models import ai as ai_model
from app.models.user import APPLICANT_ROLES, AUTHOR_ROLES, POSTER_ROLES
from app.services import ai, assistant


class ChatBody(BaseModel):
    messages: list[dict]
    page: str = ""  # the address of the page the chat was opened on


class AnnouncementDraftBody(BaseModel):
    title: str = ""
    notes: str = ""


class TranslateBody(BaseModel):
    kind: str
    id: int


class DraftBody(BaseModel):
    title: str = ""
    company: str = ""
    city: str = ""
    employment_type: str = ""
    notes: str = ""


class LetterBody(BaseModel):
    notes: str = ""


def _answer(work):
    """Run one feature; an AIError becomes {"error": message} with its status, for the page script."""
    try:
        return work()
    except ai.AIError as error:
        return JSONResponse({"error": i18n.translate_text(error.message)}, status_code=error.status)


class AIController:
    """The AI assistant's endpoints (ddd.md 4.1.11), called by the pages' scripts. Signed-in members only
    (auth middleware); each one also checks the role here.

    POST /api/ai/chat                          the assistant at the bottom right (everyone signed in)
    POST /api/ai/match/{posting_id}            CV and posting match (students, graduates)
    POST /api/ai/cover-letter/{posting_id}     cover letter draft (students, graduates)
    POST /api/ai/translate                     translate a posting or an announcement (everyone signed in)
    POST /api/ai/posting-draft                 job posting description draft (who may publish postings)
    POST /api/ai/summary/{posting_id}          summary of a posting's applications (its poster, staff, admin)
    POST /api/ai/announcement-draft            announcement draft from a title and notes (academics, staff, admins)
    POST /api/ai/about-draft                   the profile's "About you" text from the person's own profile and CV
    GET  /api/ai/status                        on or off, and how many requests are left today
    """

    def __init__(self) -> None:
        self.router = APIRouter(prefix="/api/ai", tags=["ApiAI"])
        r = self.router.add_api_route
        r("/status", self.status, methods=["GET"])
        r("/chat", self.chat, methods=["POST"])
        r("/match/{posting_id}", self.match, methods=["POST"])
        r("/cover-letter/{posting_id}", self.cover_letter, methods=["POST"])
        r("/translate", self.translate, methods=["POST"])
        r("/posting-draft", self.posting_draft, methods=["POST"])
        r("/summary/{posting_id}", self.summary, methods=["POST"])
        r("/announcement-draft", self.announcement_draft, methods=["POST"])
        r("/about-draft", self.about_draft, methods=["POST"])

    def status(self) -> dict:
        user = policy.actor()
        cfg = ai.settings()
        return {"enabled": ai.enabled(), "provider": cfg["provider"], "model": cfg["model"],
                "left_today": max(0, cfg["daily_limit"] - ai_model.used_today(user["id"]))}

    def chat(self, body: ChatBody):
        user = policy.actor()
        return _answer(lambda: assistant.chat(user, body.messages, body.page))

    def match(self, posting_id: int):
        user = policy.actor()
        if user["role"] not in APPLICANT_ROLES:
            raise HTTPException(status_code=403, detail="Only students and graduates check their fit with a posting")
        return _answer(lambda: assistant.match(user, posting_id))

    def cover_letter(self, posting_id: int, body: LetterBody | None = None):
        user = policy.actor()
        if user["role"] not in APPLICANT_ROLES:
            raise HTTPException(status_code=403, detail="Only students and graduates write cover letters")
        return _answer(lambda: assistant.cover_letter(user, posting_id, (body.notes if body else "")))

    def translate(self, body: TranslateBody):
        user = policy.actor()
        return _answer(lambda: assistant.translate(user, body.kind, body.id))

    def posting_draft(self, body: DraftBody):
        user = policy.actor()
        if user["role"] not in POSTER_ROLES:
            raise HTTPException(status_code=403, detail="Only those who publish job postings use this")
        return _answer(lambda: assistant.posting_draft(user, body.model_dump()))

    def summary(self, posting_id: int):
        user = policy.actor()
        p = ai_model.posting(posting_id)
        if p is None:
            raise HTTPException(status_code=404, detail="Job posting not found")
        if user["role"] not in ("staff", "admin") and p["posted_by_user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Only the posting's poster, staff or an admin see this summary")
        return _answer(lambda: assistant.summarize_applications(user, posting_id))

    def announcement_draft(self, body: AnnouncementDraftBody):
        user = policy.actor()
        if user["role"] not in AUTHOR_ROLES:
            raise HTTPException(status_code=403, detail="Only academics, staff and admins publish announcements")
        return _answer(lambda: assistant.announcement_draft(user, body.model_dump()))

    def about_draft(self):
        user = policy.actor()
        return _answer(lambda: assistant.about_draft(user))
