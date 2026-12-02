"""The admin panel (ddd.md 4.1.4). A management area, so in English."""
from html import escape

from app.models.user import ROLE_LABELS, ROLES
from app.views.account_view import _device
from app.views.layout import initials, page_hero, render_page, section_head, stat_tiles

ACTIVE = "/admin"
TABS = [
    ("overview", "/admin", "Overview"),
    ("users", "/admin/users", "Users"),
    ("registrations", "/admin/registrations", "Registrations"),
    ("content", "/admin/content", "Content"),
    ("sessions", "/admin/sessions", "Sessions"),
    ("audit", "/admin/audit", "Audit log"),
    ("mail", "/admin/mail", "Mail"),
    ("map", "/admin/map", "Map"),
    ("ai", "/admin/ai", "AI"),
]
STATUS_BADGE = {"active": "ok", "pending": "s-under_review", "rejected": "off", "suspended": "s-interview"}
APPLICATION_STATUSES = ["submitted", "under_review", "interview", "accepted", "rejected", "withdrawn"]


def role_badge(role: str) -> str:
    return f'<span class="badge role role-{role}">{ROLE_LABELS[role]}</span>'


def status_badge(status: str) -> str:
    return f'<span class="badge {STATUS_BADGE.get(status, "")}">{status}</span>'


def _flash(done: str, error: str) -> str:
    if error:
        return f'<div class="alert alert-error" role="alert">{escape(error)}</div>'
    if done:
        return f'<div class="alert alert-ok" role="status">{escape(done)}</div>'
    return ""


def admin_shell(tab: str, title: str, lead: str, content: str, pending: int = 0, done: str = "", error: str = "") -> str:
    """The panel's frame: a compact hero, the left-hand menu and the page's content."""
    links = "".join(
        f'<a href="{href}" class="admin-tab{" active" if key == tab else ""}"'
        f'{" aria-current=\"page\"" if key == tab else ""}>{label}'
        f'{f"<span class=\"admin-count\">{pending}</span>" if key == "registrations" and pending else ""}</a>'
        for key, href, label in TABS
    )
    body = f"""
    {page_hero("Admin panel", title, lead, size="compact")}
    <div class="admin-grid">
      <nav class="admin-nav" aria-label="Admin panel">{links}</nav>
      <div class="admin-main">{_flash(done, error)}{content}</div>
    </div>
    """
    return render_page("Admin · " + {k: l for k, _, l in TABS}.get(tab, "Panel"), body, ACTIVE, wide=True)


def _form(action: str, inner: str, confirm: str = "") -> str:
    on = f' onsubmit="return confirm(\'{confirm}\')"' if confirm else ""
    return f'<form method="post" action="{action}" class="inline-form"{on}>{inner}</form>'


def _button(label: str, kind: str = "ghost") -> str:
    return f'<button type="submit" class="btn btn-{kind} btn-sm">{label}</button>'


# --------------------------------------------------------------------------- overview
def render_admin_overview(data: dict, pending: int, recent: list[dict], done: str = "", error: str = "") -> str:
    active_users = sum(data["by_role"].values())
    stats = stat_tiles([
        ("Active accounts", active_users, "/admin/users?status=active", ""),
        ("Pending registrations", pending, "/admin/registrations", "waiting for you" if pending else ""),
        ("Open postings", data["open_postings"], "/admin/content#postings", f"of {data['postings']}"),
        ("Signed in now", data["sessions"], "/admin/sessions", "active sessions"),
    ], "Overview")
    biggest = max(data["by_role"].values()) or 1
    roles = "".join(
        f'<li><a href="/admin/users?role={r}">{role_badge(r)}</a>'
        f'<span class="bar"><span style="transform: scaleX({n / biggest:.3f})"></span></span><b>{n}</b></li>'
        for r, n in data["by_role"].items()
    )
    statuses = "".join(
        f'<li><a href="/admin/users?status={s}">{status_badge(s)}</a><b>{n}</b></li>'
        for s, n in data["by_status"].items()
    )
    content = f"""
    {stats}
    <div class="admin-two">
      <section class="card" data-reveal>
        <div class="card-head"><h2>Active people by role</h2><span class="label-mono">{active_users} accounts</span></div>
        <ul class="role-bars">{roles}</ul>
      </section>
      <section class="card" data-reveal>
        <div class="card-head"><h2>Accounts by status</h2><span class="label-mono">all</span></div>
        <ul class="status-list">{statuses}</ul>
        <p class="muted small-note" style="margin-top: 14px">{data['announcements']} announcements &middot; {data['applications']} applications</p>
      </section>
    </div>
    {section_head("Latest actions", "", ("Audit log", "/admin/audit"))}
    {_audit_table(recent)}
    """
    return admin_shell("overview", "Admin <em>panel</em>",
                       "Everything an admin manages, in one place: accounts and roles, registrations, content and sessions. Every change is written to the audit log.",
                       content, pending, done, error)


# --------------------------------------------------------------------------- users
def render_admin_users(users: list[dict], filters: dict, me: dict, pending: int, done: str = "", error: str = "") -> str:
    back = "/admin/users" + (
        "?" + "&".join(f"{k}={escape(v)}" for k, v in filters.items() if v) if any(filters.values()) else "")
    role_filter = '<option value="">All roles</option>' + "".join(
        f'<option value="{r}"{" selected" if filters["role"] == r else ""}>{ROLE_LABELS[r]}</option>' for r in ROLES)
    status_filter = '<option value="">All statuses</option>' + "".join(
        f'<option value="{s}"{" selected" if filters["status"] == s else ""}>{s}</option>'
        for s in ("active", "pending", "rejected", "suspended"))
    rows = []
    for u in users:
        is_me = u["id"] == me["id"]
        hidden = f'<input type="hidden" name="back" value="{back}" />'
        if is_me:
            role_cell = f'{role_badge(u["role"])} <span class="muted small-note">you</span>'
            actions = '<span class="muted small-note">Your own account</span>'
        else:
            options = "".join(f'<option value="{r}"{" selected" if r == u["role"] else ""}>{ROLE_LABELS[r]}</option>' for r in ROLES)
            role_cell = _form(f'/admin/users/{u["id"]}/role',
                              f'{hidden}<select name="role" aria-label="Role of {escape(u["name"])}">{options}</select>{_button("Save")}')
            if u["status"] == "active":
                toggle = _form(f'/admin/users/{u["id"]}/status',
                               f'{hidden}<input type="hidden" name="status" value="suspended" />{_button("Suspend")}',
                               f'Suspend {escape(u["name"])}? They are signed out and cannot sign in.')
            elif u["status"] == "suspended":
                toggle = _form(f'/admin/users/{u["id"]}/status',
                               f'{hidden}<input type="hidden" name="status" value="active" />{_button("Reactivate", "primary")}')
            elif u["status"] == "pending":
                toggle = '<a class="btn btn-ghost btn-sm" href="/admin/registrations">Review</a>'
            else:
                toggle = ""
            end = (_form(f'/admin/users/{u["id"]}/sessions/end', f'{hidden}{_button(f"Sign out ({u["sessions"]})")}')
                   if u["sessions"] else "")
            delete = _form(f'/admin/users/{u["id"]}/delete', f'{hidden}{_button("Delete", "danger")}',
                           f'Delete {escape(u["name"])} and everything that belongs to them? This cannot be undone.')
            actions = f'<div class="row-actions">{toggle}{end}{delete}</div>'
        rows.append(
            f'<tr><td class="id">#{u["id"]}</td>'
            f'<td><div class="cell-title"><span class="avatar" aria-hidden="true">{initials(u["name"])}</span>'
            f'<span><a href="/users/{u["id"]}">{escape(u["name"])}</a><span class="sub">{escape(u["email"])}</span></span></div></td>'
            f'<td>{role_cell}</td>'
            f'<td>{status_badge(u["status"])}<span class="sub mono">{"last in " + u["last_login_at"] if u["last_login_at"] else ("never signed in" if u["has_password"] else "no password yet")}</span></td>'
            f'<td class="col-actions">{actions}</td></tr>'
        )
    table = "".join(rows) or '<tr><td class="empty" colspan="5">No account matches the filter.</td></tr>'
    content = f"""
    <form class="admin-filter" method="get" action="/admin/users">
      <select name="role" aria-label="Role">{role_filter}</select>
      <select name="status" aria-label="Status">{status_filter}</select>
      <input type="search" name="q" value="{escape(filters['q'])}" placeholder="Name or email" aria-label="Search" />
      <button type="submit" class="btn btn-ghost btn-sm">Filter</button>
      <a class="link-arrow" href="/admin/users">Clear</a>
    </form>
    <p class="muted small-note admin-rules">You cannot change your own role, suspend or delete yourself, and the last active admin keeps the role. A role change or a suspension signs the account out.</p>
    <div class="table-wrap" data-reveal>
      <table>
        <thead><tr><th>ID</th><th>Account</th><th>Role</th><th>Status</th><th></th></tr></thead>
        <tbody>{table}</tbody>
      </table>
    </div>
    """
    return admin_shell("users", "Accounts and <em>roles</em>",
                       f"{len(users)} accounts in every status. Change a role, suspend or reactivate an account, end its sessions or delete it.",
                       content, pending, done, error)


# --------------------------------------------------------------------------- content
def render_admin_content(announcements, postings, applications, users, pending, done="", error="") -> str:
    names = {u["id"]: u["name"] for u in users}
    titles = {p["id"]: p["title"] for p in postings}

    def delete(kind: str, item_id: int, what: str) -> str:
        return _form(f"/admin/content/{kind}/{item_id}/delete", _button("Delete", "danger"),
                     f"Delete this {what}? This cannot be undone.")

    ann_rows = "".join(
        f'<tr><td class="id">#{a["id"]}</td><td><a href="/announcements/{a["id"]}">{escape(a["title"])}</a></td>'
        f'<td>{escape(a["author"])}</td><td class="date">{a["created_at"]}</td>'
        f'<td class="col-actions"><div class="row-actions"><a class="btn btn-ghost btn-sm" href="/announcements/{a["id"]}/edit">Edit</a>'
        f'{delete("announcements", a["id"], "announcement")}</div></td></tr>'
        for a in announcements) or '<tr><td class="empty" colspan="5">No announcements.</td></tr>'

    def posting_row(p: dict) -> str:
        toggle = _form(f'/admin/content/postings/{p["id"]}/active',
                       f'<input type="hidden" name="active" value="{"0" if p["is_active"] else "1"}" />'
                       f'{_button("Close" if p["is_active"] else "Reopen", "ghost" if p["is_active"] else "primary")}')
        owner = names.get(p["posted_by_user_id"], "Department") if p["posted_by_user_id"] else "Department"
        state = '<span class="badge ok">active</span>' if p["is_active"] else '<span class="badge off">closed</span>'
        return (f'<tr><td class="id">#{p["id"]}</td><td><a href="/job-postings/{p["id"]}">{escape(p["title"])}</a>'
                f'<span class="sub">{escape(p["company"])}</span></td><td>{escape(owner)}</td><td>{state}</td>'
                f'<td class="date">{p["deadline"] or "–"}</td>'
                f'<td class="col-actions"><div class="row-actions">{toggle}'
                f'<a class="btn btn-ghost btn-sm" href="/job-postings/{p["id"]}/edit">Edit</a>'
                f'{delete("postings", p["id"], "job posting")}</div></td></tr>')

    post_rows = "".join(posting_row(p) for p in postings) or '<tr><td class="empty" colspan="6">No job postings.</td></tr>'

    def app_row(a: dict) -> str:
        options = "".join(f'<option value="{s}"{" selected" if s == a["status"] else ""}>{s.replace("_", " ")}</option>'
                          for s in APPLICATION_STATUSES)
        status = _form(f'/admin/content/applications/{a["id"]}/status',
                       f'<select name="status" aria-label="Status">{options}</select>{_button("Save")}')
        return (f'<tr><td class="id">#{a["id"]}</td><td>{escape(names.get(a["user_id"], f"User #{a["user_id"]}"))}</td>'
                f'<td>{escape(titles.get(a["job_posting_id"], f"Posting #{a["job_posting_id"]}"))}</td>'
                f'<td><span class="badge s-{a["status"]}">{a["status"].replace("_", " ")}</span></td>'
                f'<td>{status}</td><td class="col-actions">{delete("applications", a["id"], "application")}</td></tr>')

    app_rows = "".join(app_row(a) for a in applications) or '<tr><td class="empty" colspan="6">No applications.</td></tr>'
    content = f"""
    <div id="announcements">{section_head("Announcements", f"{len(announcements)} in all")}</div>
    <div class="table-wrap" data-reveal><table>
      <thead><tr><th>ID</th><th>Title</th><th>Author</th><th>Published</th><th></th></tr></thead>
      <tbody>{ann_rows}</tbody></table></div>
    <div id="postings">{section_head("Job postings", f"{len(postings)} in all")}</div>
    <div class="table-wrap" data-reveal><table>
      <thead><tr><th>ID</th><th>Title &middot; Company</th><th>Posted by</th><th>State</th><th>Deadline</th><th></th></tr></thead>
      <tbody>{post_rows}</tbody></table></div>
    <div id="applications">{section_head("Applications", f"{len(applications)} in all")}</div>
    <div class="table-wrap" data-reveal><table>
      <thead><tr><th>ID</th><th>Applicant</th><th>Job posting</th><th>Status</th><th>Change status</th><th></th></tr></thead>
      <tbody>{app_rows}</tbody></table></div>
    """
    return admin_shell("content", "All the <em>content</em>",
                       "Every announcement, job posting and application: open or close postings, decide applications, delete anything; edit through each record's own page.",
                       content, pending, done, error)


# --------------------------------------------------------------------------- sessions
def render_admin_sessions(sessions: list[dict], me: dict, pending: int, done: str = "", error: str = "") -> str:
    rows = "".join(
        f'<tr><td><a href="/users/{s["user_id"]}">{escape(s["name"])}</a>'
        f'{" <span class=\"muted small-note\">you</span>" if s["user_id"] == me["id"] else ""}</td>'
        f'<td>{role_badge(s["role"])}</td><td class="date">{s["created_at"]}</td><td class="date">{s["last_seen_at"]}</td>'
        f'<td class="date">{s["expires_at"]}</td><td class="ua" title="{escape(s["user_agent"] or "")}">{_device(s["user_agent"])}</td>'
        f'<td class="col-actions">{_form(f"/admin/sessions/{s["id"]}/end", _button("End"))}</td></tr>'
        for s in sessions) or '<tr><td class="empty" colspan="7">Nobody is signed in.</td></tr>'
    content = f"""
    <div class="table-wrap" data-reveal><table>
      <thead><tr><th>User</th><th>Role</th><th>Signed in</th><th>Last seen</th><th>Expires</th><th>Browser</th><th></th></tr></thead>
      <tbody>{rows}</tbody></table></div>
    """
    return admin_shell("sessions", "Who is <em>signed in</em>",
                       "Every session that has not expired. Ending a session signs that browser out at once.",
                       content, pending, done, error)


# --------------------------------------------------------------------------- audit
def _audit_table(entries: list[dict]) -> str:
    rows = "".join(
        f'<tr><td class="date">{e["created_at"]}</td><td>{escape(e["admin_name"])}</td>'
        f'<td><span class="badge plain-badge">{e["action"].replace("_", " ")}</span></td>'
        f'<td class="mono">{e["target_type"]}{f" #{e["target_id"]}" if e["target_id"] else ""}</td>'
        f'<td>{escape(e["details"] or "")}</td></tr>'
        for e in entries) or '<tr><td class="empty" colspan="5">No changes yet.</td></tr>'
    return (f'<div class="table-wrap" data-reveal><table><thead><tr><th>When</th><th>Admin</th><th>Action</th>'
            f'<th>Target</th><th>Details</th></tr></thead><tbody>{rows}</tbody></table></div>')


def render_admin_audit(entries: list[dict], pending: int) -> str:
    return admin_shell("audit", "Audit <em>log</em>",
                       "Every change made in the panel, newest first: who did what, to which record, and when. The log stays even when the record or the admin is deleted.",
                       _audit_table(entries), pending)


# --------------------------------------------------------------------------- mail (ddd.md 4.1.9)
def render_admin_mail(status: dict, recent: list[str], pending: int, to: str = "", done: str = "", error: str = "") -> str:
    """The outbound mail service: its settings (the password never shown), a test mail, the latest mails."""
    rows = [
        ("Sending", '<span class="badge ok">on</span>' if status["enabled"]
         else '<span class="badge off">off: MAIL_HOST is empty, mails are only logged</span>'),
        ("Server", f'<span class="mono">{escape(status["host"] or "-")}:{status["port"]}</span>'),
        ("Login", f'<span class="mono">{escape(status["username"] or "-")}</span>'),
        ("Password", "set (hidden)" if status["password_set"] else '<span class="muted">not set</span>'),
        ("From", escape(status["sender"])),
        ("Redirect", (f'every mail goes to <span class="mono">{escape(status["redirect"])}</span>'
                      if status["redirect"] else '<span class="muted">off: mails go to the real recipients</span>')),
        ("Links point to", f'<span class="mono">{escape(status["base_url"])}</span>'),
    ]
    dl = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
    log = "".join(
        f'<li class="{"mail-failed" if " FAILED " in f" {line} " or line.startswith("FAILED") else ""}"><span class="mono">{escape(line)}</span></li>'
        for line in recent
    ) or '<li class="muted">No mails yet.</li>'
    content = f"""
    <div class="admin-two">
      <section class="card" data-reveal>
        <div class="card-head"><h2>Settings</h2><span class="label-mono">from .env</span></div>
        <dl class="dl">{dl}</dl>
        <p class="hint" style="margin-top:14px">Change them in .env, then run docker compose up -d api. The password is never shown here.</p>
      </section>
      <section class="card" data-reveal>
        <div class="card-head"><h2>Send a test mail</h2><span class="label-mono">sent at once</span></div>
        <form method="post" action="/admin/mail/test" class="form-grid">
          <div class="field full"><label for="to">To</label>
            <input id="to" name="to" type="email" required maxlength="255" value="{escape(to)}" placeholder="someone@example.com" /></div>
          <div class="form-actions"><button type="submit" class="btn btn-primary"{"" if status["enabled"] else " disabled"}>Send test mail</button></div>
        </form>
        <p class="hint" style="margin-top:12px">The result shows above at once. With a redirect set, the mail goes to that address and its subject names this one.</p>
      </section>
    </div>
    <div class="me-gap">{section_head("Latest mails", "newest first, from logs/mail.log")}</div>
    <section class="card"><ul class="mail-log">{log}</ul></section>
    """
    return admin_shell("mail", "Outbound <em>mail</em>",
                       "The mail service the app uses: its settings, a test mail, and what was sent lately.",
                       content, pending, done, error)


# --------------------------------------------------------------------------- map service (ddd.md 4.1.10)
def render_admin_map(status: dict, places: list[dict], data: dict, queued: int, pending: int,
                     done: str = "", error: str = "") -> str:
    """The geocoding service: its settings, the places it located, and buttons to locate the rest."""
    found = sum(1 for p in places if p["found"])
    rows = [
        ("Service", '<span class="badge ok">on</span>' if status["enabled"] else '<span class="badge off">off (GEOCODER_ENABLED=0)</span>'),
        ("Address", f'<span class="mono">{escape(status["url"])}</span>'),
        ("Introduces itself as", f'<span class="mono">{escape(status["user_agent"])}</span>'),
        ("Places located", f"{found} / {len(places)}"),
        ("Waiting to be located", str(data["pending"] + queued)),
    ]
    dl = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
    def _row(p: dict) -> str:
        result = '<span class="badge ok">found</span>' if p["found"] else '<span class="badge off">not found</span>'
        coords = f'{p["lat"]:.4f}, {p["lon"]:.4f}' if p["found"] else "-"
        return (f'<tr><td><b>{escape(p["query"])}</b><span class="sub">{escape(p["display_name"] or "")}</span></td>'
                f'<td>{result}</td><td class="mono">{coords}</td><td class="date">{p["looked_up_at"]}</td></tr>')

    table = "".join(_row(p) for p in places) or '<tr><td class="empty" colspan="4">No places yet.</td></tr>'
    content = f"""
    <div class="admin-two">
      <section class="card" data-reveal>
        <div class="card-head"><h2>OpenStreetMap</h2><span class="label-mono">Nominatim geocoding</span></div>
        <dl class="dl">{dl}</dl>
        <p class="hint" style="margin-top:14px">Each place is asked once, one second apart, and kept in the database; places not found are asked again after a week.</p>
      </section>
      <section class="card" data-reveal>
        <div class="card-head"><h2>Locate</h2><span class="label-mono">in the background</span></div>
        <form method="post" action="/admin/map/locate" class="inline-form"><button type="submit" class="btn btn-primary btn-sm">Locate the missing places</button></form>
        <form method="post" action="/admin/map/retry" class="inline-form" style="margin-left:8px"><button type="submit" class="btn btn-ghost btn-sm">Ask again for the places not found</button></form>
        <p class="hint" style="margin-top:12px">The map fills in on its own; reload this page to see the results.</p>
        <p style="margin:14px 0 0"><a class="link-arrow" href="/map">Open the map <span class="arrow" aria-hidden="true">&rarr;</span></a></p>
      </section>
    </div>
    <div class="me-gap">{section_head("Located places", f"{len(places)} in the cache")}</div>
    <div class="table-wrap"><table>
      <thead><tr><th>Place</th><th>Result</th><th>Coordinates</th><th>Looked up</th></tr></thead>
      <tbody>{table}</tbody>
    </table></div>
    """
    return admin_shell("map", "Map <em>service</em>",
                       "The OpenStreetMap service that turns city names into points on the map.",
                       content, pending, done, error)

# --------------------------------------------------------------------------- AI assistant (ddd.md 4.1.11)
FEATURE_LABELS = {"chat": "Chat assistant", "match": "CV and posting match", "cover_letter": "Cover letter draft",
                  "translate": "Translation", "posting_draft": "Posting description draft",
                  "summary": "Summary of applications", "admin_test": "Admin test"}


def render_admin_ai(status: dict, usage: dict, pending: int, prompt: str = "", reply: str = "",
                    done: str = "", error: str = "") -> str:
    """The AI service: its settings (the key never shown), the use per feature, a test question, the cache."""
    rows = [
        ("Assistant", '<span class="badge ok">on</span>' if status["enabled"]
         else '<span class="badge off">off: AI_API_KEY is empty</span>'),
        ("Provider", f'<span class="mono">{escape(status["provider"])}</span> (free tier, no payment method)'),
        ("Model", f'<span class="mono">{escape(status["model"])}</span>'),
        ("Key", "set (hidden)" if status["key_set"] else '<span class="muted">not set</span>'),
        ("Daily limit", f'{status["daily_limit"]} requests per person'),
        ("People today", str(usage["people_today"])),
        ("Answers in the cache", str(usage["cached_answers"])),
    ]
    dl = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
    table = "".join(
        f'<tr><td>{FEATURE_LABELS.get(f["feature"], escape(f["feature"]))}</td><td class="num">{f["today"]}</td>'
        f'<td class="num">{f["calls"]}</td><td class="num">{f["cached"]}</td><td class="num">{f["failed"]}</td></tr>'
        for f in usage["features"]
    ) or '<tr><td class="empty" colspan="5">Nobody has used the assistant yet.</td></tr>'
    answer = (f'<div class="ai-out"><p style="white-space:pre-wrap">{escape(reply)}</p>'
              '<p class="ai-note">AI suggestion: check it before you use it.</p></div>') if reply else ""
    disabled = "" if status["enabled"] else " disabled"
    content = f"""
    <div class="admin-two">
      <section class="card" data-reveal>
        <div class="card-head"><h2>Settings</h2><span class="label-mono">from .env</span></div>
        <dl class="dl">{dl}</dl>
        <p class="hint" style="margin-top:14px">Change them in .env, then run docker compose up -d api. The key is never shown here.</p>
      </section>
      <section class="card" data-reveal>
        <div class="card-head"><h2>Ask a test question</h2><span class="label-mono">counts as one request</span></div>
        <form method="post" action="/admin/ai/test" class="form-grid">
          <div class="field full"><label for="prompt">Question</label>
            <textarea id="prompt" name="prompt" rows="3" maxlength="600" required>{escape(prompt)}</textarea></div>
          <div class="form-actions"><button type="submit" class="btn btn-primary"{disabled}>Ask</button></div>
        </form>
        {answer}
      </section>
    </div>
    <div class="me-gap">{section_head("Use per feature", "requests that reached the AI service")}</div>
    <div class="table-wrap">
      <table>
        <thead><tr><th>Feature</th><th>Today</th><th>All time</th><th>From the cache</th><th>Failed</th></tr></thead>
        <tbody>{table}</tbody>
      </table>
    </div>
    <div class="me-gap">{_form("/admin/ai/clear-cache", '<button type="submit" class="btn btn-ghost">Clear the cache</button>',
                               "Clear every cached AI answer?")}
      <p class="hint" style="margin-top:8px">Fit checks, translations and summaries are kept and reused while their texts stay the same; cached answers do not count towards the limit.</p></div>
    """
    return admin_shell("ai", "AI <em>assistant</em>",
                       "The AI service the app uses: its settings, how much it is used, a test question and the cache of answers.",
                       content, pending, done, error)
