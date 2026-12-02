import argparse

from faker import Faker
from sqlalchemy import text

from app.database.connection import get_engine
from app.database.factories import AnnouncementFactory, JobPostingFactory, UserFactory, staff_accounts

INSERT_USER = text(
    "INSERT INTO users (name, email, role, graduation_year, department) "
    "VALUES (:name, :email, :role, :graduation_year, :department) ON CONFLICT (email) DO NOTHING"
)
INSERT_ANNOUNCEMENT = text(
    "INSERT INTO announcements (title, content, author_id) VALUES (:title, :content, :author_id)"
)
INSERT_JOB_POSTING = text(
    "INSERT INTO job_postings (title, company, city, employment_type, description, "
    "application_url, deadline, is_active, posted_by_user_id) "
    "VALUES (:title, :company, :city, :employment_type, :description, "
    ":application_url, :deadline, :is_active, :posted_by_user_id)"
)


def seed(users: int, announcements: int, job_postings: int, fresh: bool, seed_value: int | None) -> None:
    fake = Faker("en_US")
    if seed_value is not None:
        Faker.seed(seed_value)

    engine = get_engine()
    with engine.begin() as conn:
        if fresh:
            # One statement: PostgreSQL refuses to truncate a table that others point to unless
            # those tables are truncated in the same command. This also empties applications.
            conn.execute(text("TRUNCATE users, announcements, job_postings, applications RESTART IDENTITY"))
            print("Cleared users, announcements, job_postings and applications.")

        # The offices that publish announcements always exist (skipped if they are already there).
        conn.execute(INSERT_USER, staff_accounts())
        if users:
            conn.execute(INSERT_USER, UserFactory(fake).make_many(users))
        if announcements:
            # Only academic, staff and admin accounts publish (ddd.md 4.1.1).
            author_ids = list(conn.execute(
                text("SELECT id FROM users WHERE role IN ('academic', 'staff', 'admin') ORDER BY id")
            ).scalars())
            conn.execute(INSERT_ANNOUNCEMENT, AnnouncementFactory(fake, author_ids).make_many(announcements))
        if job_postings:
            # Job postings point to users, so users must exist first; students do not post.
            user_ids = list(conn.execute(
                text("SELECT id FROM users WHERE role <> 'student' ORDER BY id")
            ).scalars())
            conn.execute(INSERT_JOB_POSTING, JobPostingFactory(fake, user_ids).make_many(job_postings))

        totals = {
            table: conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
            for table in ("users", "announcements", "job_postings", "applications")
        }

    print(f"Inserted {users} users, {announcements} announcements and {job_postings} job postings.")
    print("Table totals now: " + ", ".join(f"{table}={count}" for table, count in totals.items()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fill the database with fake data.")
    parser.add_argument("--users", type=int, default=20, help="number of users to create")
    parser.add_argument("--announcements", type=int, default=10, help="number of announcements to create")
    parser.add_argument("--job-postings", type=int, default=15, help="number of job postings to create")
    parser.add_argument("--fresh", action="store_true", help="empty all tables first (resets ids)")
    parser.add_argument("--seed", type=int, default=None, help="fixed random seed for repeatable data")
    args = parser.parse_args()
    seed(args.users, args.announcements, args.job_postings, args.fresh, args.seed)


# --------------------------------------------------------------------------- demo careers (for the map, ddd.md 4.1.10)
DEMO_CITIES = ["İstanbul"] * 6 + ["Ankara", "Ankara", "İzmir", "Bursa", "Kocaeli", "Antalya",
                                  "Berlin", "Amsterdam", "Londra", "Münih", "Dubai"]
DEMO_COMPANIES = ["Trendyol", "Getir", "Turkcell", "Garanti BBVA", "Aselsan", "Koç Holding", "SAP", "Microsoft",
                  "Accenture", "Deloitte", "Hepsiburada", "Arçelik", "Türk Telekom", "Peak Games"]
DEMO_TITLES = ["Data Analyst", "Software Engineer", "Business Analyst", "ERP Consultant", "Product Manager",
               "Data Engineer", "IT Project Manager", "Business Intelligence Developer", "UX Researcher"]


def demo_careers() -> int:
    """Give the made-up seed graduates (example.com, example.net, example.org addresses) a city, company and
    job title when they have none, so the map has something to show. Real accounts are never touched."""
    import random

    from sqlalchemy import text

    from app.database.connection import get_engine

    with get_engine().begin() as conn:
        rows = conn.execute(text(
            "SELECT id FROM users WHERE role = 'alumni' AND NULLIF(TRIM(city), '') IS NULL "
            "AND (email LIKE '%@example.com' OR email LIKE '%@example.net' OR email LIKE '%@example.org') "
            "AND email NOT LIKE 'test.%' ORDER BY id"
        )).scalars().all()
        for user_id in rows:
            pick = random.Random(user_id)  # the same choice for the same person every time
            conn.execute(
                text("UPDATE users SET city = :c, company = :co, job_title = :t, updated_at = CURRENT_TIMESTAMP WHERE id = :id"),
                {"c": pick.choice(DEMO_CITIES), "co": pick.choice(DEMO_COMPANIES), "t": pick.choice(DEMO_TITLES), "id": user_id},
            )
    return len(rows)
