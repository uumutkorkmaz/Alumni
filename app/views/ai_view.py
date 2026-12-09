"""The AI assistant on the pages (ddd.md 4.1.11, DESIGN.md "AI assistant"):

- the chat assistant at the bottom right of every page, for signed-in members;
- AI tools on a job posting (fit check, translation, summary of the applications), in its apply form
  (cover letter draft) and in its create and edit form (description draft);
- the translation on an announcement.

Everything here is shown only when the AI is set up (AI_API_KEY in .env). The texts the script shows
later are chosen in Python with pick(), because the page translation does not look into <script>.
The answers are suggestions: every result carries the note "AI suggestion, check it before you use it".
"""
import json
from html import escape

from app.i18n import pick
from app.services import ai


def ai_on() -> bool:
    from app.auth import me

    return me() is not None and ai.enabled()


def _texts() -> dict:
    return {
        "title": pick("Kariyer asistanı", "Career assistant"),
        "sub": pick("Yapay zeka ile, ücretsiz", "AI powered, free"),
        "hello": pick(
            "Merhaba! İş ilanları, staj, CV ve kariyer hakkında sorabilirsin. Kişisel bilgilerini (ad, e-posta, telefon) yazma.",
            "Hi! Ask me about job postings, internships, your CV and your career. Do not write personal details "
            "(name, email, phone).",
        ),
        "placeholder": pick("Sorunu yaz…", "Ask a question…"),
        "send": pick("Gönder", "Send"),
        "open": pick("Kariyer asistanını aç", "Open the career assistant"),
        "close": pick("Kapat", "Close"),
        "clear": pick("Sohbeti temizle", "Clear the chat"),
        "thinking": pick("Düşünüyor…", "Thinking…"),
        "note": pick("Yapay zeka önerisidir; kullanmadan önce kontrol et.", "AI suggestion: check it before you use it."),
        "failed": pick("Bir sorun oldu. Biraz sonra tekrar dene.", "Something went wrong. Try again in a moment."),
        "left": pick("Bugün kalan istek: ", "Requests left today: "),
        "level_no": pick("Bu ilan şu anki kariyer aşamana uygun görünmüyor (seviye farkı).",
                         "This posting does not suit your current career stage (a level mismatch)."),
        "src_both": pick("Kaynak: kariyer profilin ve CV'n", "Built from: your career profile and your CV"),
        "src_unread": pick("CV'n okunamadı (taranmış bir görüntü olabilir); yalnız kariyer profilin kullanıldı:",
                           "Your CV could not be read (it may be a scanned image); only your career profile was used:"),
        "src_none": pick("Profilinde CV yok; /me/profile sayfasından eklersen sonuç daha kişisel olur.",
                         "There is no CV on your profile; add one at /me/profile for a more personal result."),
        "src_gaps": pick("Profilinde eksik olanlar: ", "Missing from your profile: "),
        "gap": {
            "about text (skills, interests)": pick("hakkımda yazısı", "about text"),
            "experience (internships, projects, part-time work)": pick("deneyim", "experience"),
            "education": pick("eğitim", "education"),
            "certificates": pick("sertifikalar", "certificates"),
            "a CV (PDF)": "CV",
            "city": pick("şehir", "city"),
        },
        "score": pick("Uyum puanı", "Fit score"),
        "strengths": pick("Güçlü yanlar", "Strengths"),
        "gaps": pick("Eksikler", "Gaps"),
        "advice": pick("Başvurmadan önce", "Before you apply"),
        "overview": pick("Genel bakış", "Overview"),
        "questions": pick("Mülakat soruları", "Interview questions"),
        "fit": {"high": pick("yüksek uyum", "high fit"), "medium": pick("orta uyum", "medium fit"),
                "low": pick("düşük uyum", "low fit")},
        "more": pick("başvuru daha özetlenmedi (en fazla 12).", "more applications were not summarized (12 at most)."),
        "original": pick("Orijinali göster", "Show the original"),
        "translated": pick("Çeviriyi göster", "Show the translation"),
        "replace": pick("Mevcut metnin yerine taslak yazılsın mı?", "Replace the current text with the draft?"),
        "copy": pick("Kopyala", "Copy"),
        "copied": pick("Kopyalandı", "Copied"),
        "use": pick("Ön yazı alanına koy", "Put it in the cover letter"),
    }


def _ideas(role: str) -> list[str]:
    """Questions to start with, different for each role."""
    if role == "student":
        return [pick("Bana uygun staj ve ilanlar hangileri?", "Which internships and postings suit me?"),
                pick("CV'mi değerlendirir misin?", "Can you review my CV?"),
                pick("Profilimde neler eksik?", "What is missing from my profile?")]
    if role == "alumni":
        return [pick("Deneyimime uygun açık ilanlar hangileri?", "Which open postings suit my experience?"),
                pick("CV'mi değerlendirir misin?", "Can you review my CV?"),
                pick("Kariyerimde bir sonraki adım ne olabilir?", "What could my next career step be?")]
    if role == "academic":
        return [pick("Öğrenciler için bir staj ilanı yazar mısın?", "Can you write an internship posting for students?"),
                pick("Mezunlarımız en çok nerelerde çalışıyor?", "Where do our graduates work most?"),
                pick("Öğrencilere kariyer konusunda nasıl yol gösterebilirim?", "How can I guide students about careers?")]
    if role == "staff":
        return [pick("Kariyer günü için bir duyuru yazar mısın?", "Can you write an announcement for a career day?"),
                pick("Mezunlarımız en çok nerelerde çalışıyor?", "Where do our graduates work most?"),
                pick("İlanlarıma gelen başvuruları nasıl takip ederim?", "How do I follow the applications to my postings?")]
    return [pick("Bekleyen kayıtları nasıl onaylarım?", "How do I approve the pending registrations?"),
            pick("Mezun ve ilan sayıları nasıl?", "What do the numbers of graduates and postings look like?"),
            pick("Yapay zeka kullanımını nereden izlerim?", "Where do I watch the AI usage?")]


def _page_ideas(role: str) -> list[list]:
    """Questions that fit the page the chat is opened on: [[address pattern, [questions]], ...]; the script picks
    the first pattern that matches location.pathname and shows those questions before the general ones."""
    if role in ("student", "alumni"):
        return [
            [r"^/job-postings/\d+$", [pick("Bu ilan bana uygun mu?", "Does this posting suit me?"),
                                     pick("Bu ilanın mülakatına nasıl hazırlanırım?", "How do I prepare for this posting's interview?"),
                                     pick("Ön yazımda neyi öne çıkarmalıyım?", "What should my cover letter stress?")]],
            [r"^/job-postings/?$", [pick("Bana en uygun 3 ilan hangisi?", "Which 3 postings suit me best?")]],
            [r"^/me/profile", [pick("Profilimi nasıl güçlendiririm?", "How can I make my profile stronger?"),
                               pick("CV'mi değerlendirir misin?", "Can you review my CV?")]],
            [r"^/me/applications", [pick("Başvurularımın durumu ne anlama geliyor?", "What do my applications' statuses mean?"),
                                    pick("Mülakata nasıl hazırlanırım?", "How do I prepare for an interview?")]],
            [r"^/me/saved", [pick("Kaydettiğim ilanlardan hangisine önce başvurmalıyım?", "Which saved posting should I apply to first?")]],
            [r"^/users/\d+$", [pick("Bu kişinin kariyer yolundan ne öğrenebilirim?", "What can I learn from this person's career path?")]],
            [r"^/announcements/\d+$", [pick("Bu duyuruyu kısaca özetle", "Summarize this announcement briefly")]],
            [r"^/map", [pick("Mezunlar en çok hangi şehirlerde çalışıyor?", "In which cities do graduates work most?")]],
        ]
    if role in ("academic", "staff"):
        return [
            [r"^/job-postings/\d+$", [pick("Bu ilana gelen başvurular nasıl?", "How are the applications to this posting?"),
                                     pick("Bu ilanın açıklamasını nasıl iyileştiririm?", "How can I improve this posting's description?")]],
            [r"^/announcements", [pick("Kariyer günü için bir duyuru taslağı yazar mısın?", "Can you draft an announcement for a career day?"),
                                  pick("İyi bir duyuru nasıl yazılır?", "What makes a good announcement?")]],
            [r"^/me/postings", [pick("Hangi başvurular kararımı bekliyor?", "Which applications are waiting for my decision?")]],
            [r"^/users/\d+$", [pick("Bu mezunu öğrencilerle nasıl buluşturabilirim?", "How could I bring this graduate together with students?")]],
        ]
    return [
        [r"^/admin/registrations", [pick("Bekleyen kayıtların durumu ne?", "What is the state of the pending registrations?"),
                                    pick("Bir kaydı neye bakarak onaylamalıyım?", "What should I check before approving a registration?")]],
        [r"^/admin/ai", [pick("Yapay zeka bugün ne kadar kullanıldı?", "How much was the AI used today?")]],
        [r"^/admin/users", [pick("Bir kullanıcının rolünü nasıl değiştiririm?", "How do I change a user's role?")]],
        [r"^/admin", [pick("Sitenin bugünkü durumunu özetle", "Summarize the state of the site today")]],
        [r"^/announcements", [pick("Bir duyuru taslağı yazar mısın?", "Can you draft an announcement?")]],
    ]


def widget() -> str:
    """The chat assistant at the bottom right, and the shared script of every AI button on the page."""
    if not ai_on():
        return ""
    from app.auth import me

    user = me()
    t = _texts() | {"user": user["id"], "ideas": _ideas(user["role"]), "page_ideas": _page_ideas(user["role"])}
    if user["role"] in ("academic", "staff"):
        t["hello"] = pick("Merhaba! İlan ve duyuru yazmak, öğrencilere kariyer konusunda yol göstermek ve mezunlarımızın "
                          "nerelerde çalıştığı hakkında sorabilirsiniz.",
                          "Hello! Ask me about writing postings and announcements, guiding students on careers, and where "
                          "our graduates work.")
    elif user["role"] == "admin":
        t["hello"] = pick("Merhaba! Sitenin yönetimi, kayıtlar, içerik ve mezun ile ilan sayıları hakkında sorabilirsiniz.",
                          "Hello! Ask me about running the site, registrations, content and the numbers of graduates and postings.")
    ideas = "".join(f'<button type="button" class="ai-idea">{escape(i)}</button>' for i in t["ideas"])
    return f"""
  <div class="ai-dock">
    <section class="ai-panel" id="ai-panel" role="dialog" aria-modal="false" aria-labelledby="ai-panel-title" hidden>
      <header class="ai-head">
        <span class="ai-mark" aria-hidden="true">{SPARK}</span>
        <div class="ai-head-text"><b id="ai-panel-title">{escape(t["title"])}</b><small>{escape(t["sub"])}</small></div>
        <button type="button" class="ai-icon-btn" id="ai-clear" title="{escape(t["clear"])}" aria-label="{escape(t["clear"])}">{TRASH}</button>
        <button type="button" class="ai-icon-btn" id="ai-close" title="{escape(t["close"])}" aria-label="{escape(t["close"])}">{CROSS}</button>
      </header>
      <div class="ai-log" id="ai-log" aria-live="polite">
        <div class="ai-msg ai-bot">{escape(t["hello"])}</div>
        <div class="ai-ideas" id="ai-ideas">{ideas}</div>
      </div>
      <form class="ai-form" id="ai-form">
        <textarea id="ai-input" rows="1" maxlength="1500" placeholder="{escape(t["placeholder"])}" aria-label="{escape(t["placeholder"])}"></textarea>
        <button type="submit" class="ai-send" aria-label="{escape(t["send"])}" title="{escape(t["send"])}">{SEND}</button>
      </form>
      <p class="ai-foot"><span>{escape(t["note"])}</span><span id="ai-left"></span></p>
    </section>
    <button type="button" class="ai-launcher" id="ai-launcher" aria-controls="ai-panel" aria-expanded="false"
      aria-label="{escape(t["open"])}" title="{escape(t["open"])}">{SPARK}</button>
  </div>
  <script>window.AI_TEXT = {json.dumps(t, ensure_ascii=False)};</script>
  {AI_SCRIPT}"""


# --------------------------------------------------------------------------- the AI tools on the pages
def posting_tools(posting: dict, can_apply: bool, sees_summary: bool, has_applications: bool) -> str:
    """The "AI assistant" card on a job posting's page."""
    if not ai_on():
        return ""
    pid = posting["id"]
    buttons = []
    if can_apply:
        buttons.append(_tool("match", f"/api/ai/match/{pid}", pick("Bu ilana uygunluğumu analiz et", "Check my fit for this posting")))
    if sees_summary and has_applications:
        buttons.append(_tool("summary", f"/api/ai/summary/{pid}", pick("Başvuruları özetle", "Summarize the applications")))
    if posting.get("description"):
        buttons.append(_tool("translate", "/api/ai/translate", pick("İlanı Türkçeye çevir", "Translate the posting into English"),
                             body={"kind": "posting", "id": pid}, target="#posting-text"))
    return f"""
        <section class="card ai-card" data-reveal>
          <h2 class="ai-card-title"><span class="ai-mark" aria-hidden="true">{SPARK}</span>{pick("Yapay zeka asistanı", "AI assistant")}</h2>
          <p class="muted ai-card-lead">{pick("Yapay zeka önerileri. Ad, e-posta ve telefon asla gönderilmez.",
                                               "Suggestions from AI. Names, emails and phone numbers are never sent.")}</p>
          <div class="ai-tools">{"".join(buttons)}</div>
          <div class="ai-out" id="ai-out" hidden></div>
        </section>"""


def announcement_translate(announcement_id: int) -> str:
    if not ai_on():
        return ""
    return _tool("translate", "/api/ai/translate", pick("Türkçeye çevir", "Translate into English"),
                 body={"kind": "announcement", "id": announcement_id}, target="#announcement-text", small=True)


def cover_letter_button(posting_id: int) -> str:
    if not ai_on():
        return ""
    return _tool("letter", f"/api/ai/cover-letter/{posting_id}", pick("Yapay zeka ile taslak yaz", "Draft it with AI"),
                 target="#cover_letter", small=True)


def description_button() -> str:
    if not ai_on():
        return ""
    return _tool("draft", "/api/ai/posting-draft", pick("Yapay zeka ile açıklama taslağı", "Draft the description with AI"),
                 target="#description", small=True)


def announcement_draft_button() -> str:
    """Next to an announcement's text: write or polish it from the title and the notes typed so far."""
    if not ai_on():
        return ""
    return _tool("announce", "/api/ai/announcement-draft", pick("Yapay zeka ile yaz", "Write it with AI"),
                 target="#content", small=True)


def about_draft_button() -> str:
    """Next to "About you" on /me/profile: a draft from the person's own profile and CV."""
    if not ai_on():
        return ""
    return _tool("about", "/api/ai/about-draft", pick("Yapay zeka ile öner", "Suggest it with AI"), target="#bio", small=True)


def _tool(kind: str, url: str, label: str, body: dict | None = None, target: str = "", small: bool = False) -> str:
    size = " btn-sm" if small else ""
    data = f' data-ai-body="{escape(json.dumps(body))}"' if body else ""
    aim = f' data-ai-target="{escape(target)}"' if target else ""
    return (f'<button type="button" class="btn btn-ghost ai-btn{size}" data-ai="{kind}" data-ai-url="{escape(url)}"{data}{aim} '
            f'><span class="ai-mark" aria-hidden="true">{SPARK}</span>{escape(label)}</button>')


SPARK = ('<svg viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true">'
         '<path d="M12 2.5l1.9 5.6 5.6 1.9-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.9z"/>'
         '<path d="M19 14.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z" opacity=".7"/></svg>')
SEND = ('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>')
CROSS = ('<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" '
         'stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>')
TRASH = ('<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" '
         'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg>')

# The chat keeps its messages in sessionStorage (this tab only) and sends the last ones with each
# question; nothing of the chat is stored on the server. Links in answers (/job-postings/5) are made
# clickable; everything else is shown as plain text.
AI_SCRIPT = """
<script>
(function () {
  var T = window.AI_TEXT || {};
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function post(url, body) {
    return fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify(body || {}) }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        if (!r.ok) throw new Error(data.error || data.detail || data.reason || T.failed);
        return data;
      });
    });
  }
  // Plain text with /site/links and **bold** made into elements, line by line.
  function rich(text) {
    var box = el('div', 'ai-text');
    String(text || '').split('\\n').forEach(function (line) {
      var p = el('p'); var trimmed = line.trim();
      if (!trimmed) return;
      if (/^[-*•]\\s+/.test(trimmed)) { p.className = 'ai-li'; trimmed = trimmed.replace(/^[-*•]\\s+/, ''); }
      trimmed.split(/(\\*\\*[^*]+\\*\\*)/).forEach(function (part) {
        if (!part) return;
        if (/^\\*\\*.*\\*\\*$/.test(part)) { var b = el('b'); links(b, part.slice(2, -2)); p.appendChild(b); }
        else links(p, part);
      });
      box.appendChild(p);
    });
    return box;
  }
  function links(parent, text) {
    text.split(/(\\/(?:job-postings|announcements|users|me|map|admin|applications)(?:\\/[\\w-]+)*(?:#new)?)/).forEach(function (part) {
      if (!part) return;
      if (/^\\//.test(part)) { var a = el('a', '', part); a.href = part; parent.appendChild(a); }
      else parent.appendChild(document.createTextNode(part));
    });
  }
  function list(title, items) {
    var wrap = el('div', 'ai-list');
    if (!items || !items.length) return wrap;
    wrap.appendChild(el('h4', '', title));
    var ul = el('ul'); items.forEach(function (x) { ul.appendChild(el('li', '', x)); }); wrap.appendChild(ul);
    return wrap;
  }
  function note() { return el('p', 'ai-note', T.note); }

  // ------------------------------------------------------------------ the chat at the bottom right
  var panel = document.getElementById('ai-panel'), launcher = document.getElementById('ai-launcher');
  if (panel && launcher) {
    var log = document.getElementById('ai-log'), form = document.getElementById('ai-form'),
        input = document.getElementById('ai-input'), ideas = document.getElementById('ai-ideas'),
        left = document.getElementById('ai-left'), KEY = 'ai-chat-' + T.user, OPEN = 'ai-open-' + T.user, history = [];
    try { history = JSON.parse(sessionStorage.getItem(KEY) || '[]'); } catch (e) { history = []; }
    function save() { try { sessionStorage.setItem(KEY, JSON.stringify(history.slice(-20))); } catch (e) {} }
    function bubble(role, text) {
      var b = el('div', 'ai-msg ' + (role === 'user' ? 'ai-me' : 'ai-bot'));
      if (role === 'user') b.textContent = text; else b.appendChild(rich(text));
      log.appendChild(b); log.scrollTop = log.scrollHeight; return b;
    }
    // Questions for the page that is open come first, then the general ones (four at most).
    if (ideas && T.page_ideas) {
      var here = location.pathname, extra = [];
      T.page_ideas.some(function (pair) { if (new RegExp(pair[0]).test(here)) { extra = pair[1]; return true; } return false; });
      if (extra.length) {
        ideas.innerHTML = '';
        extra.concat(T.ideas.filter(function (q) { return extra.indexOf(q) < 0; })).slice(0, 4).forEach(function (q) {
          var b = el('button', 'ai-idea', q); b.type = 'button'; ideas.appendChild(b);
        });
      }
    }
    history.forEach(function (m) { bubble(m.role, m.content); });
    if (history.length && ideas) ideas.hidden = true;
    function status() {
      fetch('/api/ai/status', { credentials: 'same-origin' }).then(function (r) { return r.json(); })
        .then(function (s) { if (s && s.left_today != null) left.textContent = T.left + s.left_today; }).catch(function () {});
    }
    function toggle(open) {
      panel.hidden = !open; launcher.setAttribute('aria-expanded', open ? 'true' : 'false');
      launcher.classList.toggle('is-open', open);
      try { sessionStorage.setItem(OPEN, open ? '1' : ''); } catch (e) {}
      if (open) { status(); setTimeout(function () { input.focus(); log.scrollTop = log.scrollHeight; }, 30); }
    }
    launcher.addEventListener('click', function () { toggle(panel.hidden); });
    document.getElementById('ai-close').addEventListener('click', function () { toggle(false); launcher.focus(); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !panel.hidden) { toggle(false); launcher.focus(); } });
    document.getElementById('ai-clear').addEventListener('click', function () {
      history = []; save(); Array.prototype.slice.call(log.querySelectorAll('.ai-me, .ai-bot, .ai-error')).slice(1).forEach(function (n) { n.remove(); });
      if (ideas) ideas.hidden = false; input.focus();
    });
    try { if (sessionStorage.getItem(OPEN)) toggle(true); } catch (e) {}
    function grow() { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 120) + 'px'; }
    input.addEventListener('input', grow);
    input.addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });
    if (ideas) ideas.addEventListener('click', function (e) {
      var b = e.target.closest('.ai-idea'); if (!b) return; input.value = b.textContent; form.requestSubmit();
    });
    var busy = false;
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var q = input.value.trim(); if (!q || busy) return;
      busy = true; if (ideas) ideas.hidden = true;
      history.push({ role: 'user', content: q }); save(); bubble('user', q);
      input.value = ''; grow();
      var wait = el('div', 'ai-msg ai-bot ai-wait'); wait.appendChild(el('span', 'ai-dots', ''));
      wait.setAttribute('aria-label', T.thinking); log.appendChild(wait); log.scrollTop = log.scrollHeight;
      post('/api/ai/chat', { messages: history.slice(-10), page: location.pathname }).then(function (data) {
        wait.remove(); history.push({ role: 'assistant', content: data.reply }); save(); bubble('assistant', data.reply);
      }).catch(function (err) {
        wait.remove(); history.pop(); save();
        var b = el('div', 'ai-msg ai-error', err.message); log.appendChild(b); log.scrollTop = log.scrollHeight;
      }).then(function () { busy = false; status(); });
    });
  }

  // ------------------------------------------------------------------ the AI buttons on the pages
  function out(btn) {
    var card = btn.closest('.ai-card'); var box = card && card.querySelector('.ai-out');
    if (!box) { box = btn.parentNode.querySelector('.ai-out'); }
    if (!box) {
      var host = btn.parentNode.classList.contains('label-row') ? btn.parentNode : btn;
      box = el('div', 'ai-out'); host.insertAdjacentElement('afterend', box);
    }
    box.hidden = false; box.innerHTML = ''; return box;
  }
  // What a draft or an analysis was built from: the CV (read or not) and what the profile still misses.
  function sources(d, box) {
    var s = d.sources; if (!s) return;
    var p = el('p', 'ai-src');
    if (s.cv && s.cv_read) { p.appendChild(document.createTextNode(T.src_both + ' ')); p.appendChild(el('b', '', s.cv)); }
    else if (s.cv) { p.appendChild(document.createTextNode(T.src_unread + ' ')); p.appendChild(el('b', '', s.cv)); }
    else links(p, T.src_none);
    box.appendChild(p);
    var gaps = (s.profile_gaps || []).filter(function (g) { return g !== 'a CV (PDF)'; });
    if (gaps.length) {
      var g = el('p', 'ai-src'); links(g, T.src_gaps + gaps.map(function (x) { return (T.gap && T.gap[x]) || x; }).join(', ') + ' (/me/profile)');
      box.appendChild(g);
    }
  }
  var show = {
    match: function (d, box) {
      var head = el('div', 'ai-score');
      var ring = el('span', 'ai-ring', String(d.score)); ring.style.setProperty('--p', d.score);
      head.appendChild(ring);
      var txt = el('div'); txt.appendChild(el('b', '', T.score)); txt.appendChild(el('p', '', d.verdict)); head.appendChild(txt);
      box.appendChild(head);
      box.appendChild(list(T.strengths, d.strengths)); box.appendChild(list(T.gaps, d.gaps)); box.appendChild(list(T.advice, d.advice));
      if (d.level_fit === 'no') head.insertAdjacentElement('afterend', el('p', 'ai-warn', T.level_no));
      sources(d, box);
    },
    summary: function (d, box) {
      box.appendChild(el('h4', '', T.overview)); box.appendChild(el('p', '', d.overview));
      d.candidates.forEach(function (c) {
        var item = el('div', 'ai-cand');
        var top = el('div', 'ai-cand-top'); var a = el('a', '', c.name); a.href = '#applicants';
        top.appendChild(a);
        if (c.fit) top.appendChild(el('span', 'ai-fit ai-fit-' + c.fit, (T.fit && T.fit[c.fit]) || c.fit));
        item.appendChild(top); item.appendChild(el('p', '', c.summary));
        item.appendChild(list(T.strengths, c.strengths)); item.appendChild(list(T.questions, c.questions));
        box.appendChild(item);
      });
      if (d.more) box.appendChild(el('p', 'ai-note', d.more + ' ' + T.more));
    },
    translate: function (d, box, btn) {
      var target = document.querySelector(btn.dataset.aiTarget);
      var titleEl = document.querySelector('.page-hero h1, .hero h1, h1');
      if (!target) { box.appendChild(rich(d.body)); return; }
      if (!target.dataset.original) { target.dataset.original = target.textContent; if (titleEl) titleEl.dataset.original = titleEl.textContent; }
      var on = true;
      function apply() {
        target.textContent = on ? d.body : target.dataset.original;
        if (titleEl) titleEl.textContent = on ? d.title : titleEl.dataset.original;
        flip.textContent = on ? T.original : T.translated;
      }
      var flip = el('button', 'btn btn-ghost btn-sm'); flip.type = 'button';
      flip.addEventListener('click', function () { on = !on; apply(); });
      box.appendChild(flip); apply();
      btn.hidden = true;
    },
    letter: function (d, box, btn) {
      var area = document.querySelector(btn.dataset.aiTarget);
      if (area && (!area.value.trim() || confirm(T.replace))) { area.value = d.text; area.rows = 10; area.focus(); }
      sources(d, box);
    },
    draft: function (d, box, btn) {
      var area = document.querySelector(btn.dataset.aiTarget);
      if (area && (!area.value.trim() || confirm(T.replace))) { area.value = d.text; area.style.minHeight = '260px'; area.focus(); }
    },
    announce: function (d, box, btn) {
      var f = btn.form || document, area = f.querySelector(btn.dataset.aiTarget), title = f.querySelector('[name=title]');
      if (area && (!area.value.trim() || confirm(T.replace))) {
        area.value = d.text; area.style.minHeight = '220px';
        if (title && d.title) title.value = d.title;
        area.focus();
      }
    },
    about: function (d, box, btn) {
      var area = (btn.form || document).querySelector(btn.dataset.aiTarget);
      if (area && (!area.value.trim() || confirm(T.replace))) { area.value = d.text; area.focus(); }
      sources(d, box);
    }
  };
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-ai]'); if (!btn || btn.disabled) return;
    var kind = btn.dataset.ai, body = btn.dataset.aiBody ? JSON.parse(btn.dataset.aiBody) : {};
    if (kind === 'announce') {
      var af = btn.form || document, t = af.querySelector('[name=title]'), c = af.querySelector('[name=content]');
      body.title = t ? t.value : ''; body.notes = c ? c.value : '';
    }
    if (kind === 'draft') {
      var f = btn.form || document;
      ['title', 'company', 'city', 'employment_type'].forEach(function (k) { var i = f.querySelector('[name=' + k + ']'); body[k] = i ? i.value : ''; });
    }
    var box = out(btn); btn.disabled = true; btn.classList.add('is-busy');
    var wait = el('p', 'ai-wait-line'); wait.appendChild(el('span', 'ai-dots', '')); wait.appendChild(document.createTextNode(' ' + T.thinking));
    box.appendChild(wait);
    post(btn.dataset.aiUrl, body).then(function (d) {
      box.innerHTML = ''; show[kind](d, box, btn);
      if (box.childNodes.length) box.appendChild(note()); else { box.appendChild(note()); }
    }).catch(function (err) {
      box.innerHTML = ''; box.appendChild(el('p', 'ai-error', err.message));
    }).then(function () { btn.disabled = false; btn.classList.remove('is-busy'); });
  });
})();
</script>
"""
