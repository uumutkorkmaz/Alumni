"""The six AI features (ddd.md 4.1.11). Each one builds its prompt from app/models/ai.py (no names,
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
        "You are the career assistant of the Alumni Tracking System of Istanbul University, Faculty of Economics, "
        "Management Information Systems (MIS / YBS). You help students and graduates with jobs, internships, CVs and "
        f"careers, and the people who publish job postings. Answer in {_language()}. Be concrete, friendly and short. "
        "Never invent job postings, people, companies or facts that are not in the data you are given; when you do "
        "not know, say so. The site removes names, email addresses, phone numbers and links from profiles and CVs "
        "before you see them (shown as [name], [email], [phone], [link] or simply left out): never say they are "
        "missing. " + extra)}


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
SITE_GUIDE = {
    "student": "/job-postings (open postings, apply there), /me/applications (my applications), /me/saved (saved "
               "postings), /me/profile (career profile: about, experience, education, certificates, CV), /users "
               "(graduates, to learn from their careers), /map (where graduates work), /announcements.",
    "alumni": "/job-postings (open postings; graduates may also publish one), /me/applications, /me/saved, "
              "/me/postings (my postings and the applications they received), /me/profile (career profile and CV), "
              "/users, /map, /announcements.",
    "academic": "/job-postings (publish a posting with the form there), /me/postings (my postings and their applications), "
                "/announcements (publish an announcement), /me/announcements, /users (graduates and students), /map.",
    "staff": "/job-postings (publish for the department or yourself), /me/postings, /applications (all applications), "
             "/announcements, /users, /map.",
    "admin": "/admin (overview, users, registrations, content, sessions, audit log, mail, map, AI), /applications, "
             "/job-postings, /announcements, /users, /map.",
}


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
def chat(user: dict, history: list[dict]) -> dict:
    messages = [m for m in history if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)][-10:]
    if not messages or messages[-1]["role"] != "user":
        raise ai.AIError("Write a question.", 422)
    for m in messages:
        m["content"] = ai_model.scrub(m["content"])[:1500]
    role = user["role"] if user["role"] in ROLE_GUIDE else "student"

    def call():
        return {"reply": ai.chat([
            _system("You are the chat assistant on the site. " + ROLE_GUIDE[role]
                    + " Pages for this person: " + SITE_GUIDE[role]
                    + " Answer for THIS person: use their data below (career stage, profile, CV text, what is missing from "
                      "their profile, their postings); do not give generic advice when their data says something concrete. "
                      "When asked to review their CV, comment on its real content (structure, missing parts, skills to "
                      "show, wording), and if no CV is uploaded say so and point to /me/profile. "
                      "If their CV is uploaded and readable, never tell them to upload one. "
                      "Never show the data's labels or values (suit_you, possible_but_a_stretch, entry, mid, yes, maybe "
                      "and the like): say it in plain words. "
                      "When you mention a posting, give its title, company and link as /job-postings/<id>. "
                      "Keep answers under 180 words. Format: short paragraphs and lines starting with '- '; **bold** is "
                      "allowed; no tables, no headings, no code blocks."),
            {"role": "system", "content": "Data about the person asking (no personal details): " + _dump(_who(user))},
            *messages,
        ], max_tokens=550, temperature=0.5)}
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
