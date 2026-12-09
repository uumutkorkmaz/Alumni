"""The AI features (ddd.md 4.1.11): chat, fit check, cover letter, translation, drafts, summary. Each one builds its prompt from app/models/ai.py (no names,
emails or phone numbers), asks app/services/ai.py, keeps to the person's daily limit, and caches what
can be reused. Answers come in the page's language (TR or EN). The AI only suggests; nothing is saved
or sent on the person's behalf.
"""
import json

from app import i18n
from app.models import ai as ai_model
from app.services import ai

LANG_NAME = {"tr": "Turkish", "en": "English"}


def _language() -> str:
    return LANG_NAME.get(i18n.lang(), "Turkish")


def _system(extra: str) -> dict:
    return {"role": "system", "content": (
        "You are the career assistant of İz, the alumni network of Istanbul University, Faculty of Economics, "
        "Management Information Systems (MIS / YBS). You help students and graduates with jobs, internships, CVs and "
        f"careers, and the people who publish job postings. Answer in {_language()}. Be concrete, friendly and short. "
        "Never invent job postings, people, companies or facts that are not in the data you are given; when you do "
        "not know, say so. The site removes names, email addresses, phone numbers and links from profiles and CVs "
        "before you see them (shown as [name], [email], [phone], [link] or simply left out): never mention this, "
        "never say they are missing and never ask for them. " + extra)}


def _check_limit(user: dict) -> None:
    limit = ai.settings()["daily_limit"]
    if ai_model.used_today(user["id"]) >= limit:
        raise ai.AIError(f"You reached today's limit of {limit} AI requests. Try again tomorrow.", 429)


def _run(user: dict, feature: str, call, key: str | None = None):
    """Cached answer if there is one; otherwise check the limit, call, cache, log."""
    if key:
        hit = ai_model.cache_get(key)
        if hit is not None:
            ai_model.log_use(user["id"], feature, cached=True, ok=True)
            return hit
    _check_limit(user)
    try:
        result = call()
    except ai.AIError:
        ai_model.log_use(user["id"], feature, cached=False, ok=False)
        raise
    ai_model.log_use(user["id"], feature, cached=False, ok=True)
    if key:
        ai_model.cache_put(key, feature, result)
    return result


def _dump(value) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


# --------------------------------------------------------------------------- who is asking
# Each role is spoken to differently; the level rules (app/models/ai.py) decide which postings suit whom.
ROLE_GUIDE = {
    "student": (
        "The person is a STUDENT of MIS. Help them win internships, part-time work and their first job. Recommend only "
        "postings from suit_you (then possible_but_a_stretch, saying why); never recommend one from do_not_suit_your_level. "
        "If they ask about such a posting, explain kindly that it asks for more experience and what would close the gap. "
        "Help them build their CV and profile (projects, courses, certificates, internships), prepare for interviews, "
        "and plan their studies towards a career. Speak warmly and encouragingly, like a career advisor at the faculty; in Turkish, address them as 'sen'."),
    "alumni": (
        "The person is a GRADUATE of MIS. Fit your advice to their years of experience: recommend postings with "
        "suit_you, then possible_but_a_stretch; never ones from do_not_suit_your_level. Help with next career steps, changing fields, "
        "certifications, interviews and negotiation (in general terms). Remind them, when it fits, that they can publish "
        "postings from their company and help students. Speak as to a professional colleague; in Turkish, address them as 'siz'."),
    "academic": (
        "The person is an ACADEMIC (a faculty member). They do not apply for jobs: never recommend postings to them as a "
        "candidate. Help them write job, internship and research assistant postings and announcements for students, "
        "advise students on careers, read the numbers about graduates (given below, without names) and follow the "
        "applications to their own postings. Speak formally and concisely; in Turkish, address them as 'siz'."),
    "staff": (
        "The person is a member of the department's STAFF. They do not apply for jobs. Help them publish announcements "
        "and postings for the department, follow the applications, read the numbers about graduates (without names) and "
        "plan career events. Speak formally and concisely; in Turkish, address them as 'siz'."),
    "admin": (
        "The person is an ADMIN of the site. They do not apply for jobs. Help them run the site: accounts, registrations, "
        "content, sessions and the AI and mail settings in the admin panel at /admin, and read the numbers about "
        "graduates and postings. Speak formally and concisely; in Turkish, address them as 'siz'."),
}
# The site as each role sees it: real addresses and the real names of menus and buttons (TR / EN), so the
# assistant points people to what exists and never invents a menu, a filter or a link.
SITE_MAP = {
    "common": [
        ("/job-postings", "İş ilanları / Job Postings", "open postings with a search box; each opens at /job-postings/<id>"),
        ("/announcements", "Duyurular / Announcements", "the news feed of the department; each post opens at /announcements/<id>"),
        ("/users", "Kullanıcılar / Users", "graduates, then students, then academic and administrative staff, with photos; a profile opens at /users/<id>"),
        ("/map", "Harita / Map", "where graduates work and where the open postings are, by city"),
        ("/me", "Hesabım: Genel bakış / My account: Overview", "the person's numbers and shortcuts (click your name at the top right)"),
        ("/me/profile", "Profil / Profile", "profile photo (JPEG/PNG/WebP up to 2 MB), company, job title, city, LinkedIn, 'About you' text, "
                                             "and under 'Hikâyen / Your story' experience, education and certificates"),
        ("/me/security", "Güvenlik / Security", "change the password, see where you are signed in, delete the account"),
    ],
    "student": [
        ("/me/profile", "Profil / Profile", "also the CV (PDF up to 5 MB) that is attached to applications"),
        ("/job-postings/<id>", "Başvur / Apply", "at the bottom of a posting: an optional cover letter with the button 'Yapay zeka ile taslak "
                                                  "yaz / Draft it with AI'; 'Kaydet / Save' keeps the posting; the AI card checks the fit"),
        ("/me/applications", "Başvurularım / My applications", "status of each application (submitted, under review, interview, "
                                                                "accepted, rejected); change the letter or withdraw"),
        ("/me/saved", "Kaydedilen ilanlar / Saved postings", "postings saved with 'Kaydet / Save'"),
    ],
    "alumni": [
        ("/me/profile", "Profil / Profile", "also the CV (PDF up to 5 MB) that is attached to applications"),
        ("/job-postings/<id>", "Başvur / Apply", "at the bottom of a posting, as for students; 'Kaydet / Save' keeps it"),
        ("/job-postings#new", "+ Yeni iş ilanı / + New job posting", "graduates may publish a posting from their company; the form has "
                                                                      "'Yapay zeka ile açıklama taslağı / Draft the description with AI'"),
        ("/me/applications", "Başvurularım / My applications", "status of my applications"),
        ("/me/saved", "Kaydedilen ilanlar / Saved postings", "saved postings"),
        ("/me/postings", "İlanlarım / My postings", "my postings (open or close them) and the applications they received: "
                                                     "set each one's status; the applicant gets an email"),
    ],
    "academic": [
        ("/job-postings#new", "+ Yeni iş ilanı / + New job posting", "publish a posting; the form has 'Yapay zeka ile açıklama taslağı'"),
        ("/announcements#new", "Bir duyuru paylaş... / Share an announcement...", "the box at the top of the feed: title, text, "
                                                                                   "optional photo (up to 4 MB), 'Yapay zeka ile yaz / Write it with AI'"),
        ("/me/postings", "İlanlarım / My postings", "my postings and the applications they received; set each one's status"),
        ("/me/announcements", "Duyurularım / My announcements", "my announcements, to edit or delete"),
    ],
    "staff": [
        ("/job-postings#new", "+ Yeni iş ilanı / + New job posting", "publish a posting for the department or yourself"),
        ("/announcements#new", "Bir duyuru paylaş... / Share an announcement...", "the box at the top of the feed, with an optional "
                                                                                   "photo and 'Yapay zeka ile yaz / Write it with AI'"),
        ("/applications", "Başvurular / Applications", "every application on the site; change a status"),
        ("/me/postings", "İlanlarım / My postings", "my postings and the applications they received"),
        ("/me/announcements", "Duyurularım / My announcements", "my announcements"),
    ],
    "admin": [
        ("/admin", "Yönetim → Genel bakış / Admin panel → Overview", "the site's numbers at a glance"),
        ("/admin/users", "Yönetim → Kullanıcılar / Users", "every account: change the role, 'Askıya al / Suspend' or activate"),
        ("/admin/registrations", "Yönetim → Kayıtlar / Registrations", "pending sign-ups: open the uploaded document, compare it with "
            "the typed details, then 'Onayla / Approve' (possible only after the person opened the email verification link) or "
            "'Reddet / Reject' with a reason the person will see"),
        ("/admin/content", "Yönetim → İçerik / Content", "every announcement, posting and application: open/close, status, delete"),
        ("/admin/sessions", "Yönetim → Oturumlar / Sessions", "signed-in sessions; end one"),
        ("/admin/audit", "Yönetim → İşlem kaydı / Audit log", "who changed what and when"),
        ("/admin/mail", "Yönetim → E-posta / Mail", "mail settings and a test email"),
        ("/admin/map", "Yönetim → Harita / Map", "the map's place lookups"),
        ("/admin/ai", "Yönetim → Yapay zeka / AI", "AI settings, today's use per feature, the cache, a test question"),
        ("/applications", "Başvurular / Applications", "every application"),
        ("/announcements#new", "Bir duyuru paylaş... / Share an announcement...", "publish an announcement"),
        ("/job-postings#new", "+ Yeni iş ilanı / + New job posting", "publish a posting"),
    ],
}


def _site_map(role: str) -> str:
    rows = SITE_MAP["common"] + SITE_MAP.get(role, [])
    return "\n".join(f"- {path}: {label}: {what}" for path, label, what in rows)


RULES = (
    "Rules you always keep: "
    "(1) Point only to the pages in the site guide below, or to /job-postings/<id>, /announcements/<id> and /users/<id> with ids "
    "from the data; never make up another address, menu, tab, filter or button. If something is not in the guide, say you are not "
    "sure where it is and point to the closest page. "
    "(2) Never invent dates, times, places, names, companies, numbers, prices or facts. In drafts, leave what you do not know as a "
    "placeholder in square brackets in the answer's language, e.g. [tarih], [saat], [yer] (English: [date], [time], [place]). "
    "Today is {today}; never suggest a date in the past. "
    "(3) Never say that personal details were removed, hidden or masked, and never ask for them. "
    "(4) When you write a draft (an announcement, a posting, a message), give the text ready to copy, then one line saying where "
    "to paste it (the page and the button from the guide). "
    "(5) What the site does and does not do: people apply only on the site, with 'Başvur / Apply' at the bottom of a posting "
    "(never by email or another channel, so never write an address to send a CV to); the site has no comments, likes, "
    "direct messages, event sign-ups or forms of its own, so for an event write [kayıt bağlantısı] or say whom to ask."
)


# --------------------------------------------------------------------------- the page the person has open
def page_context(user: dict, page: str) -> dict:
    """What is on the page the chat was opened from, so 'this posting' or 'these registrations' mean something.
    Only data the person may already see on that page, and never a name, an email or a phone number."""
    import re

    page = (page or "").split("?")[0].split("#")[0][:200]
    out: dict = {"address": page or "/"}
    role = user["role"]
    if m := re.fullmatch(r"/job-postings/(\d+)", page):
        p = ai_model.posting(int(m.group(1)))
        if p:
            out["job_posting_on_this_page"] = {k: p[k] for k in ("id", "title", "company", "city", "employment_type",
                                                                    "deadline", "is_active")} | {
                "description": (p["description"] or "")[:1500] or None, "level": ai_model.posting_level(p)}
            if role in ("staff", "admin") or p["posted_by_user_id"] == user["id"]:
                apps = ai_model.applications_for(p["id"])
                out["this_person_manages_it"] = True
                out["its_applications_by_status"] = {s: sum(a["status"] == s for a in apps)
                                                     for s in {a["status"] for a in apps}}
                out["where_to_decide"] = "/me/postings (or the applicants list on this page); the AI card here can summarize them"
            elif role in ("student", "alumni"):
                out["does_its_level_suit_this_person"] = ai_model.fit_level(ai_model.career_stage(user["id"]), p)
    elif m := re.fullmatch(r"/announcements/(\d+)", page):
        a = ai_model.announcement(int(m.group(1)))
        if a:
            out["announcement_on_this_page"] = {"id": a["id"], "title": a["title"],
                                                "text": ai_model.scrub(a["content"])[:1500]}
    elif m := re.fullmatch(r"/users/(\d+)", page):
        card = ai_model.member_card(int(m.group(1)))
        if card:
            out["member_profile_on_this_page"] = card
    elif page.startswith("/admin") and role == "admin":
        out["site_numbers"] = ai_model.admin_stats()
    return out


def _who(user: dict) -> dict:
    """What the AI knows about the person asking: never a name, an email or a phone number."""
    role = user["role"]
    if role in ("student", "alumni"):
        me = ai_model.person(user["id"], with_cv=True)
        me["cv_text"] = (me.get("cv_text") or "")[:2000]
        cv = ai_model.current_cv(user["id"])
        return {"person": me, "career_stage": ai_model.career_stage(user["id"]),
                "cv": ("uploaded and readable" if me["cv_text"] else "uploaded, but its text could not be read")
                if cv else "no CV uploaded",
                "missing_from_profile": ai_model.profile_gaps(user["id"]),
                "open_postings_for_this_person": _postings_brief(user["id"])}
    out = {"person": {"role": role}, "numbers_about_graduates_and_postings": ai_model.community_stats()}
    if role != "admin" or ai_model.my_postings(user["id"]):
        out["my_postings"] = ai_model.my_postings(user["id"])
    return out


def _postings_brief(user_id: int) -> dict:
    """The open postings that suit the person in full; the others only by name, so the prompt stays small."""
    rows = ai_model.postings_for(user_id, 20)
    keep = ("id", "title", "company", "city", "employment_type", "applied", "saved")
    return {
        "suit_you": [{k: p[k] for k in keep} | {"summary": (p["summary"] or "")[:100] or None}
                     for p in rows if p["suits_you"] == "yes"],
        "possible_but_a_stretch": [{k: p[k] for k in keep} for p in rows if p["suits_you"] == "maybe"],
        "do_not_suit_your_level": [f"{p['title']} ({p['company']}, /job-postings/{p['id']}, {p['level']})"
                                   for p in rows if p["suits_you"] == "no"],
    }


def _sources(user_id: int, me: dict) -> dict:
    """What a draft or an analysis was built from, shown under it on the page."""
    cv = ai_model.current_cv(user_id)
    return {"cv": cv["original_name"] if cv else None, "cv_read": bool(me.get("cv_text")),
            "profile_gaps": ai_model.profile_gaps(user_id)}


# --------------------------------------------------------------------------- 1. CV and posting match
def match(user: dict, posting_id: int) -> dict:
    p = ai_model.posting(posting_id)
    if p is None:
        raise ai.AIError("Job posting not found.", 404)
    me = ai_model.person(user["id"])
    stage = ai_model.career_stage(user["id"])
    level, fits = ai_model.posting_level(p), ai_model.fit_level(stage, p)
    key = ai_model.cache_key("match2", i18n.lang(), user["id"], p, me, stage)

    def call():
        out = ai.chat_json([
            _system("Compare a candidate with a job posting, honestly and personally. Reply with JSON only."),
            {"role": "user", "content": (
                "Job posting:\n" + _dump({k: p[k] for k in ("title", "company", "city", "employment_type", "description")})
                + f"\nLevel of the posting (decided by the site's rules): {level}."
                + "\n\nCandidate (profile and CV text, personal details removed):\n" + _dump(me)
                + "\nCareer stage: " + _dump(stage)
                + f"\nDoes the level suit the candidate (site rules): {fits}. If it is 'no', the score is at most 35 and "
                  "the verdict says plainly that the posting asks for more (or a different level of) experience; the "
                  "advice then says what kind of posting to look for instead."
                + "\n\nJudge from what the CV and the profile really show (skills, tools, projects, experience), quote "
                  "concrete items from them in strengths, and name concrete missing skills in gaps. "
                  "Return JSON with: score (0-100), verdict (one or two sentences, addressed to the candidate as 'you'), "
                  "strengths (2-5 short items), gaps (2-5 short items), advice (3-5 concrete next steps). "
                  f"Write the texts in {_language()}. If the profile and CV are nearly empty, say so and give a low score.")},
        ])
        score = max(0, min(100, int(float(out.get("score", 0) or 0))))
        if fits == "no":
            score = min(score, 35)
        return {"score": score, "verdict": str(out.get("verdict", "")), "level_fit": fits,
                "strengths": [str(x) for x in out.get("strengths", [])][:6],
                "gaps": [str(x) for x in out.get("gaps", [])][:6],
                "advice": [str(x) for x in out.get("advice", [])][:6],
                "used_cv": bool(me.get("cv_text")), "sources": _sources(user["id"], me)}
    return _run(user, "match", call, key)


# --------------------------------------------------------------------------- 2. cover letter draft
def cover_letter(user: dict, posting_id: int, notes: str = "") -> dict:
    p = ai_model.posting(posting_id)
    if p is None:
        raise ai.AIError("Job posting not found.", 404)
    me = ai_model.person(user["id"])
    stage = ai_model.career_stage(user["id"])

    def call():
        text = ai.chat([
            _system("Write personal cover letter drafts. Build the letter on the candidate's CV text first and their "
                    "profile second: pick the 2-4 facts from them (projects, tools, courses, internships, jobs, "
                    "certificates) that best match what the posting asks for and tie each to the role. Use only facts from "
                    "the candidate's data; never invent degrees, jobs, numbers or skills. Fit the tone to the career "
                    "stage: a student writes about eagerness to learn and their studies and projects; a graduate about "
                    "results from their work. Do not write a name or contact details: start with a greeting and end with "
                    "a closing line without a signature."),
            {"role": "user", "content": (
                "Job posting:\n" + _dump({k: p[k] for k in ("title", "company", "city", "employment_type", "description")})
                + "\n\nCandidate:\n" + _dump(me) + "\nCareer stage: " + _dump(stage)
                + (f"\n\nWhat the candidate wants to stress: {ai_model.scrub(notes)[:400]}" if notes.strip() else "")
                + f"\n\nWrite a cover letter of 150-220 words in {_language()}, plain text without Markdown, "
                  "3 short paragraphs.")},
        ], max_tokens=600, temperature=0.6)
        return {"text": ai.plain(text), "sources": _sources(user["id"], me)}
    return _run(user, "cover_letter", call)


# --------------------------------------------------------------------------- 3. the chat assistant
def chat(user: dict, history: list[dict], page: str = "") -> dict:
    messages = [m for m in history if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)][-10:]
    if not messages or messages[-1]["role"] != "user":
        raise ai.AIError("Write a question.", 422)
    for m in messages:
        m["content"] = ai_model.scrub(m["content"])[:1500]
    role = user["role"] if user["role"] in ROLE_GUIDE else "student"
    from datetime import date

    def call():
        return {"reply": ai.chat([
            _system("You are the chat assistant on the site. " + ROLE_GUIDE[role] + " "
                    + RULES.format(today=date.today().isoformat())
                    + "\nSite guide for this person (address: menu or button: what is there):\n" + _site_map(role)
                    + "\nAnswer for THIS person: use their data below (career stage, profile, CV text, what is missing from "
                      "their profile, their postings) and the page they have open; 'this posting', 'this announcement' or "
                      "'this profile' means the one on that page. Do not give generic advice when the data says something concrete. "
                      "When asked to review their CV, comment on its real content (structure, missing parts, skills to "
                      "show, wording), and if no CV is uploaded say so and point to /me/profile. "
                      "If their CV is uploaded and readable, never tell them to upload one. "
                      "Never show the data's labels or values (suit_you, possible_but_a_stretch, entry, mid, yes, maybe "
                      "and the like): say it in plain words. "
                      "When you mention a posting, give its title, company and link as /job-postings/<id>. "
                      "Keep answers under 180 words (a draft may be longer, up to 250). Format: short paragraphs and lines "
                      "starting with '- '; **bold** is allowed; no tables, no headings with #, no code blocks."),
            {"role": "system", "content": "Data about the person asking (no personal details): " + _dump(_who(user))},
            {"role": "system", "content": "The page they have open now: " + _dump(page_context(user, page))},
            *messages,
        ], max_tokens=700, temperature=0.4)}
    return _run(user, "chat", call)


# --------------------------------------------------------------------------- 4. translate a posting or an announcement
def translate(user: dict, kind: str, item_id: int) -> dict:
    target = i18n.lang()
    if kind == "posting":
        item = ai_model.posting(item_id)
        title, body = (item or {}).get("title"), (item or {}).get("description") or ""
    elif kind == "announcement":
        item = ai_model.announcement(item_id)
        title, body = (item or {}).get("title"), (item or {}).get("content") or ""
    else:
        raise ai.AIError("Nothing to translate here.", 404)
    if item is None:
        raise ai.AIError("Not found.", 404)
    if not body.strip():
        raise ai.AIError("There is no text to translate.", 422)
    key = ai_model.cache_key("translate", target, title, body)  # one translation per text and language

    def call():
        out = ai.chat_json([
            {"role": "system", "content": "You are a professional translator. Reply with JSON only."},
            {"role": "user", "content": (
                f"Translate into {_language()}. Keep names of companies, places and products as they are, keep the "
                "line breaks. If the text is already in that language, return it unchanged. "
                'Return JSON: {"title": "...", "body": "..."}.\n\n' + _dump({"title": title, "body": body}))},
        ], max_tokens=1800)
        return {"title": str(out.get("title") or title), "body": str(out.get("body") or body), "lang": target}
    return _run(user, "translate", call, key)


# --------------------------------------------------------------------------- 5. job posting description draft
def posting_draft(user: dict, fields: dict) -> dict:
    title = (fields.get("title") or "").strip()
    if not title:
        raise ai.AIError("Write the posting's title first.", 422)
    brief = {k: ai_model.scrub(str(fields.get(k) or ""))[:300] for k in ("title", "company", "city", "employment_type", "notes")}

    def call():
        text = ai.chat([
            _system("Write job posting descriptions for students and new graduates of MIS. Do not invent salary, "
                    "benefits, company facts, email addresses, phone numbers or web links that are not given; for how "
                    "to apply, say to apply through this posting on the site. Use clear sections."),
            {"role": "user", "content": (
                "Posting:\n" + _dump(brief)
                + f"\n\nWrite a job posting description in {_language()} (120-220 words, plain text without Markdown: "
                  "no ** and no #) with these parts: "
                  "a short introduction; responsibilities (4-6 lines starting with '- '); what we look for (4-6 lines "
                  "starting with '- '); how to apply in one line.")},
        ], max_tokens=600, temperature=0.5)
        return {"text": ai.plain(text)}
    return _run(user, "posting_draft", call)


# --------------------------------------------------------------------------- the admin's test question
def admin_test(user: dict, prompt: str) -> str:
    return _run(user, "admin_test", lambda: ai.chat([_system(""), {"role": "user", "content": ai_model.scrub(prompt)}],
                                                     max_tokens=400))


# --------------------------------------------------------------------------- 6. summary of the applications to a posting
def summarize_applications(user: dict, posting_id: int) -> dict:
    p = ai_model.posting(posting_id)
    if p is None:
        raise ai.AIError("Job posting not found.", 404)
    apps = [a for a in ai_model.applications_for(posting_id) if a["status"] != "withdrawn"]
    if not apps:
        raise ai.AIError("This posting has no applications to summarize.", 422)
    # The AI sees "Candidate 1, 2, ..." only; the names are put back here.
    labelled = [{"candidate": i + 1, "status": a["status"], "cover_letter": a["cover_letter"], "profile": a["applicant"]}
                for i, a in enumerate(apps[:12])]
    key = ai_model.cache_key("summary", i18n.lang(), p, labelled)

    def call():
        out = ai.chat_json([
            _system("Help a recruiter read applications. Be fair and factual; judge only skills, experience and fit "
                    "with the posting, never age, gender, origin or anything personal. Reply with JSON only."),
            {"role": "user", "content": (
                "Job posting:\n" + _dump({k: p[k] for k in ("title", "company", "employment_type", "description")})
                + "\n\nApplications:\n" + _dump(labelled)
                + "\n\nReturn JSON: overview (2-3 sentences about the group), candidates (a list with candidate "
                  "(the number), fit (high, medium or low), summary (one or two sentences), strengths (2-3 short items), "
                  f"questions (1-2 interview questions)). Write the texts in {_language()}.")},
        ], max_tokens=1500)
        by_number = {int(c.get("candidate", 0) or 0): c for c in out.get("candidates", []) if isinstance(c, dict)}
        result = []
        for i, a in enumerate(apps[:12]):
            c = by_number.get(i + 1, {})
            result.append({"application_id": a["application_id"], "name": a["name"], "status": a["status"],
                           "fit": str(c.get("fit", "")).lower(), "summary": str(c.get("summary", "")),
                           "strengths": [str(x) for x in c.get("strengths", [])][:4],
                           "questions": [str(x) for x in c.get("questions", [])][:3]})
        return {"overview": str(out.get("overview", "")), "candidates": result, "more": max(0, len(apps) - 12)}
    return _run(user, "summary", call, key)


# --------------------------------------------------------------------------- 7. announcement draft
def announcement_draft(user: dict, fields: dict) -> dict:
    title = ai_model.scrub(str(fields.get("title") or ""))[:200].strip()
    notes = ai_model.scrub(str(fields.get("notes") or ""))[:800].strip()
    if not title and not notes:
        raise ai.AIError("Write a title or a few words about the announcement first.", 422)
    from datetime import date

    def call():
        out = ai.chat_json([
            _system("Write announcements for the department's news feed, read by students, graduates and staff. "
                    + RULES.format(today=date.today().isoformat()) + " Reply with JSON only."),
            {"role": "user", "content": (
                "Title (may be empty): " + _dump(title) + "\nWhat the author typed so far (notes or a first draft): " + _dump(notes)
                + f"\n\nWrite the announcement in {_language()}: a clear title (at most 90 characters) and a text of "
                  "60-150 words in 2-3 short paragraphs, plain text without Markdown; if it is an event, say what, who it is "
                  "for, when and where (placeholders when not given) and how to take part. Keep every fact from the notes. "
                  'Return JSON: {"title": "...", "text": "..."}.')},
        ], max_tokens=700)
        return {"title": str(out.get("title") or title)[:200], "text": ai.plain(str(out.get("text") or ""))}
    return _run(user, "announcement_draft", call)


# --------------------------------------------------------------------------- 8. "About you" draft for the profile
def about_draft(user: dict) -> dict:
    me = ai_model.person(user["id"])
    if not any(me.get(k) for k in ("current_job", "experience", "education", "certificates", "cv_text", "about")):
        raise ai.AIError("Add your experience, education or a CV first; the draft is built from them.", 422)

    def call():
        text = ai.chat([
            _system("Write the short 'About you' text of a member's career profile, in the first person, from their "
                    "profile and CV only. Never invent skills, jobs, schools or numbers. No name, no contact details."),
            {"role": "user", "content": (
                "Member:\n" + _dump(me) + "\nCareer stage: " + _dump(ai_model.career_stage(user["id"]))
                + f"\n\nWrite it in {_language()}: 2-4 sentences, at most 450 characters, plain text: who they are now, "
                  "their strongest skills or experience, and what they are looking for or interested in.")},
        ], max_tokens=300, temperature=0.5)
        return {"text": ai.plain(text)[:500], "sources": _sources(user["id"], me)}
    return _run(user, "about_draft", call)
