"""Which email goes to whom, and when (ddd.md 4.1.9). The models call these functions right after the
change is saved; each one builds the mail and hands it to the mailer, which sends it in the background.

Every mail is written in Turkish with a short English version under it (the site has both languages and
we do not know which one the reader uses), in one shared, plain HTML layout that mail programs show
well. Links point to APP_BASE_URL (http://localhost:8000 by default).
"""
import os
from html import escape
from urllib.parse import quote

from app.services import mailer

STATUS_TR = {
    "submitted": "gönderildi", "under_review": "inceleniyor", "interview": "mülakata çağrıldın",
    "accepted": "kabul edildi", "rejected": "olumsuz sonuçlandı", "withdrawn": "geri çekildi",
}
STATUS_EN = {
    "submitted": "submitted", "under_review": "under review", "interview": "invited to an interview",
    "accepted": "accepted", "rejected": "not successful", "withdrawn": "withdrawn",
}


def base_url() -> str:
    return os.environ.get("APP_BASE_URL", "http://localhost:8000").rstrip("/")


def _first(name: str) -> str:
    parts = (name or "").split()
    return parts[0] if parts else (name or "")


# --------------------------------------------------------------------------- the layout
def _layout(title: str, tr_html: str, en_html: str, button: tuple[str, str] | None = None) -> str:
    """One mail: header bar, the Turkish text, an optional button, the English text, a footer."""
    btn = ""
    if button:
        label, url = button
        btn = (
            '<table role="presentation" cellspacing="0" cellpadding="0" style="margin:24px 0 8px"><tr>'
            f'<td style="border-radius:10px;background:#2c7a64"><a href="{escape(url)}" '
            'style="display:inline-block;padding:12px 22px;font-weight:600;font-size:15px;color:#ffffff;'
            f'text-decoration:none;border-radius:10px">{escape(label)}</a></td></tr></table>'
            f'<p style="margin:0 0 8px;font-size:12px;color:#6b7c76;word-break:break-all">{escape(url)}</p>'
        )
    return f"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title></head>
<body style="margin:0;padding:0;background:#eef2f0;font-family:Segoe UI,Arial,Helvetica,sans-serif;color:#18221f">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#eef2f0;padding:24px 12px"><tr><td align="center">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background:#ffffff;border-radius:14px;overflow:hidden;border:1px solid #d9e2de">
<tr><td style="background:#0d1614;padding:18px 24px">
  <table role="presentation" cellspacing="0" cellpadding="0"><tr>
    <td style="width:34px;height:34px" valign="middle" align="center">
      <div style="width:24px;height:24px;border:3px solid #e8e2d3;border-radius:50%;text-align:center;line-height:24px">
        <span style="display:inline-block;width:10px;height:10px;background:#d4a64a;border-radius:50%;vertical-align:middle"></span></div></td>
    <td style="padding-left:12px;color:#e3e9e6;font-family:Georgia,'Times New Roman',serif;font-weight:700;font-size:22px">İz
      <div style="font-family:Segoe UI,Arial,sans-serif;font-weight:400;font-size:11px;letter-spacing:.08em;color:#98a7a1">BIRAKTIĞIN İZ, AÇTIĞIN YOL · İÜ YBS</div></td>
  </tr></table>
</td></tr>
<tr><td style="height:3px;background:#b8860b;line-height:3px;font-size:0">&nbsp;</td></tr>
<tr><td style="padding:28px 28px 8px;font-size:15px;line-height:1.6">
  <h1 style="margin:0 0 14px;font-size:21px;line-height:1.3;color:#0d1614">{escape(title)}</h1>
  {tr_html}
  {btn}
</td></tr>
<tr><td style="padding:8px 28px 24px;font-size:13px;line-height:1.55;color:#5b6b66">
  <div style="border-top:1px solid #e3e9e6;padding-top:14px"><b style="color:#3d4d48">English</b><br>{en_html}</div>
</td></tr>
<tr><td style="background:#f6f8f7;padding:14px 28px;font-size:11px;color:#7d8c87;line-height:1.5">
  İz · Bıraktığın iz, açtığın yol · İstanbul Üniversitesi İktisat Fakültesi · Yönetim Bilişim Sistemleri<br>
  Bu e-posta otomatik gönderildi, yanıtlamayın. · This is an automatic email, please do not reply.
</td></tr>
</table></td></tr></table></body></html>"""


def _text(title: str, tr: str, en: str, url: str = "") -> str:
    link = f"\n\n{url}" if url else ""
    return f"{title}\n\n{tr}{link}\n\n---\nEnglish\n{en}\n\nİz · Bıraktığın iz, açtığın yol"


def _p(text: str) -> str:
    return f'<p style="margin:0 0 12px">{text}</p>'


def _send(to: str, kind: str, subject: str, title: str, tr: str, en: str, tr_plain: str, en_plain: str,
          button: tuple[str, str] | None = None) -> None:
    mailer.send(mailer.Mail(
        to=to, subject=subject, kind=kind,
        html=_layout(title, tr, en, button),
        text=_text(title, tr_plain, en_plain, button[1] if button else ""),
    ))


# --------------------------------------------------------------------------- registration
def registration_received(user: dict, token: str | None, again: int = 1) -> None:
    """After registering (or applying again): please verify your email; the review comes next. A person
    applying again whose email is already verified gets no link (token None)."""
    if token is None:
        _send(
            user["email"], "registration_received",
            "Başvurun alındı · Your application was received",
            f"Merhaba {_first(user['name'])}, başvurun alındı",
            _p(f"Merhaba <b>{escape(_first(user['name']))}</b>, yeni bilgilerin ve belgen bize ulaştı. "
               f"Bu {again}. başvurun; yönetici en kısa sürede inceleyecek. Sonucu e-postayla bildireceğiz."),
            f"Your new details and document were received (application {again}). An admin will review them soon.",
            f"Yeni bilgilerin ve belgen bize ulaştı ({again}. başvuru). Sonucu e-postayla bildireceğiz.",
            f"Your new details and document were received (application {again}).",
        )
        return
    url = f"{base_url()}/verify-email?token={quote(token)}"
    name = escape(_first(user["name"]))
    nth = f" Bu {again}. başvurun." if again > 1 else ""
    nth_en = f" This is application {again}." if again > 1 else ""
    _send(
        user["email"], "verify_email",
        "E-posta adresini doğrula · Verify your email",
        f"Merhaba {_first(user['name'])}, başvurun alındı",
        _p(f"Merhaba <b>{name}</b>, kaydın ve belgen bize ulaştı.{nth}")
        + _p("Başvurunun incelemeye girmesi için önce <b>e-posta adresini doğrula</b>. Bağlantı 48 saat geçerli."),
        f"Your registration and document were received.{nth_en} Please verify your email address first; "
        "the review starts after that. The link is valid for 48 hours.",
        f"Merhaba {_first(user['name'])}, kaydın ve belgen bize ulaştı.{nth} Başvurunun incelemeye girmesi için "
        "e-posta adresini doğrula (bağlantı 48 saat geçerli):",
        "Please verify your email address; the link is valid for 48 hours.",
        ("E-postamı doğrula · Verify my email", url),
    )


def verification_link(user: dict, token: str) -> None:
    """A new link, asked for on the status page or on an expired link's page."""
    url = f"{base_url()}/verify-email?token={quote(token)}"
    _send(
        user["email"], "verify_email",
        "Yeni doğrulama bağlantın · Your new verification link",
        "Yeni doğrulama bağlantın",
        _p(f"Merhaba <b>{escape(_first(user['name']))}</b>, istediğin yeni doğrulama bağlantısı aşağıda. "
           "Önceki bağlantılar artık çalışmaz; bu bağlantı 48 saat geçerli."),
        "Here is the new verification link you asked for. Earlier links no longer work; this one is valid for 48 hours.",
        "İstediğin yeni doğrulama bağlantısı (48 saat geçerli):",
        "Your new verification link (valid for 48 hours).",
        ("E-postamı doğrula · Verify my email", url),
    )


def registration_approved(user: dict) -> None:
    url = f"{base_url()}/login"
    _send(
        user["email"], "registration_approved",
        "Hesabın onaylandı · Your account is approved",
        "Hesabın onaylandı 🎓",
        _p(f"Merhaba <b>{escape(_first(user['name']))}</b>, belgen incelendi ve <b>hesabın açıldı</b>.")
        + _p("Kayıtta belirlediğin e-posta ve şifreyle giriş yapabilirsin. Profilini doldurarak başla: "
             "deneyim, eğitim ve sertifikalarını ekle."),
        "Your document was checked and your account is open. Sign in with the email and password you chose.",
        f"Merhaba {_first(user['name'])}, belgen incelendi ve hesabın açıldı. E-posta ve şifrenle giriş yapabilirsin:",
        "Your account is approved; sign in with your email and password.",
        ("Giriş yap · Sign in", url),
    )


def registration_rejected(user: dict, reason: str, left: int) -> None:
    url = f"{base_url()}/register?email={quote(user['email'])}&role={quote(user.get('role') or '')}"
    if left:
        tr_next = f"Bilgilerini ya da belgeni düzeltip aynı e-postayla <b>yeniden başvurabilirsin</b> ({left} hakkın kaldı). Yeniden başvurmazsan kaydın 30 gün sonra silinir."
        en_next = f"You can correct your details or document and apply again with the same email ({left} left). Otherwise the registration is deleted after 30 days."
        button = ("Yeniden başvur · Apply again", url)
    else:
        tr_next = "Başvuru hakların doldu; bu e-postayla yeniden başvurulamaz. Bir hata olduğunu düşünüyorsan bölümle iletişime geç."
        en_next = "All applications are used; this email cannot apply again. Contact the department if you think this is a mistake."
        button = None
    _send(
        user["email"], "registration_rejected",
        "Başvurun hakkında · About your registration",
        "Başvurun reddedildi",
        _p(f"Merhaba <b>{escape(_first(user['name']))}</b>, başvurun incelendi ve bu kez onaylanmadı.")
        + f'<p style="margin:0 0 12px;padding:12px 14px;background:#fbeeee;border-left:3px solid #c0392b;border-radius:6px">'
          f'<span style="font-size:11px;letter-spacing:.06em;color:#8a5a5a">NEDEN</span><br>{escape(reason or "-")}</p>'
        + _p(tr_next),
        f"Your registration was not approved. Reason: {escape(reason or '-')}. {en_next}",
        f"Başvurun onaylanmadı. Neden: {reason or '-'}. " + tr_next.replace("<b>", "").replace("</b>", ""),
        f"Your registration was not approved. Reason: {reason or '-'}. {en_next}",
        button,
    )


# --------------------------------------------------------------------------- applications
def application_received(poster: dict, applicant: dict, posting: dict) -> None:
    """To the person who published the posting: someone applied."""
    url = f"{base_url()}/me/postings#received"
    title = escape(posting["title"])
    _send(
        poster["email"], "application_received",
        f"Yeni başvuru: {posting['title']} · New application",
        "İlanına yeni bir başvuru geldi",
        _p(f"Merhaba <b>{escape(_first(poster['name']))}</b>, <b>{escape(applicant['name'])}</b> "
           f"“{title}” ilanına başvurdu.")
        + _p("Başvuruyu, ön yazıyı ve varsa CV'yi İlanlarım sayfasında görüp karar verebilirsin."),
        f"{escape(applicant['name'])} applied to your posting “{title}”. See the application, the cover letter and "
        "the CV on My postings.",
        f"{applicant['name']}, \"{posting['title']}\" ilanına başvurdu. İlanlarım sayfasından inceleyebilirsin:",
        f"{applicant['name']} applied to your posting \"{posting['title']}\".",
        ("Başvuruyu gör · See the application", url),
    )


def application_status(applicant: dict, posting: dict, status: str) -> None:
    """To the applicant: the poster, staff or an admin moved the application on."""
    url = f"{base_url()}/me/applications"
    title = escape(posting["title"])
    tr_status = STATUS_TR.get(status, status)
    en_status = STATUS_EN.get(status, status)
    extra = {
        "interview": "Tebrikler! İlan sahibi seninle iletişime geçecek; e-postanı ve telefonunu takip et.",
        "accepted": "Tebrikler, başvurun kabul edildi! 🎉",
        "rejected": "Bu sefer olmadı; açık ilanlara göz atmaya devam et.",
    }.get(status, "")
    _send(
        applicant["email"], "application_status",
        f"Başvuru durumu: {posting['title']} · Application update",
        "Başvurunun durumu değişti",
        _p(f"Merhaba <b>{escape(_first(applicant['name']))}</b>, “{title}” ilanına yaptığın başvuru: "
           f'<b style="color:#2c7a64">{escape(tr_status)}</b>.')
        + (_p(extra) if extra else ""),
        f"Your application to “{title}” is now: <b>{escape(en_status)}</b>.",
        f"\"{posting['title']}\" ilanına başvurun: {tr_status}. {extra}",
        f"Your application to \"{posting['title']}\" is now: {en_status}.",
        ("Başvurularım · My applications", url),
    )


def application_withdrawn(poster: dict, applicant: dict, posting: dict) -> None:
    url = f"{base_url()}/me/postings#received"
    _send(
        poster["email"], "application_withdrawn",
        f"Başvuru geri çekildi: {posting['title']} · Application withdrawn",
        "Bir başvuru geri çekildi",
        _p(f"Merhaba <b>{escape(_first(poster['name']))}</b>, <b>{escape(applicant['name'])}</b> "
           f"“{escape(posting['title'])}” ilanına yaptığı başvuruyu geri çekti."),
        f"{escape(applicant['name'])} withdrew their application to “{escape(posting['title'])}”.",
        f"{applicant['name']}, \"{posting['title']}\" ilanına yaptığı başvuruyu geri çekti.",
        f"{applicant['name']} withdrew their application to \"{posting['title']}\".",
        ("İlanlarım · My postings", url),
    )


# --------------------------------------------------------------------------- security
def password_reset_link(user: dict, token: str) -> None:
    """"Forgot my password": a link to choose a new one, valid for 1 hour."""
    url = f"{base_url()}/reset-password?token={quote(token)}"
    _send(
        user["email"], "password_reset",
        "Şifreni sıfırla · Reset your password",
        "Şifreni sıfırla",
        _p(f"Merhaba <b>{escape(_first(user['name']))}</b>, hesabın için şifre sıfırlama istendi. "
           "Yeni şifreni belirlemek için aşağıdaki bağlantıyı kullan; bağlantı <b>1 saat</b> geçerli ve tek kullanımlık.")
        + _p("Bu isteği sen yapmadıysan bu e-postayı yok sayabilirsin; şifren değişmez."),
        "Someone asked to reset the password of your account. Use the link to choose a new one; it is valid for "
        "1 hour and works once. If this was not you, ignore this email: your password stays the same.",
        f"Merhaba {_first(user['name'])}, şifre sıfırlama istendi. Yeni şifreni bu bağlantıyla belirle (1 saat geçerli). "
        "Sen istemediysen bu e-postayı yok say.",
        "Reset your password with this link (valid for 1 hour). If this was not you, ignore this email.",
        ("Yeni şifre belirle · Choose a new password", url),
    )


def password_changed(user: dict) -> None:
    url = f"{base_url()}/me/security"
    _send(
        user["email"], "password_changed",
        "Şifren değiştirildi · Your password was changed",
        "Şifren değiştirildi",
        _p(f"Merhaba <b>{escape(_first(user['name']))}</b>, hesabının şifresi az önce değiştirildi ve diğer "
           "tarayıcılardaki oturumların kapatıldı.")
        + _p("<b>Bunu sen yapmadıysan</b> hemen şifreni değiştir ve bölümle iletişime geç."),
        "The password of your account was just changed and your other sessions were signed out. "
        "If this was not you, change your password at once and contact the department.",
        f"Merhaba {_first(user['name'])}, hesabının şifresi değiştirildi. Bunu sen yapmadıysan hemen şifreni değiştir.",
        "Your password was changed. If this was not you, change it at once.",
        ("Güvenlik ayarları · Security", url),
    )


def test_mail(to: str) -> mailer.Mail:
    """For `python -m app.cli send-test-mail`: one mail, sent right away."""
    return mailer.Mail(
        to=to, kind="test", subject="İz: test e-postası · test email",
        html=_layout("Test e-postası", _p("SMTP ayarların çalışıyor: bu e-posta İz'den gönderildi."),
                     "Your SMTP settings work: this email was sent by İz."),
        text="Test e-postası\n\nSMTP ayarların çalışıyor.\n\nYour SMTP settings work.",
    )
