from html import escape

from datetime import datetime

from app import policy
from app.auth import me
from app.images import IMAGE_MAX_BYTES
from app.views import ai_view
from app.views.avatar import avatar
from app.views.layout import (
    alert,
    back_link,
    button,
    edit_header,
    filter_toolbar,
    new_button,
    page_hero,
    plural,
    render_page,
    row_actions,
)

ACTIVE = "/announcements"


def _ago(moment: datetime | None, seconds: int | None) -> str:
    """"just now", "5 minutes ago", "3 days ago"; older than a month: the date. (Translated by the catalogue.)
    `seconds` is the age worked out by the database."""
    if moment is None or seconds is None:
        return moment.strftime("%Y-%m-%d") if moment else ""
    seconds = max(seconds, 0)
    if seconds < 60:
        return "just now"
    minutes = seconds // 60
    if minutes < 60:
        return "1 minute ago" if minutes == 1 else f"{minutes} minutes ago"
    hours = minutes // 60
    if hours < 24:
        return "1 hour ago" if hours == 1 else f"{hours} hours ago"
    days = hours // 24
    if days < 30:
        return "1 day ago" if days == 1 else f"{days} days ago"
    return f"{moment:%Y-%m-%d}"


def _role_line(a: dict) -> str:
    """Under the author's name: academic title and department, a staff member's position, or the role."""
    role = a.get("author_role")
    if role == "academic":
        line = " · ".join(x for x in (a.get("author_title"), a.get("author_department")) if x)
        return escape(line or "Academic")
    if role == "staff":
        return escape(a.get("author_position") or "Staff")
    if role == "admin":
        return "Administrator"
    return "Department"


def _post(a: dict, full: bool = False) -> str:
    """One post as a card. `full` (the detail page) shows the whole text and no title."""
    base = f"/announcements/{a['id']}"
    face = avatar(a.get("author_id"), a["author"], a.get("author_photo"), "md")
    if a.get("author_id"):
        face = f'<a class="feed-face" href="/users/{a["author_id"]}" tabindex="-1" aria-hidden="true">{face}</a>'
        name = f'<a class="feed-author" href="/users/{a["author_id"]}">{escape(a["author"])}</a>'
    else:
        name = f'<span class="feed-author">{escape(a["author"])}</span>'
    moment = (
        f'<time datetime="{a["created_dt"]:%Y-%m-%dT%H:%M}" title="{a["created_at"]}">{_ago(a["created_dt"], a.get("age_seconds"))}</time>'
    )
    title = "" if full else f'<h2 class="feed-title"><a href="{base}">{escape(a["title"])}</a></h2>'
    text_id = ' id="announcement-text"' if full else ""
    text_class = "feed-text" if full else "feed-text is-clamped"
    more = "" if full else (
        '<button type="button" class="feed-more" hidden data-t-more="Read more" data-t-less="Show less" '
        'aria-expanded="false">Read more</button>'
    )
    picture = ""
    if a.get("has_image") and a.get("image_url"):
        img = (f'<img class="feed-image" src="{a["image_url"]}" alt="{escape(a["title"])}" '
               'loading="lazy" decoding="async" />')
        shown = img if full else f'<a href="{base}">{img}</a>'
        picture = f'<div class="feed-media">{shown}</div>'
    can = policy.can_edit_announcement(a)
    foot = ""
    if can and not full:
        foot = f'<footer class="feed-foot">{row_actions(base, "announcement", True, True)}</footer>'
    return (
        f'<article class="feed-card" id="post-{a["id"]}" data-filter-item data-reveal>'
        f'<header class="feed-head">{face}'
        f'<div class="feed-who">{name}<span class="feed-sub">{_role_line(a)}</span></div>'
        f'<span class="feed-time">{moment}</span></header>'
        f'<div class="feed-body">{title}<p class="{text_class}"{text_id}>{escape(a["content"])}</p>{more}</div>'
        f"{picture}{foot}</article>"
    )


def _composer(authors: list[dict], draft: dict | None, error: str | None) -> str:
    """The "Share an announcement..." card: opens into the create form (no script needed)."""
    user = me() or {}
    opened = " open" if (draft or error) else ""
    face = avatar(user.get("id"), user.get("name", ""), user.get("photo_updated_at"), "md")
    return f"""
    <details class="feed-card composer" id="new"{opened} data-reveal>
      <summary class="composer-bar">{face}<span class="composer-prompt">Share an announcement...</span>
        <span class="btn btn-primary btn-sm composer-go">Publish</span></summary>
      <div class="composer-form">{_announcement_form("/announcements", authors, draft, error)}</div>
    </details>
    <script>
    (function () {{
      var box = document.getElementById('new');
      function show() {{ if (box && location.hash === '#new') {{ box.open = true; box.scrollIntoView({{block: 'start'}}); }} }}
      window.addEventListener('hashchange', show); show();
    }})();
    </script>"""


def render_announcement_list(
    announcements: list[dict], authors: list[dict], error: str | None = None, draft: dict | None = None
) -> str:
    posts = "".join(_post(a) for a in announcements) or (
        '<p class="feed-empty">No announcements yet. Publish the first one.</p>'
    )
    body = f"""
    {page_hero(
        "Notice board",
        "News for <em>graduates</em>",
        "Announcements from the department and the faculty: news, events and notices for MIS graduates.",
        (new_button("New announcement") if policy.can_publish() else "") + button("Job postings", "/job-postings"),
        size="compact",
    )}
    <div class="feed">
      {_composer(authors, draft, error) if policy.can_publish() else ""}
      {filter_toolbar("announcement-feed", plural(len(announcements), "announcement"))}
      <div id="announcement-feed" class="feed-list">{posts}</div>
    </div>
    {_FEED_SCRIPT}
    """
    return render_page("Announcements", body, ACTIVE)


# "Read more" shows only on posts whose text is cut off by the line clamp.
_FEED_SCRIPT = """
<script>
(function () {
  document.querySelectorAll('.feed-text.is-clamped').forEach(function (text) {
    var more = text.parentNode.querySelector('.feed-more');
    if (!more) return;
    function measure() { if (text.classList.contains('is-clamped')) more.hidden = text.scrollHeight <= text.clientHeight + 1; }
    measure();
    window.addEventListener('load', measure);
    more.addEventListener('click', function () {
      var open = text.classList.toggle('is-clamped') === false;
      more.textContent = open ? more.dataset.tLess : more.dataset.tMore;
      more.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  });
})();
</script>
"""


def render_announcement_detail(announcement: dict) -> str:
    a = announcement
    body = f"""
    {page_hero(
        f"Announcement #{a['id']}",
        escape(a['title']),
        "",
        (button("Edit", f"/announcements/{a['id']}/edit", "primary") if policy.can_edit_announcement(a) else "")
        + ai_view.announcement_translate(a["id"])
        + button("All announcements", "/announcements"),
        size="compact",
    )}
    <div class="feed">{_post(a, full=True)}</div>
    {back_link("/announcements", "Back to announcements")}
    """
    return render_page(a["title"], body, ACTIVE, narrow=True)


def render_announcement_edit_form(
    announcement: dict, authors: list[dict], error: str | None = None, draft: dict | None = None
) -> str:
    a = announcement
    body = f"""
    {edit_header("announcement", f"Announcement #{a['id']}")}
    <section class="card card-featured">
      {_announcement_form(f"/announcements/{a['id']}/edit", authors, {**a, **(draft or {})}, error, a)}
    </section>
    {back_link(f"/announcements/{a['id']}", "Back to the announcement")}
    """
    return render_page("Edit announcement", body, ACTIVE, narrow=True)


def _announcement_form(
    action: str, authors: list[dict], values: dict | None = None, error: str | None = None,
    saved: dict | None = None,
) -> str:
    """The form. `values` fill the fields (a draft after an error, or the saved post); `saved` is the
    post being edited (it has an id and maybe a picture)."""
    a = values or {}

    def value(key: str) -> str:
        return escape(str(a.get(key) or ""))

    author_options = "".join(
        f'<option value="{u["id"]}"{" selected" if u["id"] == a.get("author_id") else ""}>'
        f'{escape(u["name"])} ({u["role"]})</option>'
        for u in authors
    ) or '<option value="" disabled selected>No academic, staff or admin account yet</option>'
    # Only an admin names the author; everyone else publishes as themself (ddd.md 4.1.3).
    if policy.is_admin():
        author_field = (
            '<div class="field"><label for="author_id">Author (academic, staff or admin)</label>'
            f'<select id="author_id" name="author_id" required>{author_options}</select></div>'
        )
    else:
        user = me()
        shown = escape((saved or {}).get("author") or (user["name"] if user else ""))
        author_field = f'<div class="field"><span class="label-like">Author</span><p class="fixed-value">{shown}</p></div>'
    editing = saved is not None
    submit_label = "Save changes" if editing else "Publish"
    cancel = f'<a class="btn btn-ghost" href="/announcements/{saved["id"]}">Cancel</a>' if editing else ""
    current = ""
    if editing and saved.get("has_image"):
        current = (
            f'<div class="image-current"><img src="{saved["image_url"]}" alt="Current picture" loading="lazy" />'
            '<label class="check"><input type="checkbox" name="remove_image" value="1"'
            f'{" checked" if a.get("remove_image") else ""} /> Remove image</label></div>'
        )
    mb = IMAGE_MAX_BYTES // (1024 * 1024)
    return f"""
    <form class="form-grid announcement-form" method="post" action="{action}" enctype="multipart/form-data">
      {f'<div class="field full">{alert(error)}</div>' if error else ""}
      <div class="field"><label for="title">Title</label>
        <input id="title" type="text" name="title" value="{value('title')}" maxlength="200" required /></div>
      {author_field}
      <div class="field full"><div class="label-row"><label for="content">Content</label>{ai_view.announcement_draft_button()}</div>
        <textarea id="content" name="content" rows="7" required>{value('content')}</textarea></div>
      <div class="field full image-field"><label for="image-{'edit' if editing else 'new'}">Photo (optional)</label>
        {current}
        <input id="image-{'edit' if editing else 'new'}" type="file" name="image"
          accept="image/jpeg,image/png,image/webp" data-image-input />
        <span class="small-note">JPEG, PNG or WebP, up to {mb} MB.</span>
        <img class="image-preview" alt="Preview of the chosen picture" hidden />
      </div>
      <div class="form-actions"><button type="submit" class="btn btn-primary">{submit_label}</button>{cancel}</div>
    </form>
    <script>
    document.querySelectorAll('input[data-image-input]').forEach(function (input) {{
      if (input.dataset.bound) return;
      input.dataset.bound = '1';
      var preview = input.parentNode.querySelector('.image-preview');
      input.addEventListener('change', function () {{
        var file = input.files && input.files[0];
        if (preview.src && preview.src.indexOf('blob:') === 0) URL.revokeObjectURL(preview.src);
        if (file && file.type.indexOf('image/') === 0) {{ preview.src = URL.createObjectURL(file); preview.hidden = false; }}
        else {{ preview.removeAttribute('src'); preview.hidden = true; }}
      }});
    }});
    </script>
    """
