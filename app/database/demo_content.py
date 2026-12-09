"""Demo content for the instructor's demo sign-ins (python -m app.cli demo-content).

Fills the five demo accounts (app/cli.py DEMO_ACCOUNTS) with things to look at: profile photos, news
posts with pictures (academic and staff), job postings (graduate), a CV, an application and saved
postings (student). It also gives most of the seeded demo users a profile photo, so the users page
does not show only initials. The pictures are drawings made for this project (app/demo_assets/),
not photos of real people.

Safe to run again: every step is skipped when its content is already there.
"""
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import text

from app.database.connection import get_engine

ASSETS = Path(__file__).resolve().parents[1] / "demo_assets"
DEMO_PHOTOS = {
    "demo.admin@example.com": "avatar_8.jpg",
    "demo.ogrenci@example.com": "avatar_2.jpg",
    "demo.mezun@example.com": "avatar_3.jpg",
    "demo.akademisyen@example.com": "avatar_5.jpg",
    "demo.personel@example.com": "avatar_6.jpg",
}
BIOS = {
    "demo.akademisyen@example.com": "Veri tabanı yönetimi ve iş analitiği derslerini veriyorum. Öğrencilerimizin "
                                    "mezunlarımızla buluşmasını önemsiyorum.",
    "demo.personel@example.com": "Kariyer Merkezi'nde staj ve iş ilanlarını, mezun buluşmalarını ve kariyer "
                                 "günlerini düzenliyorum.",
    "demo.ogrenci@example.com": "YBS 3. sınıf öğrencisiyim; veri analizi ve iş zekası alanında staj arıyorum.",
}
POSTS = [
    # (author email, days ago, title, text, picture)
    ("demo.personel@example.com", 1, "Yaz dönemi staj başvuruları açıldı",
     "Kariyer Merkezi'nin yaz dönemi staj programına başvurular başladı. Mezunlarımızın çalıştığı 20'den fazla "
     "şirket bu yıl YBS öğrencilerine staj imkânı sunuyor. Başvurular İş ilanları sayfasından, CV'nizle birlikte "
     "yapılır. Son başvuru tarihi 15 Nisan.\n\nSorularınız için Kariyer Merkezi'ne her hafta salı ve perşembe "
     "13.00–16.00 arasında uğrayabilirsiniz.", "post_internship.jpg"),
    ("demo.akademisyen@example.com", 3, "Kariyer Günleri 2026 programı belli oldu",
     "18–19 Mart'ta Beyazıt Kampüsü'nde düzenlenecek Kariyer Günleri'nde mezunlarımız kendi şirketlerini "
     "tanıtacak, öğrencilerimizle birebir görüşmeler yapacak. Program: sabah panel (\"YBS mezunu olarak ilk "
     "yıl\"), öğleden sonra şirket stantları ve CV klinikleri.\n\nKatılım ücretsizdir; mezunlarımızın da "
     "stant açmak için Kariyer Merkezi ile iletişime geçmesini rica ederiz.", "post_career_days.jpg"),
    ("demo.akademisyen@example.com", 6, "Veri Bilimi Atölyesi: kayıtlar başladı",
     "Üç hafta sürecek atölyede Python (pandas) ve SQL ile gerçek bir satış veri seti üzerinde uygulamalı "
     "analiz yapacağız. Her hafta bir mezunumuz kendi işindeki bir analizi anlatacak. Kontenjan 30 kişidir; "
     "öncelik 2. ve 3. sınıf öğrencilerindedir.", "post_data_workshop.jpg"),
    ("demo.personel@example.com", 9, "Mezun Buluşması: 10. yıl",
     "Bölümümüzün mezunlarını bir akşamda buluşturuyoruz. Mezunlarımız deneyimlerini paylaşacak, öğrencilerimiz "
     "sorularını doğrudan sorabilecek. Profilinizdeki şirket ve şehir bilgilerini güncellerseniz Mezun "
     "Haritası'nda da yerinizi alırsınız.", "post_alumni_meetup.jpg"),
    ("demo.akademisyen@example.com", 13, "YBS Hackathon: takımlar kuruluyor",
     "48 saatlik hackathon'da öğrenci takımları mezun mentorlarla birlikte bir iş problemine çözüm geliştirecek. "
     "Takımlar 3–4 kişilik olacak; tek başına başvuranları biz eşleştiriyoruz. Ödüller arasında staj "
     "görüşmesi hakkı da var.", "post_hackathon.jpg"),
]
POSTINGS = [
    # (title, type, deadline in days or None, text)
    ("Veri Analizi Stajyeri", "internship", 40,
     "Trendyol Veri Analitiği ekibinde 2 aylık yaz stajı. SQL ve Excel bilen, Python öğrenmeye istekli YBS "
     "öğrencilerini arıyoruz. Stajyerlerimiz satış ve kampanya verileri üzerinde haftalık raporlar hazırlar, "
     "dönem sonunda bir analiz sunar."),
    ("Junior Data Analyst", "full_time", 30,
     "Yeni mezun veya 1 yıla kadar deneyimli, SQL ve Power BI ile rapor geliştirebilen bir takım arkadaşı "
     "arıyoruz. İş birimleriyle birlikte KPI tanımlayıp gösterge panoları hazırlayacaksın."),
]
COVER_LETTER = ("Merhaba, YBS 3. sınıf öğrencisiyim. Turkcell'deki yaz stajımda SQL ile raporlama yaptım ve "
                "Power BI ile bir satış panosu hazırladım. Ekibinizde veri analizi deneyimimi geliştirmek "
                "isterim. CV'mi ekledim; görüşme için uygun olduğum her zaman ulaşabilirsiniz.")


def _ids(conn) -> dict[str, int]:
    rows = conn.execute(text("SELECT lower(email) AS e, id FROM users WHERE lower(email) LIKE 'demo.%@example.com'"))
    return {e: i for e, i in rows}


def _picture(name: str) -> bytes:
    return (ASSETS / name).read_bytes()


def fill() -> list[str]:
    """Adds what is missing and returns a line per step for the command's output."""
    done: list[str] = []
    with get_engine().begin() as conn:
        ids = _ids(conn)
        if not ids:
            return ["No demo accounts: run `python -m app.cli create-demo-accounts` first."]

        # 1. Photos and short bios of the demo accounts.
        n = 0
        for email, picture in DEMO_PHOTOS.items():
            if email in ids:
                n += conn.execute(text(
                    "UPDATE users SET photo = :p, photo_type = 'image/jpeg', photo_updated_at = CURRENT_TIMESTAMP "
                    "WHERE id = :id AND photo IS NULL"), {"p": _picture(picture), "id": ids[email]}).rowcount
        for email, bio in BIOS.items():
            if email in ids:
                conn.execute(text("UPDATE users SET bio = :b WHERE id = :id AND bio IS NULL"), {"b": bio, "id": ids[email]})
        done.append(f"demo account photos: {n} set")

        # 2. Most of the other people get a drawn photo too (one in three keeps the initials).
        others = conn.execute(text(
            "SELECT id FROM users WHERE photo IS NULL AND status = 'active' AND role IN ('student', 'alumni', 'academic') "
            "AND lower(email) NOT LIKE 'demo.%@example.com' ORDER BY id")).scalars().all()
        n = 0
        for user_id in others:
            if user_id % 3:
                conn.execute(text(
                    "UPDATE users SET photo = :p, photo_type = 'image/jpeg', photo_updated_at = CURRENT_TIMESTAMP "
                    "WHERE id = :id"), {"p": _picture(f"avatar_{user_id % 8 + 1}.jpg"), "id": user_id})
                n += 1
        done.append(f"other people's photos: {n} set")

        # 3. News posts with pictures by the academic and the staff member.
        authors = [ids[e] for e in ("demo.akademisyen@example.com", "demo.personel@example.com") if e in ids]
        has_posts = authors and conn.execute(
            text("SELECT 1 FROM announcements WHERE author_id = ANY(:a)"), {"a": authors}).first()
        if authors and not has_posts:
            now = datetime.now()
            for email, days, title, body, picture in POSTS:
                if email in ids:
                    when = now - timedelta(days=days, hours=days * 3 % 7)
                    conn.execute(text(
                        "INSERT INTO announcements (title, content, author_id, image, image_type, created_at, updated_at) "
                        "VALUES (:t, :c, :a, :i, 'image/jpeg', :w, :w)"),
                        {"t": title, "c": body, "a": ids[email], "i": _picture(picture), "w": when})
            done.append(f"news posts: {len(POSTS)} added")
        else:
            done.append("news posts: already there")

        # 4. The graduate's job postings.
        grad = ids.get("demo.mezun@example.com")
        posting_ids: list[int] = []
        if grad:
            posting_ids = conn.execute(text("SELECT id FROM job_postings WHERE posted_by_user_id = :g ORDER BY id"),
                                       {"g": grad}).scalars().all()
            if not posting_ids:
                for title, kind, days, body in POSTINGS:
                    posting_ids.append(conn.execute(text(
                        "INSERT INTO job_postings (title, company, city, employment_type, description, deadline, "
                        "is_active, posted_by_user_id) VALUES (:t, 'Trendyol', 'İstanbul', :k, :d, :dl, true, :g) "
                        "RETURNING id"),
                        {"t": title, "k": kind, "d": body, "dl": date.today() + timedelta(days=days), "g": grad}).scalar_one())
                done.append(f"graduate's job postings: {len(POSTINGS)} added")
            else:
                done.append("graduate's job postings: already there")

        # 5. The student's CV, an application to the internship and two saved postings.
        student = ids.get("demo.ogrenci@example.com")
        if student:
            cv_id = conn.execute(text("SELECT id FROM cv_files WHERE user_id = :s AND replaced_at IS NULL"),
                                 {"s": student}).scalar()
            if cv_id is None:
                pdf = _picture("demo_student_cv.pdf")
                cv_id = conn.execute(text(
                    "INSERT INTO cv_files (user_id, original_name, stored_name, size_bytes, content) "
                    "VALUES (:s, 'demo-ogrenci-cv.pdf', :n, :b, :c) RETURNING id"),
                    {"s": student, "n": f"demo-{student}-cv.pdf", "b": len(pdf), "c": pdf}).scalar_one()
                done.append("student's CV: added")
            if posting_ids and not conn.execute(text("SELECT 1 FROM applications WHERE user_id = :s"), {"s": student}).first():
                conn.execute(text(
                    "INSERT INTO applications (user_id, job_posting_id, status, cover_letter, cv_file_id) "
                    "VALUES (:s, :p, 'submitted', :c, :cv)"),
                    {"s": student, "p": posting_ids[0], "c": COVER_LETTER, "cv": cv_id})
                done.append("student's application: added")
            saved = list(posting_ids[1:2]) + conn.execute(text(
                "SELECT id FROM job_postings WHERE is_active AND posted_by_user_id IS DISTINCT FROM :g "
                "AND employment_type = 'internship' ORDER BY id LIMIT 1"), {"g": grad}).scalars().all()
            for posting in saved:
                conn.execute(text("INSERT INTO saved_postings (user_id, job_posting_id) VALUES (:s, :p) "
                                  "ON CONFLICT DO NOTHING"), {"s": student, "p": posting})
            done.append(f"student's saved postings: {len(saved)}")
    return done


# --------------------------------------------------------------------------- tidy the seeded filler text
# The seeder (app/database/seed.py) writes Faker's English filler ("Success process red knowledge...").
# On the live site that text is replaced by realistic Turkish posts and posting descriptions. Only rows
# whose text is still Faker's filler (every word from its list) are touched.
SEEDED_POSTS = [
    ("Bahar dönemi ders kayıtları hakkında", "Bahar dönemi ders kayıtları 3–7 Şubat tarihleri arasında yapılacaktır. "
     "Danışman onayı gereken öğrencilerimizin kayıt haftası içinde danışmanlarıyla görüşmesi gerekmektedir."),
    ("Mezunlarımızdan yeni bir başarı", "2018 mezunumuz, çalıştığı şirkette veri analitiği ekibinin yöneticisi oldu. "
     "Deneyimlerini önümüzdeki ay öğrencilerimizle bir söyleşide paylaşacak."),
    ("CV hazırlama atölyesi", "Kariyer Merkezi'nin CV hazırlama atölyesi bu cuma 14.00'te B-204'te. Kendi CV'nizi "
     "getirirseniz birebir geri bildirim alabilirsiniz."),
    ("Kütüphane çalışma saatleri uzatıldı", "Final haftası boyunca merkez kütüphane 08.00–24.00 arasında açık "
     "olacaktır. Grup çalışma odaları için rezervasyon gereklidir."),
    ("Erasmus+ başvuruları başladı", "2026–2027 Erasmus+ öğrenim hareketliliği başvuruları açıldı. Dil sınavı ve "
     "başvuru takvimi fakülte web sayfasında yayımlanmıştır."),
    ("SAP ve ERP sertifika programı", "Mezunlarımızın da katılabileceği 6 haftalık ERP sertifika programına "
     "kayıtlar devam ediyor. Program hafta sonları çevrim içi yürütülecek."),
    ("Bitirme projesi sunum takvimi", "Bitirme projesi sunumları 2–6 Haziran tarihleri arasında yapılacaktır. "
     "Sunum sıraları danışmanlar tarafından ilan edilecektir."),
    ("Sektör söyleşisi: Bankacılıkta dijital dönüşüm", "Bankacılık sektöründe çalışan mezunlarımız dijital "
     "dönüşüm projelerini anlatacak. Söyleşi çarşamba 15.00'te konferans salonunda."),
    ("Burs başvuruları için son gün yaklaşıyor", "Vakıf burslarına başvurular bu ayın son günü sona eriyor. "
     "Gerekli belgeleri Öğrenci İşleri'ne teslim etmeyi unutmayın."),
    ("Mezun mentorluk programı", "Mezunlarımızla birebir eşleştiğiniz mentorluk programının yeni dönemi başlıyor. "
     "Mentor olmak isteyen mezunlarımız profillerini güncelleyerek bize ulaşabilir."),
    ("Fakülte kariyer bülteni yayımlandı", "Bu ayın kariyer bülteninde açık staj ilanları, yaklaşan etkinlikler "
     "ve mezun röportajları yer alıyor. Bülten e-posta adreslerinize gönderildi."),
    ("Veri tabanı dersi için ek uygulama saatleri", "Final öncesinde SQL alıştırmaları için laboratuvarda ek "
     "uygulama saatleri açıldı: salı ve perşembe 16.00–18.00."),
]
COMPANIES = ["Trendyol", "Getir", "Turkcell", "Garanti BBVA", "Aselsan", "Koç Holding", "SAP Türkiye", "Microsoft Türkiye",
             "Accenture", "Deloitte", "Hepsiburada", "Arçelik", "Türk Telekom", "Yapı Kredi", "Akbank", "Logo Yazılım"]
CITY_TR = {"Istanbul": "İstanbul", "Izmir": "İzmir", "Remote": "Uzaktan"}
POSTING_TEXT = {
    "Junior Data Analyst": "SQL ve Excel ile raporlama yapabilen, Python ya da Power BI öğrenmeye istekli bir veri analisti arıyoruz. İş birimlerinin sorularına veriyle yanıt verecek, haftalık KPI raporlarını hazırlayacaksın.",
    "Business Intelligence Specialist": "Kurumsal raporlama altyapımızı geliştirecek, Power BI / Tableau ile gösterge panoları tasarlayacak ve veri ambarı ekibiyle birlikte çalışacak bir iş zekası uzmanı arıyoruz.",
    "Backend Developer": "Python (FastAPI veya Django) ya da Java ile REST servisleri geliştirecek, PostgreSQL ile çalışacak bir backend geliştirici arıyoruz. Git ve temel Docker bilgisi beklenir.",
    "IT Project Coordinator": "Yazılım projelerinin planını takip edecek, iş birimleri ile yazılım ekibi arasında köprü olacak bir proje koordinatörü arıyoruz. Agile/Scrum deneyimi artıdır.",
    "ERP Consultant": "SAP veya Logo ERP projelerinde süreç analizi, kullanıcı eğitimi ve test süreçlerinde görev alacak bir ERP danışmanı arıyoruz. YBS mezunları önceliklidir.",
    "Systems Analyst": "İş gereksinimlerini analiz edip teknik dokümana dönüştürecek, UML ve veri modelleme bilen bir sistem analisti arıyoruz.",
    "Digital Marketing Assistant": "Dijital kampanyaların performansını Google Analytics ve reklam panelleri üzerinden takip edecek, raporlayacak bir dijital pazarlama asistanı arıyoruz.",
    "Software Test Engineer": "Web uygulamalarımızın manuel ve otomatik testlerini yazacak, hata kayıtlarını takip edecek bir test mühendisi arıyoruz. Selenium veya Playwright bilgisi artıdır.",
}


_FAKER_WORDS: set[str] = set()


def _faker_text(value: str | None) -> bool:
    """True when every word of the text comes from Faker's English filler list (what the seeder writes).
    Anything a person typed, in Turkish or with a single other word, is never matched."""
    if not _FAKER_WORDS:
        from faker.providers.lorem.en_US import Provider

        _FAKER_WORDS.update(Provider.word_list)
    if not value or re.search(r"[^A-Za-z .,'\n-]", value):
        return False
    words = re.findall(r"[a-z]+", value.lower())
    return bool(words) and all(w in _FAKER_WORDS for w in words)


def tidy_seeded() -> list[str]:
    """Replaces the seeder's Faker filler with realistic Turkish text: announcements whose title and text
    are pure filler (whoever is shown as the author) get a Turkish post and move back 10-30 days, so the
    news posts with pictures come first; seeded job postings get a description that fits their title.
    A row is touched only while its text is still filler, so a second run changes nothing."""
    with get_engine().begin() as conn:
        posts = conn.execute(text("SELECT id, title, content FROM announcements ORDER BY id")).all()
        n = 0
        ours = set(SEEDED_POSTS)
        for post_id, title, body in posts:
            back = datetime.now() - timedelta(days=10 + (post_id * 7) % 21, hours=post_id % 9)
            if _faker_text(title) and _faker_text(body):
                new_title, new_body = SEEDED_POSTS[post_id % len(SEEDED_POSTS)]
                conn.execute(text(
                    "UPDATE announcements SET title = :t, content = :c, created_at = :at WHERE id = :id"),
                    {"t": new_title, "c": new_body, "id": post_id, "at": back})
                n += 1
            elif (title, body) in ours:
                # Replaced by an earlier version of this step that kept the seed date: move it back once.
                conn.execute(text(
                    "UPDATE announcements SET created_at = :at WHERE id = :id "
                    "AND created_at > CURRENT_TIMESTAMP - INTERVAL '9 days'"), {"id": post_id, "at": back})
        postings = conn.execute(text("SELECT id, title, company, city, description FROM job_postings ORDER BY id")).all()
        m = 0
        for posting_id, title, company, city, body in postings:
            if title in POSTING_TEXT and (body is None or _faker_text(body)) and _ascii(company):
                conn.execute(text(
                    "UPDATE job_postings SET company = :co, city = :ci, description = :d WHERE id = :id"),
                    {"co": COMPANIES[posting_id % len(COMPANIES)], "ci": CITY_TR.get(city, city),
                     "d": POSTING_TEXT[title], "id": posting_id})
                m += 1
    return [f"seeded filler text replaced: {n} posts, {m} job postings"]


def _ascii(value: str | None) -> bool:
    return not value or all(ord(c) < 128 for c in value)
