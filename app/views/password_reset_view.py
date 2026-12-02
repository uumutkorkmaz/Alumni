"""The "forgot my password" pages (ddd.md 4.1.9). Public pages, written in Turkish like the login page;
the TR | EN switch translates them."""
from html import escape

from app.views.layout import alert, button, page_hero, render_page

ACTIVE = "/login"


def render_forgot_page(email: str = "", sent: bool = False) -> str:
    if sent:
        body = f"""
    {page_hero("Şifremi unuttum", "Bağlantı <em>gönderildi</em>",
               "Bu e-postayla açık bir hesap varsa şifre sıfırlama bağlantısını az önce gönderdik. "
               "Bağlantı 1 saat geçerli. Gelen kutunu ve gereksiz klasörünü kontrol et.",
               button("Giriş yap", "/login", "primary", arrow=True) + button("Ana sayfa", "/"), size="compact")}
    """
        return render_page("Şifremi unuttum", body, ACTIVE, narrow=True, lang="tr")
    body = f"""
    {page_hero("Şifremi unuttum", "Şifreni <em>sıfırla</em>",
               "Hesabının e-posta adresini yaz; yeni şifre belirlemen için bir bağlantı gönderelim.", size="compact")}
    <section class="card card-featured login-card" data-reveal>
      <form method="post" action="/forgot-password" class="form-grid">
        <div class="field full"><label for="email">E-posta</label>
          <input id="email" name="email" type="email" required maxlength="255" autocomplete="email"
                 value="{escape(email)}" placeholder="ornek@gmail.com" /></div>
        <div class="form-actions"><button type="submit" class="btn btn-primary">Bağlantı gönder <span class="arrow" aria-hidden="true">&rarr;</span></button></div>
      </form>
      <hr class="divider" />
      <p class="switch-auth">Şifreni hatırladın mı? <a href="/login">Giriş yap</a></p>
    </section>
    """
    return render_page("Şifremi unuttum", body, ACTIVE, narrow=True, lang="tr")


def render_reset_page(token: str, valid: bool, error: str = "") -> str:
    if not valid:
        body = f"""
    {page_hero("Şifre sıfırlama", "Bu bağlantı <em>geçersiz</em>",
               "Şifre sıfırlama bağlantıları 1 saat geçerli ve yalnızca bir kez kullanılabilir. Yeni bir bağlantı iste.",
               button("Yeni bağlantı iste", "/forgot-password", "primary", arrow=True) + button("Giriş yap", "/login"),
               size="compact")}
    """
        return render_page("Şifre sıfırlama", body, ACTIVE, narrow=True, lang="tr")
    body = f"""
    {page_hero("Şifre sıfırlama", "Yeni <em>şifreni</em> belirle",
               "En az 8 karakter; en az bir harf ve bir rakam. Şifren değişince açık olan bütün oturumların kapanır.",
               size="compact")}
    <section class="card card-featured login-card" data-reveal>
      {alert(error)}
      <form method="post" action="/reset-password" class="form-grid">
        <input type="hidden" name="token" value="{escape(token)}" />
        <div class="field full"><label for="new">Yeni şifre</label>
          <input id="new" name="new" type="password" required minlength="8" maxlength="128" autocomplete="new-password" /></div>
        <div class="field full"><label for="confirm">Yeni şifre tekrar</label>
          <input id="confirm" name="confirm" type="password" required maxlength="128" autocomplete="new-password" /></div>
        <div class="form-actions"><button type="submit" class="btn btn-primary">Şifreyi kaydet <span class="arrow" aria-hidden="true">&rarr;</span></button></div>
      </form>
    </section>
    """
    return render_page("Şifre sıfırlama", body, ACTIVE, narrow=True, lang="tr")


def render_reset_done() -> str:
    body = f"""
    {page_hero("Şifre sıfırlama", "Şifren <em>değişti</em>",
               "Yeni şifrenle giriş yapabilirsin. Güvenliğin için açık olan bütün oturumların kapatıldı.",
               button("Giriş yap", "/login", "primary", arrow=True), size="compact")}
    """
    return render_page("Şifre sıfırlama", body, ACTIVE, narrow=True, lang="tr")
