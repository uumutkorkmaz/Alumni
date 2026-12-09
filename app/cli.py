"""Command line tasks.

Admins cannot register (ddd.md 4.1.2), so the first one is made here:

    docker compose exec api python -m app.cli create-admin --name "Ad Soyad" --email admin@istanbul.edu.tr

Users that existed before registration have no password; an admin gives them one (ddd.md 4.1.3):

    docker compose exec api python -m app.cli set-password --email someone@example.com

The password is asked twice without showing it; for scripts, set ADMIN_PASSWORD (create-admin) or
NEW_PASSWORD (set-password) in the environment of that one command instead.

On the server the first admin comes from the environment instead (start.sh runs it on every start):

    ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_NAME  ->  python -m app.cli ensure-admin

It creates the admin only if no account has that email; an existing account is never changed.
"""
import argparse
import getpass
import os
import sys

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database.connection import get_engine
from app.models.registration import EMAIL_RE
from app.security import hash_password


def _ask_password(env_name: str) -> str | None:
    """The new password: from the environment of this one command, or typed twice (not shown)."""
    password = os.environ.get(env_name)
    if password is None:
        password = getpass.getpass("Password (at least 8 characters, a letter and a digit): ")
        if getpass.getpass("Password again: ") != password:
            print("The passwords do not match.", file=sys.stderr)
            return None
    if len(password) < 8 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        print("The password needs at least 8 characters, with a letter and a digit.", file=sys.stderr)
        return None
    return password


def create_admin(name: str, email: str, department: str) -> int:
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        print("Not a valid email address.", file=sys.stderr)
        return 2
    password = _ask_password("ADMIN_PASSWORD")
    if password is None:
        return 2
    try:
        with get_engine().begin() as conn:
            new_id = conn.execute(
                text(
                    "INSERT INTO users (name, email, role, status, department, password_hash) "
                    "VALUES (:name, :email, 'admin', 'active', :department, :hash) RETURNING id"
                ),
                {"name": name.strip(), "email": email, "department": department, "hash": hash_password(password)},
            ).scalar_one()
    except IntegrityError:
        print("An account with this email already exists.", file=sys.stderr)
        return 1
    print(f"Admin account #{new_id} created for {email}.")
    return 0


def ensure_admin() -> int:
    """The admin from ADMIN_EMAIL / ADMIN_PASSWORD / ADMIN_NAME, once. Never stops the start: a problem
    is printed and the site starts anyway (the admin can still be made with create-admin)."""
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    if not email:
        print("ensure-admin: ADMIN_EMAIL is not set, nothing to do.")
        return 0
    with get_engine().connect() as conn:
        exists = conn.execute(text("SELECT 1 FROM users WHERE lower(email) = :e"), {"e": email}).first()
    if exists:
        print("ensure-admin: the admin account already exists, left as it is.")
        return 0
    if not os.environ.get("ADMIN_PASSWORD"):
        print("ensure-admin: ADMIN_PASSWORD is not set, no admin created.")
        return 0
    code = create_admin(os.environ.get("ADMIN_NAME", "").strip() or "Administrator", email, "System administration")
    if code:
        print("ensure-admin: no admin created (see the reason above).")
    return 0


DEMO_ACCOUNTS = [
    # (email, name, role, extra columns): one sign-in per role for the instructor; example.com never receives mail.
    ("demo.admin@example.com", "Demo Admin", "admin", {"department": "System administration"}),
    ("demo.ogrenci@example.com", "Demo Öğrenci", "student",
     {"department": "Yönetim Bilişim Sistemleri", "graduation_year": 2027, "city": "İstanbul"}),
    ("demo.mezun@example.com", "Demo Mezun", "alumni",
     {"department": "Yönetim Bilişim Sistemleri", "graduation_year": 2021, "city": "İstanbul",
      "job_title": "Data Analyst", "company": "Trendyol",
      "bio": "Veri analizi ve iş zekası üzerine çalışıyorum; öğrencilere staj ve kariyer konusunda destek oluyorum."}),
    ("demo.akademisyen@example.com", "Demo Akademisyen", "academic",
     {"department": "Yönetim Bilişim Sistemleri", "title": "Dr. Öğr. Üyesi"}),
    ("demo.personel@example.com", "Demo Personel", "staff",
     {"department": "Kariyer Merkezi", "position": "Kariyer Danışmanı"}),
]
DEMO_PROFILE = {
    "demo.mezun@example.com": {
        "experiences": [("Data Analyst", "Trendyol", "İstanbul", "2023-03-01", None,
                         "SQL ve Python ile satış verisi analizi, Power BI raporları."),
                        ("Business Analyst", "Accenture", "İstanbul", "2021-07-01", "2023-02-01",
                         "ERP projelerinde gereksinim analizi ve test.")],
        "educations": [("İstanbul Üniversitesi", "Lisans", "Yönetim Bilişim Sistemleri", 2017, 2021)],
    },
    "demo.ogrenci@example.com": {
        "experiences": [("Stajyer (Yaz Stajı)", "Turkcell", "İstanbul", "2025-07-01", "2025-08-31",
                         "Veri ekibinde raporlama ve SQL sorguları.")],
        "educations": [("İstanbul Üniversitesi", "Lisans", "Yönetim Bilişim Sistemleri", 2023, None)],
    },
}


def create_demo_accounts() -> int:
    """One active, verified account per role: the admin with DEMO_ADMIN_PASSWORD, the others with
    DEMO_PASSWORD (each asked if not set). Running it again sets the passwords again and adds nothing twice."""
    print("Password for the student, graduate, academic and staff demo accounts:")
    password = _ask_password("DEMO_PASSWORD")
    if password is None:
        return 2
    print("Password for the demo admin (a stronger one):")
    admin_password = _ask_password("DEMO_ADMIN_PASSWORD")
    if admin_password is None:
        return 2
    if admin_password == password:
        print("The admin needs a different password than the other demo accounts.", file=sys.stderr)
        return 2
    hashes = {"admin": hash_password(admin_password), "other": hash_password(password)}
    with get_engine().begin() as conn:
        for email, name, role, extra in DEMO_ACCOUNTS:
            hashed = hashes["admin" if role == "admin" else "other"]
            cols = {"name": name, "email": email, "role": role, "status": "active", "password_hash": hashed, **extra}
            user_id = conn.execute(text("SELECT id FROM users WHERE lower(email) = :e"), {"e": email}).scalar()
            if user_id is None:
                names = ", ".join(cols) + ", email_verified_at"
                values = ", ".join(f":{k}" for k in cols) + ", CURRENT_TIMESTAMP"
                user_id = conn.execute(text(f"INSERT INTO users ({names}) VALUES ({values}) RETURNING id"), cols).scalar_one()
                state = "created"
            else:
                conn.execute(text("UPDATE users SET password_hash = :h, status = 'active', "
                                  "email_verified_at = COALESCE(email_verified_at, CURRENT_TIMESTAMP) WHERE id = :id"),
                             {"h": hashed, "id": user_id})
                state = "password set again"
            profile = DEMO_PROFILE.get(email, {})
            if profile and not conn.execute(text("SELECT 1 FROM experiences WHERE user_id = :id"), {"id": user_id}).first():
                for title, company, city, start, end, desc in profile["experiences"]:
                    conn.execute(text("INSERT INTO experiences (user_id, title, company, city, start_date, end_date, description) "
                                      "VALUES (:u, :t, :c, :city, :s, :e, :d)"),
                                 {"u": user_id, "t": title, "c": company, "city": city, "s": start, "e": end, "d": desc})
                for school, degree, field, start_year, end_year in profile["educations"]:
                    conn.execute(text("INSERT INTO educations (user_id, school, degree, field, start_year, end_year) "
                                      "VALUES (:u, :s, :d, :f, :a, :b)"),
                                 {"u": user_id, "s": school, "d": degree, "f": field, "a": start_year, "b": end_year})
            print(f"  {role:9} {email}  ({state})")
    print("Demo accounts are ready: the admin with DEMO_ADMIN_PASSWORD, the others with DEMO_PASSWORD.")
    return 0


def set_password(email: str) -> int:
    email = email.strip().lower()
    password = _ask_password("NEW_PASSWORD")
    if password is None:
        return 2
    with get_engine().begin() as conn:
        row = conn.execute(
            text("UPDATE users SET password_hash = :hash, updated_at = CURRENT_TIMESTAMP "
                 "WHERE lower(email) = :email RETURNING id, status"),
            {"hash": hash_password(password), "email": email},
        ).first()
        if row is not None:
            # A new password ends the sessions opened with the old one.
            conn.execute(text("DELETE FROM sessions WHERE user_id = :id"), {"id": row[0]})
    if row is None:
        print("No account with this email.", file=sys.stderr)
        return 1
    note = "" if row[1] == "active" else f" (the account is {row[1]}, so it cannot sign in yet)"
    print(f"Password set for account #{row[0]}{note}.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Alumni Tracking command line tasks.")
    sub = parser.add_subparsers(dest="command", required=True)
    admin = sub.add_parser("create-admin", help="create an admin account (admins cannot register)")
    admin.add_argument("--name", required=True)
    admin.add_argument("--email", required=True)
    admin.add_argument("--department", default="System administration")
    sub.add_parser("create-demo-accounts", help="one demo sign-in per role (DEMO_PASSWORD, DEMO_ADMIN_PASSWORD or asked)")
    sub.add_parser("demo-content", help="fill the demo accounts: photos, news posts with pictures, postings, CV, application")
    sub.add_parser("ensure-admin", help="create the admin from ADMIN_EMAIL/ADMIN_PASSWORD/ADMIN_NAME if missing (start.sh)")
    password = sub.add_parser("set-password", help="give an existing account a (new) password")
    password.add_argument("--email", required=True)
    sub.add_parser("purge-rejected", help="delete rejected accounts older than 30 days (also runs on its own)")
    sub.add_parser("geocode", help="locate every place on the map now with OpenStreetMap (one a second)")
    sub.add_parser("demo-careers", help="give the seeded demo graduates a city, company and job title, for the map")
    test_mail = sub.add_parser("send-test-mail", help="send one test email with the MAIL_* settings")
    test_mail.add_argument("--to", required=True)
    args = parser.parse_args()
    if args.command == "geocode":
        from app.models import geo
        from app.services import geocoding

        names = geo.map_data()["pending_names"]
        print(f"{len(names)} place(s) to locate.")
        for name in names:
            print(f"  {name}: {geocoding.locate_now(name)}")
        return 0
    if args.command == "demo-careers":
        from app.database.seed import demo_careers

        print(f"{demo_careers()} demo graduate(s) got a city, company and job title.")
        return 0
    if args.command == "send-test-mail":
        from app.services import mailer, notifications

        if not mailer.enabled():
            print("MAIL_HOST is empty: set the MAIL_* settings in .env first.")
            return 1
        ok = mailer.send_and_wait(notifications.test_mail(args.to))
        print("Sent." if ok else "Not sent: see the reason above (and logs/mail.log).")
        return 0 if ok else 1
    if args.command == "purge-rejected":
        from app.models.registration import purge_rejected

        print(f"Deleted {purge_rejected()} rejected account(s) older than 30 days.")
        return 0
    if args.command == "create-demo-accounts":
        return create_demo_accounts()
    if args.command == "demo-content":
        from app.database.demo_content import fill, tidy_seeded

        for line in fill() + tidy_seeded():
            print(f"  {line}")
        return 0
    if args.command == "ensure-admin":
        return ensure_admin()
    if args.command == "create-admin":
        return create_admin(args.name, args.email, args.department)
    if args.command == "set-password":
        return set_password(args.email)
    return 1


if __name__ == "__main__":
    sys.exit(main())
