<p align="center"><img src="app/static/favicon.svg" width="88" alt="İz logo: a gold point with two open rings around it" /></p>

# İz · Alumni Tracking System

> *Bıraktığın iz, açtığın yol.* · *The trace you leave, the path you open.*

**Live site:** https://alumni-tracking-679i.onrender.com (free hosting: after 15 minutes without visitors the first page takes about a minute to wake up; see [Deployment](#deployment-render--neon)).

A backend system to track Management Information Systems (MIS) graduates, built for the Web Programming (YBSB3001) course. Graduates (users), announcements, job postings and applications are managed through HTML pages and a JSON API, stored in PostgreSQL, and the whole system starts with one command: `docker compose up`.

## Tech Stack

- **Backend:** FastAPI (Python), SQLAlchemy ORM, Alembic migrations
- **Database:** PostgreSQL 16
- **Containerization:** Docker & Docker Compose

## Contents

- [Running the Project](#running-the-project)
- [Environment Variables](#environment-variables)
- [Database, Migrations and Seeding](#database-migrations-and-seeding)
- [Pages and API Endpoints](#pages-and-api-endpoints)
- [Authentication and authorization](#authentication-and-authorization) (registration and approval, sign in and out, sessions, roles, how a request is checked)
- [Middleware: the request pipeline](#middleware-the-request-pipeline) (logger, 404 guardian, generic 404 page, 5xx guardian, error log, auth)
- [Admin panel](#admin-panel) (accounts and roles, registrations, content, sessions, audit log; the temporary test logins)
- [My account](#my-account) (each person's own pages under `/me`)
- [Languages](#languages) (TR | EN)
- [Architecture: layers](#architecture-layers) (middleware, controllers, models, database, services, views; one request step by step)
- [Outbound services: Mailing](#outbound-services-mailing) (which emails, email verification, Mailtrap settings)
- [Outbound services: Maps (OpenStreetMap)](#outbound-services-maps-openstreetmap) (the map of graduates and postings, geocoding)
- [Outbound services: AI assistant](#outbound-services-ai-assistant) (the career assistant at the bottom right, CV match, drafts, translation, summaries; Groq free tier)
- [Deployment (Render + Neon)](#deployment-render--neon) (free hosting, `render.yaml`, the first admin)
- [Project Architecture (MVC)](#project-architecture-mvc)
- [Troubleshooting](#troubleshooting)
- [Progress](#progress)
- **[Data Design Documentation (ddd.md)](ddd.md):** tables, columns, constraints, relationships, validation rules and migrations.
- **[Brand Guide (brand.md)](brand.md):** the site's identity under Istanbul University: palette taken from the university's own colours (İÜ green, gold, navy), logo, typography, components, contrast rules and tone of voice.
- **[Design System (DESIGN.md)](DESIGN.md):** the brand turned into a design system for people and AI agents, in the [awesome-design-md](https://github.com/VoltAgent/awesome-design-md) / Google Stitch format: design tokens, component recipes, the motion and animation system, responsive rules and ready-to-use prompts.

> **Rule:** Every change to the database (new table, new/renamed/removed column, type, constraint, index or relationship) must be documented in [ddd.md](ddd.md) in the same commit. `ddd.md` is the single source of truth for the data design, and tables change only through migrations.

## Running the Project

1. Clone the repository:
   ```bash
   git clone https://github.com/uumutkorkmaz/alumni.git
   cd alumni
   ```
2. Create your environment file from the template, then open `.env` and set your own values (see [Environment Variables](#environment-variables)):
   ```bash
   cp .env.example .env
   ```
3. Start the system (add `--build` the first time, and whenever `Dockerfile` or `requirements.txt` changes):
   ```bash
   docker compose up --build
   ```
4. Create the database tables (run the migrations):
   ```bash
   docker compose exec api alembic upgrade head
   ```
5. Optionally fill the tables with test data:
   ```bash
   docker compose exec api python -m app.database.seed --fresh
   ```
6. Open:
   - the site: `http://localhost:8000`
   - the API documentation (Swagger UI): `http://localhost:8000/api/swagger` (redirects to the auto-generated `/docs` page, which follows every new endpoint by itself)

If a step fails, see [Troubleshooting](#troubleshooting).

## Environment Variables

Configuration and secrets (database user, password, ports) are not hard-coded in `docker-compose.yml`. They are read from a `.env` file, which Docker Compose loads automatically.

| File | In git? | Purpose |
| --- | --- | --- |
| `.env` | No (listed in `.gitignore`) | Your real values, including the password. Stays on your machine. |
| `.env.example` | Yes | Template with placeholder values. Copy it to `.env` and fill it in. |

| Variable | Used by | Description |
| --- | --- | --- |
| `POSTGRES_USER` | `db` | Database user created on first start. |
| `POSTGRES_PASSWORD` | `db` | Password of that user. |
| `POSTGRES_DB` | `db` | Name of the database. |
| `POSTGRES_PORT` | `db` | Host port mapped to PostgreSQL (default `5432`). Only tools on your computer (DBeaver, psql) use it; change it if another program already uses 5432. |
| `API_PORT` | `api` | Host port mapped to the FastAPI app (default `8000`). |
| `DATABASE_URL` | `api` | Connection string: `postgresql://USER:PASSWORD@db:5432/DB_NAME`. Keep it consistent with the three `POSTGRES_*` values above. It always uses `db:5432` (inside Docker), whatever `POSTGRES_PORT` is. |
| `TZ` | `api` | Time zone of the app container, used by the request log (default `Europe/Istanbul`). |
| `DEBUG_ROUTES` | `api` | `1` adds the test-only route `GET /api/debug/error`, which fails on purpose to show the 5xx guardian. Default `0`; keep it `0` wherever real users can reach the app. |
| `STUDENT_EMAIL_DOMAIN` | `api` | Students register with an address on this domain (default `ogr.iu.edu.tr`). |
| `STAFF_EMAIL_DOMAIN` | `api` | Academic and administrative staff register with an address on this domain (default `istanbul.edu.tr`). Graduates may use any address. |
| `SESSION_COOKIE_SECURE` | `api` | `1` sends the session cookie only over HTTPS; keep `0` on `http://localhost`. |
| `MAIL_HOST`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_FROM`, `MAIL_REDIRECT_TO` | `api` | Outbound email over SMTP (Mailtrap); empty `MAIL_HOST` = only logged. Secrets stay in `.env`. See [Outbound services: Mailing](#outbound-services-mailing). |
| `APP_BASE_URL` | `api` | Where links in emails point; default `http://localhost:8000`. |
| `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`, `AI_FALLBACK_MODEL`, `AI_BASE_URL`, `AI_DAILY_LIMIT` | `api` | The AI assistant (Groq free tier); empty `AI_API_KEY` = off. The key stays in `.env`. See [Outbound services: AI assistant](#outbound-services-ai-assistant). |

> If you add a new variable, add it to both `.env` and `.env.example`. Never commit `.env`.
> `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` only take effect when the `pgdata` volume is created for the first time. To apply new values to an existing volume, run `docker compose down -v` (this deletes the stored database data).

## Database, Migrations and Seeding

The database schema is created by [Alembic](https://alembic.sqlalchemy.org/) migrations, written from `ddd.md`. They live in `migrations/versions/`. Tables so far (migrations `0001` to `0004`): `users`, `announcements`, `job_postings` and `applications`, all described in [ddd.md](ddd.md).

| Migration | What it does |
| --- | --- |
| `0001` | Creates `users` and `announcements`. |
| `0002` | Creates `job_postings` (one user → many postings). |
| `0003` | Creates `applications` (join table: users ↔ job postings). |
| `0004` | Job posting validation rules: `title` at most 120 characters, `location` renamed to `city`, `description` optional, at least one of `description` / `application_url` ([ddd.md 4.3.1](ddd.md#431-validation-rules-for-a-job-posting)). |

| Command | Meaning |
| --- | --- |
| `docker compose exec api alembic upgrade head` | Create/update the tables to the latest version. |
| `docker compose exec api alembic current` | Show the current database version. |
| `docker compose exec api alembic downgrade base` | Undo all migrations (drops the tables and their data). |

### Factories and Seeding

Factories (`app/database/factories.py`) generate realistic fake users, announcements and job postings with Faker. The seeder (`app/database/seed.py`) inserts them into the database, so you can fill the tables with test data in one command.

| Command | Meaning |
| --- | --- |
| `docker compose exec api python -m app.database.seed` | Add 20 users, 10 announcements and 15 job postings. |
| `docker compose exec api python -m app.database.seed --users 50 --announcements 5 --job-postings 30` | Choose the counts (`0` skips a table). |
| `docker compose exec api python -m app.database.seed --fresh` | Empty all tables (including `applications`) and reset ids first, then seed. |
| `docker compose exec api python -m app.database.seed --seed 7` | Same fake data on every run (use with `--fresh`). |

Seeded job postings belong to existing users (or to nobody, for department postings), so they also show up under `GET /api/users/{id}/job-postings`. Each one has a description, an application URL or both, never neither.

Look inside the database:
```bash
docker compose exec db psql -U alumni -d alumni -c "\dt"
docker compose exec db psql -U alumni -d alumni -c "SELECT id, name, email FROM users LIMIT 5;"
docker compose exec db psql -U alumni -d alumni -c "SELECT id, title, company, city, posted_by_user_id FROM job_postings LIMIT 5;"
```

## Pages and API Endpoints

The app is connected to PostgreSQL. The pages and the JSON API of each resource use the same table, so a record created through one is visible through the other, and records survive `docker compose down` / `up`.

### General

| Method | Path | Description |
| --- | --- | --- |
| GET | `/` | Home page: a scroll film on desktops (the walk from Beyazıt Square through the main gate to the Rectorate plays as you scroll; a still picture on phones) carrying what the system does, live counters (graduates, job postings and how many are open, applications, announcements), the newest open job postings, the latest announcements and "how it works" in three steps; still opens when the database is down (counters show a dash, the lists show a note) |
| GET | `/about` | About page |
| GET | `/login` | Login (Turkish, public): email, password, "remember me"; `?next=` brings you back to the page you wanted |
| POST | `/login` | Signs in and sets the session cookie, or shows the form again with the reason |
| POST | `/logout` | Signs out (the navbar's button) |
| GET | `/register` | Registration (Turkish, public): role cards (student, graduate, academic, staff), the fields of the chosen role, password, document upload, consent ([ddd.md 4.1.2](ddd.md#412-registration)) |
| POST | `/register` | Creates a pending account and its document, or shows the form again with a message under each wrong field |
| GET | `/register/done` | "Your application was received" |
| GET | `/admin` | Admin panel: overview (admins only, [Admin panel](#admin-panel)); also `/admin/users`, `/admin/content`, `/admin/sessions`, `/admin/audit` |
| GET | `/admin/registrations` | Review queue: pending accounts with their document; Approve, or Reject with a reason; the recently rejected below (admins only) |
| GET | `/admin/registrations/{user_id}/document` | Opens the uploaded document (deleted after the review) |
| POST | `/admin/registrations/{user_id}/approve` · `/reject` | Decide on a registration |
| GET | `/404` | Generic 404 page; invalid browser requests are redirected here (answers 404) |
| GET | `/api/health` | Health check |
| GET | `/api/swagger` | Redirects to Swagger UI (`/docs`) |
| GET | `/api/debug/error` | Test-only: fails on purpose (500). Exists only when `DEBUG_ROUTES=1` |

### Web interface (HTML pages, manage everything from the browser)

HTML forms can only send GET and POST, so update and delete use POST sub-routes; after a successful form the page redirects (`303`).

| Method | Path | Description |
| --- | --- | --- |
| GET | `/users` | The **Users** page: graduates first, then students, then academic and administrative staff, each under a large heading, as cards with the person's profile photo (or initials); after the graduates a link to the map of where they work (or everyone in a table with their role, one click away) + create form with the role (`User` tag in Swagger) |
| GET | `/users/{id}/photo` | A member's profile photo (JPEG, PNG or WebP; cached for a day per version) |
| POST | `/users` | Create a user (form submit) |
| GET | `/users/{id}` | User detail page |
| GET | `/users/{id}/edit` | Edit form |
| POST | `/users/{id}/edit` | Update a user |
| POST | `/users/{id}/delete` | Delete a user |
| GET | `/announcements` | The **news feed**: posts as cards with an optional picture, author photo and relative time, newest first; a composer at the top for academics, staff and admins (`Announcement` tag in Swagger) |
| POST | `/announcements` | Create an announcement, optionally with a picture (multipart form; JPEG, PNG or WebP, at most 4 MB) |
| GET | `/announcements/{id}/image` | The picture of a post |
| GET | `/announcements/{id}` | Announcement detail page |
| GET | `/announcements/{id}/edit` | Edit form |
| POST | `/announcements/{id}/edit` | Update an announcement |
| POST | `/announcements/{id}/delete` | Delete an announcement |
| GET | `/job-postings` | Job posting list + create form (`JobPosting` tag in Swagger) |
| POST | `/job-postings` | Create a job posting (a refused form comes back with the message and what was typed) |
| GET | `/job-postings/{id}` | Posting detail page: its applicants and an apply form |
| GET | `/job-postings/{id}/edit` | Edit form |
| POST | `/job-postings/{id}/edit` | Update a job posting |
| POST | `/job-postings/{id}/delete` | Delete a job posting (its applications go with it) |
| POST | `/job-postings/{id}/apply` | Apply to this posting from its page (shows a message if refused) |
| GET | `/applications` | Application list, status change, delete and a new-application form (`Application` tag in Swagger) |
| POST | `/applications` | Apply (form submit; a duplicate or a closed posting shows a message above the table) |
| POST | `/applications/{id}/status` | Change the status of an application |
| POST | `/applications/{id}/delete` | Delete (withdraw) an application |

Every page shares one navbar (Home, About, Users, Announcements, Job Postings, Applications, API Docs) and the stylesheets in `app/static/` (`app.css`, plus `people.css` for photos and the users page and `feed.css` for the news feed). On phones the menu folds into a menu button and the pages are laid out for narrow screens. List pages have a filter box that narrows the table as you type, a `+ New ...` button that jumps to the create form, and a confirmation question before anything is deleted. Status values use coloured badges; a refused action shows a red message at the top of the page. User-supplied text is escaped on every page.

### JSON API (Postman / Swagger)

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/users` | List all users (`ApiUser` tag in Swagger); `?role=student\|alumni\|academic\|staff\|admin` keeps one role |
| GET | `/api/users/{id}` | Get a single user |
| POST | `/api/users` | Create a new user (`role` defaults to `alumni`; students and graduates need a `graduation_year`, [ddd.md 4.1.1](ddd.md#411-roles-and-permissions)) |
| PUT | `/api/users/{id}` | Replace a user (all fields required) |
| PATCH | `/api/users/{id}` | Partially update a user |
| DELETE | `/api/users/{id}` | Delete a user |
| POST | `/api/login` | Sign in with `{"email", "password", "remember"}`: `200` with the user and the session cookie; `401` wrong email or password; `403` pending or rejected; `429` too many tries (`ApiAuth` tag) |
| POST | `/api/logout` | Sign out |
| GET | `/api/me` | The signed-in user (`401` for a guest) |
| POST | `/api/register` | Register (multipart: the fields and `document`): `201` pending account, `409` email or student number taken, `422` with one message per field (`ApiRegister` tag) |
| GET | `/api/admin/registrations` | Pending registrations |
| POST | `/api/admin/registrations/{user_id}/approve` | Approve (the account becomes `active`, the file is deleted) |
| POST | `/api/admin/registrations/{user_id}/reject` | Reject with `{"reason": "..."}` |
| GET | `/api/announcements` | List all announcements (`ApiAnnouncement` tag in Swagger) |
| GET | `/api/announcements/{id}` | Get a single announcement |
| POST | `/api/announcements` | Create an announcement |
| PUT | `/api/announcements/{id}` | Replace an announcement (all fields required) |
| PATCH | `/api/announcements/{id}` | Partially update an announcement |
| DELETE | `/api/announcements/{id}` | Delete an announcement |
| POST | `/api/announcements/{id}/image` | Add or replace the post's picture (multipart `file`; author or admin) |
| DELETE | `/api/announcements/{id}/image` | Remove the post's picture (author or admin) |
| GET | `/api/job-postings` | List all job postings (`ApiJobPosting` tag, direct route) |
| POST | `/api/job-postings` | Create a job posting (`posted_by_user_id` in the body, or `null`) |
| GET | `/api/job-postings/{id}` | Get a single job posting |
| PUT | `/api/job-postings/{id}` | Replace a job posting |
| PATCH | `/api/job-postings/{id}` | Partially update a job posting |
| DELETE | `/api/job-postings/{id}` | Delete a job posting |
| GET | `/api/users/{user_id}/job-postings` | Job postings of one user (nested route) |
| POST | `/api/users/{user_id}/job-postings` | Create a job posting owned by that user |
| GET | `/api/users/{user_id}/job-postings/{id}` | One job posting of that user (`404` if it belongs to someone else) |
| DELETE | `/api/users/{user_id}/job-postings/{id}` | Delete one job posting of that user |
| GET | `/api/applications` | List all applications (`ApiApplication` tag, direct route) |
| POST | `/api/applications` | Apply: `user_id`, `job_posting_id`, optional `cover_letter` in the body |
| GET | `/api/applications/{id}` | Get a single application |
| PATCH | `/api/applications/{id}` | Change `status` / `cover_letter` |
| DELETE | `/api/applications/{id}` | Delete (withdraw) an application |
| GET | `/api/users/{user_id}/applications` | Applications of one user (nested route) |
| POST | `/api/users/{user_id}/applications` | That user applies to a posting (`job_posting_id` in the body) |
| GET | `/api/users/{user_id}/applications/{id}` | One application of that user |
| DELETE | `/api/users/{user_id}/applications/{id}` | That user withdraws the application |
| GET | `/api/job-postings/{posting_id}/applications` | Applicants of one job posting (nested route) |
| POST | `/api/job-postings/{posting_id}/applications` | A user applies to that posting (`user_id` in the body) |
| GET | `/api/job-postings/{posting_id}/applications/{id}` | One application to that posting |
| PATCH | `/api/job-postings/{posting_id}/applications/{id}` | Move the application on (e.g. `status: interview`) |

- *Direct* routes (`/api/job-postings/...`) address a posting by its own id; *nested* routes (`/api/users/{user_id}/job-postings/...`) follow the `users → job_postings` relationship. An application links a user to a job posting, so it is nested in two directions. Details in [ddd.md 8.2](ddd.md#82-routes-direct-and-nested) and [ddd.md 8.3](ddd.md#83-applications-models-and-routes).
- **Job posting rules** ([ddd.md 4.3.1](ddd.md#431-validation-rules-for-a-job-posting)): `title` is required (at most 120 characters), `company` and `city` are required, and a posting needs **at least one** of `description` and `application_url` (either one, or both). The JSON field for the place is `city` (it was `location` before migration `0004`).
- **Status codes:** a duplicate user email, a duplicate application and an application to a closed posting answer `409`; invalid input answers `422`; a missing id answers `404` with a reason; a database failure answers `503` with an error id (see [Middleware](#middleware-the-request-pipeline)).

## Authentication and authorization

Who can get in (**authentication**) and what each person may do once inside (**authorization**). The full design, with every rule, is in [ddd.md 4.1.1 to 4.1.4](ddd.md#411-roles-and-permissions); this section is the overview.

### At a glance

| Topic | How it works |
| --- | --- |
| Accounts | One account per person, with one **role**: `student`, `alumni` (graduate), `academic`, `staff` or `admin`, and a **status**: `pending`, `active`, `rejected` or `suspended`. Only `active` accounts sign in. |
| Getting an account | Register at `/register` with a role-specific email and a document; an admin approves or rejects it. Admin accounts are never created by registering. |
| Signing in | Email and password at `/login` (or `POST /api/login`). A random session token goes into an HttpOnly cookie. |
| Passwords | Hashed with **scrypt** and a random salt (`app/security.py`); the password itself is never stored or logged. |
| Checking every request | The **auth middleware** turns the cookie into the signed-in user and checks the address against the role rules before any controller runs. |
| Finer rules | `app/policy.py`: who is the author of a new record, who may change an application's status, which buttons a page shows. |

### 1. Registering and getting approved

1. **Register** at `/register` (or `POST /api/register`, multipart). Every role signs up with a matching email:

   | Role | Email | Document to upload |
   | --- | --- | --- |
   | Student | `@ogr.iu.edu.tr` | Student certificate (e-Devlet) |
   | Graduate | their own email | Graduation certificate or diploma |
   | Academic | `@istanbul.edu.tr` | Staff ID card or a letter of duty |
   | Administrative staff | `@istanbul.edu.tr` | Staff ID card or a letter of duty |

   The domains come from `STUDENT_EMAIL_DOMAIN` and `STAFF_EMAIL_DOMAIN` ([Environment Variables](#environment-variables)). The document is a PDF, JPG or PNG of at most 5 MB, recognised by its content, not its name. The password needs at least 8 characters with a letter and a digit. The account starts as **`pending`**.
2. **An admin reviews it** in the admin panel (*Registrations*): opens the document, compares it with the details, and **approves** (`active`) or **rejects with a reason** (`rejected`). The document file is deleted right after the decision.
3. **Signing in before the decision** (right password) shows an **application status page** instead of the site: *under review*, or *rejected* with the reason. No session is opened.
4. **After a rejection** the person can correct their details and **apply again with the same email**, at most **3 applications** in all. A rejected account that does not apply again is **deleted after 30 days** (also by `python -m app.cli purge-rejected`), and the deletion is written to the audit log.

After registering, the person **verifies their email** with the link we send ([Outbound services: Mailing](#outbound-services-mailing)); an admin approves only verified registrations.

### 2. Signing in and out

| | Page | API (Postman, Swagger) |
| --- | --- | --- |
| Sign in | `GET /login`, form `POST /login` (email, password, "Beni hatırla"); `?next=/some/page` brings you back after signing in (only pages of this site) | `POST /api/login` with `{"email", "password", "remember"}` |
| Who am I | the name at the right of the navbar | `GET /api/me` |
| Sign out | the *Çıkış* button (`POST /logout`) | `POST /api/logout` |
| Forgot the password | *Şifremi unuttum* on `/login` → `/forgot-password`: a reset link by email (1 hour); `/reset-password` sets the new one and signs out every session | – |

Answers of `POST /api/login`: **200** with the user and the cookie; **401** wrong email or password (the same answer for an unknown email, so it does not reveal who has an account); **403** pending, rejected or suspended; **429** after 5 wrong passwords for one email (locked for 15 minutes).

**Sessions.** Each sign-in creates a row in the `sessions` table. The browser gets the cookie `alumni_session`: a 32-byte random token, `HttpOnly` (scripts cannot read it), `SameSite=Lax`, and `Secure` when `SESSION_COOKIE_SECURE=1` (for HTTPS). The database keeps only the token's **SHA-256**, so a copy of the database cannot be used to sign in. A session lasts **12 hours**, or **30 days** with "Beni hatırla". It ends at sign-out, when it expires, when the password is changed (all other sessions), when an admin ends it, changes the role or suspends the account.

### 3. Roles: who may do what

| Action | Student | Graduate | Academic | Staff | Admin |
| --- | :-: | :-: | :-: | :-: | :-: |
| See graduates, users, announcements, job postings | ✓ | ✓ | ✓ | ✓ | ✓ |
| See other users' email addresses | ✗ | ✗ | ✓ | ✓ | ✓ |
| Edit their own career profile, experience, education, certificates (`/me/profile`) | ✓ | ✓ | ✓ | ✓ | ✓ |
| Edit a user's checked details (name, year, department) | ✗ | ✗ | ✗ | students and graduates | ✓ |
| Add a user | ✗ | ✗ | ✗ | students and graduates | ✓ |
| Delete a user, give or change a role | ✗ | ✗ | ✗ | ✗ | ✓ |
| Publish an announcement | ✗ | ✗ | ✓ | ✓ | ✓ |
| Edit or delete an announcement | ✗ | ✗ | own | own | ✓ |
| Open a job posting | ✗ | ✓ | ✓ | ✓ (also for the department) | ✓ |
| Edit, close or delete a job posting | ✗ | own | own | ✓ | ✓ |
| Apply to a job posting (with a CV), save postings | ✓ | ✓ | ✗ | ✗ | ✗ |
| Withdraw an application | own | own | ✗ | ✗ | ✗ |
| Decide on applications (review, interview, accepted, rejected) | ✗ | to their postings | to their postings | ✓ | ✓ |
| Open an applicant's CV | own | own + sent to their postings | sent to their postings | ✓ | ✓ |
| Review registrations, use the admin panel | ✗ | ✗ | ✗ | ✗ | ✓ |

### 4. How a request is checked

```text
request ─► auth middleware ─► controller (app/policy.py) ─► model (data rules) ─► database
```

1. **The auth middleware** (`app/middleware/auth.py`) reads the cookie and finds the active user of a valid session.
   - **Public addresses** need nobody: `/`, `/about`, `/login`, `/register`, `/404`, `/lang/…`, static files, `/api/health`, `/api/login`, `/api/register`, the API docs and the course's demo routes.
   - **Everything else needs signing in.** A guest asking for a page is sent to `/login?next=…`; a guest calling the API gets **401**.
   - **Rules by address** (the first match decides) then check the role or the owner, e.g. `/admin…` only for admins, `POST /announcements` for academics, staff and admins, editing a posting for its poster, staff or an admin. A signed-in user without the right gets **403**: a page saying who may do it, or JSON with the reason.
2. **The controller** checks what only it can see, with `app/policy.py`: the author of a new announcement and the applicant of a new application are always the signed-in user (a different id in the form is ignored); only the poster, staff or an admin change an application's status, and the applicant may only withdraw.
3. **The model** keeps the data rules, whoever calls it: a student cannot become the author of an announcement, a role needs its graduation year, an account that is not active cannot act.
4. **The pages show only what you may do**: no Edit or Delete button you cannot use, no form for a role that cannot create, the menu changes with the role ([ddd.md 4.1.5](ddd.md#415-dynamic-navigation-menu-by-role)).

Everything on `/me/...` works on the signed-in account only: no id of another account is taken from the address or the form.

### 5. Your own account's security

On **`/me/security`** (My account → Security): change the password (the current one is asked; an account created without a password sets its first one), see every browser you are signed in on and sign out one or all of the others, and delete your account with your password (not for admins).

### 6. Admins

- The **first admin** is created on the command line (admins cannot register): `docker compose exec api python -m app.cli create-admin --name "Ad Soyad" --email you@example.com` (the password is asked twice, not shown).
- Give any account a password: `docker compose exec api python -m app.cli set-password --email someone@example.com`.
- In the [admin panel](#admin-panel) an admin changes roles, suspends and reactivates accounts, ends sessions, deletes accounts and reviews registrations. **Safety rules:** an admin cannot change their own role, suspend or delete themselves, and the last active admin keeps the role. Every change is written to the **audit log**.

### 7. Trying it out

```bash
# Sign in through the API and keep the cookie (Git Bash / Linux / macOS)
curl -c cookies.txt -H "Content-Type: application/json" \
     -d '{"email": "you@example.com", "password": "YourPassword1"}' http://localhost:8000/api/login
curl -b cookies.txt http://localhost:8000/api/me          # 200: who you are
curl http://localhost:8000/api/me                          # 401: no cookie
curl -b cookies.txt -X POST http://localhost:8000/api/logout
```

In Swagger (`/docs`) call `POST /api/login` first; the browser keeps the cookie for the other calls.

**Not built yet:** a CSRF token on the forms (today `SameSite=Lax` cookies and POST-only changes protect them), throttling that survives a restart.

## Middleware: the request pipeline

A **middleware** runs around every request: before the route's controller runs and after its answer is ready. Four of them shape what leaves the app (`app/middleware/`, registered in `app/main.py`):

```
request ─► logger ─► 5xx guardian ─► 404 guardian ─► auth ─► route ─► controller ─► model ─► database
answer  ◄─ logger ◄─ 5xx guardian ◄─ 404 guardian ◄─ auth ◄─ ...
```

| Middleware | File | Job |
| --- | --- | --- |
| Logger | `logger.py` | Writes one line per request on the terminal: time, method, route, status, duration. |
| 404 guardian | `not_found_guardian.py` | Every 404 answers with a **reason**; invalid browser requests are redirected to the generic `/404` page. |
| 5xx guardian | `server_error_guardian.py` | A server failure answers 500/503 with a reason and an **error id**, never with a traceback; the details go to `logs/error.logs`. |
| Auth | `auth.py` | Turns the session cookie into the signed-in user and checks the address against the role rules: guests go to `/login` (pages) or get 401 (API); a role without the right gets 403. See [Auth middleware](#auth-middleware-login-and-logout). |

The middleware added last runs outermost, so `main.py` adds them from the inside out: auth, the 404 guardian, then the 5xx guardian (it also catches a failure inside the ones within it), then the logger (it sees and logs the final answer).

### Auth middleware, login and logout

See [Authentication and authorization](#authentication-and-authorization) for the whole picture and [ddd.md 4.1.3](ddd.md#413-login-logout-and-the-auth-middleware) for the full rule table.

### Request logging (logger middleware)

```
time      method route status duration
09:58:29  GET /users 200 57 ms
09:58:31  POST /api/users 409 2 ms
10:53:02  GET /olmayan-sayfa 302 28 ms
10:39:47  GET /api/users 503 4067 ms
```

- Watch it live: run `docker compose up` in the foreground, or `docker compose logs -f api` if the containers run in the background (`-d`). Docker Desktop shows the same lines under the container's **Logs** tab.
- Every request is logged (pages, the JSON API, Swagger, static files) with its real final status code (200, 302, 303, 307, 404, 405, 409, 422, 500, 503, ...).
- Uvicorn's own access log is turned off (`--no-access-log` in the `Dockerfile`), so each request appears once, in this format. The time zone comes from `TZ`.

### 404 guardian

Every `404 Not Found` leaves the app with a **reason**. The guardian tells the cases apart:

| Case | Example | Reason |
| --- | --- | --- |
| No route matches the address | `GET /api/olmayan` | `No route matches GET /api/olmayan. Check the address; every API route is listed at /api/swagger.` |
| The address is right, but the record does not exist | `GET /api/users/999` | `User not found (user_id=999).` |
| A static file does not exist | `GET /static/yok.css` | `The file /static/yok.css does not exist.` |

- The JSON API and other clients get JSON: `{"status": 404, "error": "Not Found", "reason": "...", "method": "GET", "path": "/api/users/999"}`.
- In the browser, a valid address with a missing record (e.g. `/users/999`) gets an HTML page with the same reason and a link back to its list.

### Generic 404 page and redirect of invalid requests

An **invalid browser request** is not answered with a raw error: it is **redirected** to the generic 404 page at **`/404`**, which shows the address that was asked for and links to the pages that exist.

| Invalid browser request | Example | Answer |
| --- | --- | --- |
| No route matches the address | `GET /olmayan-sayfa` | `302` → `/404?path=%2Folmayan-sayfa` |
| The address itself is malformed (a path parameter of the wrong type) | `GET /users/abc` | `302` → `/404?path=%2Fusers%2Fabc` (instead of a raw 422) |
| A form posted to an address that does not exist | `POST /olmayan` | `303` → `/404?path=...` (303 makes the browser load the page with GET) |

- The `/404` page itself answers **404**, so the end of the redirect still says "not found" (search engines and programs do not take it for a real page).
- Not redirected: the JSON API (`/api/...` keeps its JSON 404 or 422; programs expect a status code, not a redirect), a valid address with a missing record (`/users/999` keeps its page with the reason), form errors (`422` with the message on the form) and missing static files.
- The requested address is only shown on the page (escaped), never used as a redirect target, so `/404?path=` cannot send anyone to another site.

### 5xx guardian

A server-side failure ("my mistake", 5xx) never sends a traceback or internal details to the client. The client gets a status, a reason and an **error id**; the details are written to `logs/error.logs` under the same error id.

| Case | Status | Reason sent to the client |
| --- | --- | --- |
| The database cannot be reached (e.g. the `db` container is stopped) | **503** Service Unavailable | `The database is not reachable right now, so this request could not be completed. Please try again in a moment.` |
| Any other unexpected error in the code | **500** Internal Server Error | `Something went wrong on the server. This is our mistake, not yours; it has been logged with the error id below.` |
| A route answers 5xx on purpose | its own status | its own reason |

```json
{"status": 503, "error": "Service Unavailable", "reason": "The database is not reachable right now, ...", "error_id": "498df6ee", "method": "GET", "path": "/api/users"}
```

- JSON for the API and other clients; an HTML error page for browser pages, with the reason, the error id and a "Try again" button.
- The terminal only shows the usual request line (`GET /api/users 503 4067 ms`); the error itself goes to the error log.
- To see a 500 on purpose, set `DEBUG_ROUTES=1` in `.env` and call `GET /api/debug/error`. To see a 503, run `docker compose stop db`, open a page, then `docker compose start db`.

### Error log (`logs/error.logs`)

Server errors (5xx) are kept in **`logs/error.logs`**, so they can be read later, after the terminal is closed or the container is recreated. The `logs/` folder of the project is mounted into the `api` container (`./logs:/code/logs` in `docker-compose.yml`), so the file is right there in the project folder.

Each error is one short record: when, the error id, the request, the cause, **where in our code** it happened (file, line, function, code), where it finally broke inside a library, and the error message. Framework internals are left out so the cause is easy to find.

```
2026-11-11 10:39:50  ERROR abc7df08  GET /job-postings/3  503
cause: database unreachable: OperationalError
where (our code):
  app/controllers/job_posting_controller.py:119 in get: return HTMLResponse(self._detail(posting_id))
  app/controllers/job_posting_controller.py:168 in _detail: posting = job_posting_model.get_job_posting(posting_id)
  app/models/job_posting.py:187 in get_job_posting: return _to_dict(_find(session, posting_id, user_id))
  app/models/job_posting.py:155 in _find: posting = session.get(JobPosting, posting_id)
failed inside: psycopg2/__init__.py:122 in connect
error: sqlalchemy.exc.OperationalError: (psycopg2.OperationalError) could not translate host name "db" to address: Name or service not known
--------------------------------------------------------------------------------
```

- Find one error by the id a user reports: `findstr abc7df08 logs\error.logs` (Windows) or `grep -A8 abc7df08 logs/error.logs`.
- Watch new errors live: `Get-Content logs\error.logs -Wait -Tail 20` (PowerShell) or `tail -f logs/error.logs`.
- At 1 MB the file is renamed to `error.logs.1` and a new one starts (5 old files are kept), so it never grows without limit.
- Deleting the file to clear it is fine: the next error creates it again.
- Log files are not committed (`logs/*` is in `.gitignore`); only the empty folder (`logs/.gitkeep`) is.
- Client mistakes (4xx) are not written here: they are not server errors. They appear in the terminal request log with their status code.

## Admin panel

`/admin`, for admins only ([ddd.md 4.1.4](ddd.md#414-admin-panel)). The navbar shows **Admin** to an admin.

| Part | What you can do |
| --- | --- |
| Overview | Counts by role and status, pending registrations, open postings, who is signed in, the latest actions. |
| Users | Every account in every status, filtered by role, status or text: change the role, suspend or reactivate, sign the account out, delete. You cannot change your own role, suspend or delete yourself, and the last active admin keeps the role. |
| Registrations | Approve or reject the pending registrations (with their document). |
| Content | Every announcement, job posting and application: open or close a posting, set an application's status, delete, or edit through the record's page. |
| Sessions | Every open session; end one. |
| Mail | The mail settings (password hidden), **send a test mail**, the latest mails and their result ([Outbound services](#outbound-services-mailing)). |
| Map | The OpenStreetMap service: located places, locate the missing ones ([Maps](#outbound-services-maps-openstreetmap)). |
| AI | The AI service: settings (key hidden), use per feature, a test question, clear the cache ([AI assistant](#outbound-services-ai-assistant)). |
| Audit log | Every change made in the panel: who, what, when. |

The same through the API (`ApiAdmin` tag): `GET /api/admin/overview`, `GET /api/admin/users?role=&status=&q=`, `PATCH /api/admin/users/{id}` with `{"role": ...}` and/or `{"status": "suspended" | "active"}`, `DELETE /api/admin/users/{id}`, `GET /api/admin/sessions`, `DELETE /api/admin/sessions/{id}`, `GET /api/admin/audit`.

**Your own admin account.** The task's "assign admin role to you" was done in the panel on the student's own account (user #21, see the audit log). To sign in with it, give it a password first: `docker compose exec api python -m app.cli set-password --email <your email>`.

### Test accounts and one-click login (removed)

While the roles were being tried, `DEV_LOGIN=1` showed one-click logins for five test accounts on `/login`. Before going live they were removed: the accounts were deleted, and the route, the buttons and the setting are gone. To try a role now, register an account or create one as an admin.

## My account

Every signed-in person has their own pages under `/me`; click your name at the right of the navbar ([ddd.md 4.1.6](ddd.md#416-user-specific-pages-my-account)). The left menu depends on the role:

| Page | Who | What |
| --- | --- | --- |
| `/me` | everyone | Your numbers, shortcuts, profile completeness, open postings for you |
| `/me/profile` | everyone | Account details (read only), your **profile photo** (upload JPEG/PNG/WebP up to 2 MB, or remove it; also `POST`/`DELETE /api/me/photo`) and your career profile: company, job title, city, LinkedIn, about you |
| `/me/applications` | student, graduate | Your applications and their status; change the letter, withdraw |
| `/me/saved` | student, graduate | Postings you saved with **Save** on a posting |
| `/me/postings` | graduate, academic, staff, admin | Your postings (open / close) and the applications they received, with your decision |
| `/me/announcements` | academic, staff, admin | Your announcements |
| `/me/security` | everyone | Change or set your password, see where you are signed in and sign out other browsers, delete your account |

**Your public profile** (`/users/{id}`, [ddd.md 4.1.7](ddd.md#417-public-profile-and-cvs)) works like a LinkedIn profile: headline, about, **experience, education and certificates** (added under *Your story* on `/me/profile`) and what you published here. Every signed-in member can see it. Students and graduates also keep a **CV** (PDF, at most 5 MB) there and attach it when they apply; only they, staff, admins and the poster they applied to can open it.

The same as JSON under `/api/me/...` (Swagger tag `ApiMyAccount`). If an admin created your account without a password, set it on `/me/security` after a quick login, or with the `set-password` CLI command.

## Languages

Every page is available **entirely in Turkish or entirely in English**: use the **TR | EN** switch at the right of the navbar ([ddd.md 4.1.8](ddd.md#418-two-languages-tr--en)). The choice is remembered in a cookie; without one the site is in Turkish. What people type (names, postings, announcements) stays as written, and the JSON API stays in English. The translations are in [`app/i18n_catalog.py`](app/i18n_catalog.py); a new interface text needs one line there.

## Architecture: layers

The app is built in **layers**. A request goes in from the top; each layer does one kind of work and only talks to the layer under it. Work that leaves the app, like sending an email, goes through the **service layer** to an **outbound service**.

```text
              Browser (HTML pages)   ·   Postman / Swagger (JSON API)
                                   │  HTTP request
                                   ▼
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ 1. Middleware      language · logger · 5xx guardian · 404 guardian · auth   │  app/middleware/
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ 2. Controllers     routes; read the form or JSON; ask the policy             │  app/controllers/, app/policy.py
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ 3. Models          the data rules, SQL / ORM, migrations                     │  app/models/, migrations/
 ├───────────────────────────────────┬─────────────────────────────────────────┤
 │ 4. Database        PostgreSQL 16  │ 5. Services   mailer · geocoding · ai  │  app/services/
 └───────────────────────────────────┴───────────────────┬─────────────────────┘
                                                          │  SMTP · HTTPS
                                                          ▼
                     OUTBOUND SERVICES: Mailing (Mailtrap SMTP) · Maps (OpenStreetMap Nominatim) · AI (Groq)
                                                          │
                                                          ▼
                                  the person's inbox · coordinates for the map · AI answers
                                   ▲
                                   │  HTML page (TR / EN) or JSON
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ 6. Views           HTML from Python, one design system, translated pages     │  app/views/, app/static/, app/i18n*.py
 └─────────────────────────────────────────────────────────────────────────────┘
```

| Layer | Folder | What it does | Example |
| --- | --- | --- | --- |
| **1. Middleware** | `app/middleware/` | Runs around every request: picks the language, writes the log line, turns crashes into a 500 page with an error id, answers unknown addresses with 404, finds the signed-in user and checks the role rules (401 / 403). | `auth.py` sends a guest from `/me` to `/login?next=/me`. |
| **2. Controllers** | `app/controllers/`, `app/policy.py` | One class per resource and kind (HTML or API). Reads the form or the JSON, asks `policy.py` what this person may do, calls the model, picks the view or the JSON answer. | `AccountController.change_password` |
| **3. Models** | `app/models/`, `migrations/` | The data and its rules: SQLAlchemy ORM classes for the tables (Alembic migrations create them), the queries, and the rules that hold whoever calls them (a student cannot publish; an application is made once). After a change that someone must hear about, the model asks the service layer to tell them. | `application.update_application` saves the new status, then calls the notification service. |
| **4. Database** | PostgreSQL 16 (Docker) | Sixteen tables; constraints keep the data right even if code makes a mistake. | `ck_users_role`, `uq_applications_user_id_job_posting_id` |
| **5. Services** | `app/services/` | Work that goes **out** of the app. `notifications.py` decides which mail goes to whom and writes it; `mailer.py` sends it over SMTP on a background thread; `geocoding.py` asks OpenStreetMap where a place is, once per place, one request a second; `ai.py` asks the language model and `assistant.py` builds the AI features: chat, fit check, cover letter, translation, posting, announcement and profile drafts, application summary (without personal data). | `notifications.application_status(...)`, `geocoding.enqueue([...])` |
| **6. Views** | `app/views/`, `app/static/`, `app/i18n.py` | Build the HTML pages from Python strings with one shared layout and design system ([DESIGN.md](DESIGN.md)); every page is translated into the chosen language. The JSON answer is the "view" of the API. | `render_me_profile(...)` |

**One request, layer by layer:** a poster sets an application to *interview* on `/me/postings`:

1. *Middleware*: the language is Turkish; the cookie belongs to a signed-in graduate; `/me/received/…` is allowed for posters.
2. *Controller*: `AccountController.decide` takes the status from the form.
3. *Model*: `account.decide` checks the posting is theirs and the application was not withdrawn, saves the status in the *database*, then calls `notify_status_change`.
4. *Service*: `notifications.application_status` writes the mail ("You were invited to an interview") and `mailer.send` queues it; the background thread sends it to Mailtrap over SMTP.
5. *View*: the controller redirects back to the page, which shows "Decision saved" in Turkish. The page did not wait for the mail.

## Outbound services: Mailing

The app sends **emails** through an outside SMTP service. In development that service is **[Mailtrap](https://mailtrap.io)** ([ddd.md 4.1.9](ddd.md#419-email-verification-and-mailing)).

### When an email is sent

| Event | Who gets it | Email |
| --- | --- | --- |
| Someone registers (or applies again) | the person | "Verify your email": a single-use link, valid 48 hours. A person applying again whose email is already verified gets "received" instead. |
| They ask for a new link (status page or expired link page) | the person | A new verification link (at most one a minute, five a day). |
| An admin approves the registration | the person | "Your account is approved", with a sign-in button. |
| An admin rejects the registration | the person | The reason, the applications left and an "Apply again" button (or "no applications left"). |
| A student or graduate applies | the poster of the posting | "New application", with a link to *My postings* (department postings have no poster, so no mail). |
| The poster, staff or an admin changes an application's status | the applicant | "Your application is now: under review / invited to an interview / accepted / not successful". |
| The applicant withdraws | the poster | "An application was withdrawn". |
| Someone clicks **Şifremi unuttum** (forgot my password) on `/login` | the account's owner (active accounts) | "Reset your password": a single-use link to `/reset-password`, valid 1 hour. Saving the new password ends every session of the account. |
| The password is changed (on `/me/security` or with a reset link) | the account's owner | "Your password was changed", with what to do if it was not them. |

Every email is written in Turkish with a short English version under it, in one plain HTML layout (with a text version) that mail programs show well. Links point to `APP_BASE_URL`.

### Email verification

Registering now has one more step: **the person must open the link in the email** before an admin can approve the registration. The review queue shows *verified* or *not verified yet*, and **Approve** stays disabled until the email is verified. The status page after signing in shows the step and a **Send the link again** button. The token in the link is stored only as a SHA-256 hash, like the session token.

### Settings (`.env`)

| Variable | Meaning |
| --- | --- |
| `MAIL_HOST`, `MAIL_PORT` | The SMTP server. Empty `MAIL_HOST` = mails are only written to the log, not sent (the app still works). |
| `MAIL_USERNAME`, `MAIL_PASSWORD` | SMTP login. **Secret**: only in `.env`, which is never committed. |
| `MAIL_API_URL` | Optional: send over HTTPS instead of SMTP; for Mailtrap `https://send.api.mailtrap.io/api/send`, with the API token in `MAIL_PASSWORD`. The live site uses it, because Render's free plan blocks the SMTP ports 25, 465 and 587. Empty = SMTP. |
| `MAIL_FROM` | `Name <address>` the mail comes from. |
| `MAIL_REDIRECT_TO` | Testing: every mail goes to this one address instead; the subject starts with the real recipient, e.g. `[ayse@example.com] Your account is approved`. |
| `APP_BASE_URL` | Where the links in the mails point (`http://localhost:8000`). |

**Mailtrap, the two ways:**

| | Live Sending (used now) | Email Sandbox |
| --- | --- | --- |
| Mails go to | real inboxes | a test inbox inside Mailtrap |
| Settings | `MAIL_HOST=live.smtp.mailtrap.io`, `MAIL_PORT=587`, `MAIL_USERNAME=api`, `MAIL_PASSWORD=<API token>` | `MAIL_HOST=sandbox.smtp.mailtrap.io`, `MAIL_PORT=2525`, the sandbox's username and password |
| Note | Without your own domain, Mailtrap's demo domain (`MAIL_FROM=…@demomailtrap.co`) sends **only to your own Mailtrap address**: set `MAIL_REDIRECT_TO` to it. 150 mails a day on the free plan. | Nothing reaches a real person; 50 mails a month on the free plan. |

Switching between them is only a change in `.env`, then `docker compose up -d api`.

**Try it:** in the **admin panel → Mail** (`/admin/mail`) see the settings (the password is never shown), send a test mail to any address and see the latest mails with their result. From the command line: `docker compose exec api python -m app.cli send-test-mail --to you@example.com`.

### When sending fails

Mails are sent on a **background thread**: a page never waits for the mail server, and a failure never breaks the request. Every mail is written to the log, both `docker compose logs api` and `logs/mail.log` (addresses shortened, e.g. `ma***@ogr.iu.edu.tr`):

```text
09:55:46  MAIL sent application_status to ma***@ogr.iu.edu.tr (redirected to uu***@gmail.com): Başvuru durumu: ...
09:56:02  MAIL FAILED password_changed to ay***@example.com: SMTPAuthenticationError: ...
```

## Outbound services: Maps (OpenStreetMap)

The second outside service (task 6, *"pick another service to integrate your app"*): **[OpenStreetMap](https://www.openstreetmap.org)**. It answers *"where are our graduates?"* on a map ([ddd.md 4.1.10](ddd.md#4110-map-openstreetmap)).

| Part | Service | What it does |
| --- | --- | --- |
| **Geocoding** | [Nominatim](https://nominatim.org) (OpenStreetMap's search API) | Turns a place name ("İstanbul", "Londra") into coordinates. Called by the server, from `app/services/geocoding.py`. |
| **The map** | [OpenFreeMap](https://openfreemap.org) vector tiles (OpenStreetMap data, free, no key), *dark* style | Drawn in the browser with [MapLibre GL JS](https://maplibre.org) 4.7.1. Because the tiles carry the place names in many languages, **every label follows the TR \| EN switch**: Turkish names with TR (*Almanya, Londra*), English with EN (*Germany, London*), the local name when there is no translation. Zooming out stops where the world fills the box. |

**The page `/map`** (signed-in members; *Harita* in the navbar, *On the map* buttons on the user and job posting lists): green circles for the **graduates** in each city (the city on their profile, or else the city of their current job; students are not shown), dashed gold rings for the **open job postings** (remote ones are counted, not placed), both layers can be switched off, a popup lists the people (with their job and company) and postings with links, and *By city* lists every city. `GET /api/map` gives the same as JSON.

**Working with the API correctly.** Nominatim is free and needs no key, under its [usage policy](https://operations.osmfoundation.org/policies/nominatim/): at most **one request a second**, an identifying **User-Agent**, and **caching** instead of asking again. So every place name is asked **once**, on one background thread, 1.1 seconds apart, and the answer is kept in the `geo_places` table ("İstanbul" and "Istanbul" are the same place). A page never waits for the service: it shows what is known and says *N places are being located*; the map then fills in by itself. A place not found is asked again after a week; a network error is not stored, so it is tried again.

**Admin panel → Map** (`/admin/map`): the service's settings, how many places are located, *Locate the missing places*, *Ask again for the places not found*, and every cached place with its full name and coordinates.

| Variable | Default | Meaning |
| --- | --- | --- |
| `GEOCODER_ENABLED` | `1` | `0` never calls the service (the map shows only cached places). |
| `GEOCODER_URL` | `https://nominatim.openstreetmap.org/search` | The Nominatim address. |
| `GEOCODER_USER_AGENT` | `AlumniTrackingSystem/1.0 (university course project)` | How the app introduces itself to the service. |

Command line: `docker compose exec api python -m app.cli geocode` locates every missing place now (one a second); `python -m app.cli demo-careers` gives the made-up seed graduates (`@example.*` addresses) a city, company and job title, so the map has something to show (real accounts are never touched).

## Outbound services: AI assistant

A third outside service: a **large language model** that helps students, graduates and the people who publish postings ([ddd.md 4.1.11](ddd.md#4111-ai-assistant)). The provider is **[Groq](https://console.groq.com)**, used on its **free tier**: the account has **no payment method**, so it can never be charged; when the free limit is reached the service answers *"busy, try again in a minute"*. The model is `openai/gpt-oss-120b` (open weights, fast, good in Turkish). The client (`app/services/ai.py`) speaks the OpenAI-compatible chat API, so another provider (Google Gemini's free tier, or any compatible one) is one line in `.env`.

| Feature | Where | Who |
| --- | --- | --- |
| **Career assistant (chat)** | The round button at the **bottom right** of every page | Everyone signed in. Knows the site's pages and the open postings, and answers about jobs, internships, CVs and interviews with links like `/job-postings/9`. |
| **CV and posting match** | Job posting page → *AI assistant* card → *Check my fit* | Students and graduates: a 0–100 fit score, strengths, gaps and what to do before applying, from the career profile and the text of the CV (PDF). |
| **Cover letter draft** | Job posting page → apply form → *Draft it with AI* | Students and graduates: fills the cover letter box with a draft from their own profile; they edit it before sending. |
| **Translation** | Job posting and announcement pages → *Translate* | Everyone signed in: into the page's language (TR or EN), with *Show the original*. |
| **Posting description draft** | Add or edit a job posting → *Draft the description with AI* | Graduates, academics, staff and admins: a description from the title, company, city and type. |
| **Summary of the applications** | Job posting page → *Summarize the applications* | The posting's poster, staff and admins: an overview, each candidate's fit, strengths and interview questions. |

**Personal, by role and career stage.** The assistant does not answer everyone the same way:

- **Who is asking.** A student gets internships, part-time work and help with the CV and profile; a graduate gets advice fitted to their years of experience; an academic or staff member is never offered postings as a candidate, but gets help writing postings and announcements, guiding students and reading the numbers about graduates (top companies, job titles, cities: counts only, no names); an admin gets help with the panel. The greeting and the suggested questions change with the role too.
- **Which postings suit whom is decided by rules, not by the AI** (`app/models/ai.py`): each posting gets a level from its title and type (*entry*: internship, junior, assistant; *mid*; *experienced*: specialist, senior, lead, manager, consultant…), and each person a career stage (student; graduate with under 1, 1–3 or 3+ years of work, where internships, volunteering and projects count half). The AI receives the postings already split into *suit you*, *possible but a stretch* and *do not suit your level*, and may recommend only the first two. So a student is never sent to a *Specialist* role; a CV match against such a posting is capped at 35 and shows *this posting does not suit your current career stage*.
- **It knows the page and the site.** The chat sends the address of the open page: on a posting it knows *this posting* (and, for the person who manages it, how many applications it has by status), on an announcement or a member's profile that one, in the admin panel the site's numbers (accounts by role, pending registrations ready to approve or waiting for email verification, applications by status, AI use: no names). The suggested questions change with the page as well as the role. A guide of the real pages, menus and buttons for each role (`SITE_MAP` in `app/services/assistant.py`) is part of the prompt, and the rules forbid inventing addresses, menus, dates, places or numbers: drafts leave placeholders such as *[tarih]*, *[yer]*, applications always go through the site, and today's date is given so no past date is suggested.
- **Drafts where the work is.** *Write it with AI* next to an announcement's text turns a title or a few notes into a finished post (title and text); *Suggest it with AI* next to *About you* on `/me/profile` writes the profile text from the person's own profile and CV.
- **The CV is read.** The chat, the fit check and the cover letter use the text of the CV on the profile (`/me/profile`) as well as the career profile. Under every fit check and draft the page says what it was built from (*your career profile and your CV: file.pdf*), whether the CV could not be read, or that there is no CV, and what the profile still misses. *Can you review my CV?* comments on the CV's real content.

**Rules kept in the code.**

- **Privacy.** No **name, email address, phone number or link** is sent. Profiles go as role, department, years, skills and experience. A CV's text has emails, phones, links and the person's name taken out (`scrub`). The application summary sends *Candidate 1, 2, …*, and the names are put back on our side. The chat history stays in the browser tab, per person, and is not stored on the server.
- **Free quota.** Each person has **`AI_DAILY_LIMIT` requests a day** (40). Answers that can be reused (fit checks, translations, summaries) are kept in `ai_cache` while their texts stay the same; a cached answer costs nothing and does not count. A reasoning model is asked to think little (`reasoning_effort: low`).
- **Only a suggestion.** Every answer is marked *AI suggestion: check it before you use it*. Nothing is saved or sent on the person's behalf: a draft goes into the form and the person decides.
- **Failures** (no key, the free limit, a network error, a timeout after 40 s) become a short message on the page in the chosen language, never an error page.

**Admin panel → AI** (`/admin/ai`): the settings (the key never shown), use per feature (today, all time, from the cache, failed), a test question, and *Clear the cache*.

| Variable | Default | Meaning |
| --- | --- | --- |
| `AI_PROVIDER` | `groq` | `groq` or `gemini` (or any other, with `AI_BASE_URL`). |
| `AI_API_KEY` | *(empty)* | The provider's key. **Secret: only in `.env`.** Empty = the assistant and its buttons are hidden. |
| `AI_MODEL` | `openai/gpt-oss-120b` | The model. |
| `AI_BASE_URL` | *(the provider's)* | The chat completions address, for another provider. |
| `AI_FALLBACK_MODEL` | `openai/gpt-oss-20b` | A second free model, tried once when the first one's per-minute limit is reached. |
| `AI_DAILY_LIMIT` | `40` | Requests per person per day. |

API (signed in; `ApiAI` tag in Swagger): `GET /api/ai/status`, `POST /api/ai/chat` (`{"messages": [...], "page": "/job-postings/5"}`), `POST /api/ai/match/{posting_id}`, `POST /api/ai/cover-letter/{posting_id}`, `POST /api/ai/translate` (`{"kind": "posting" | "announcement", "id": ...}`), `POST /api/ai/posting-draft`, `POST /api/ai/summary/{posting_id}`, `POST /api/ai/announcement-draft` (`{"title", "notes"}`), `POST /api/ai/about-draft`.

## Deployment (Render + Neon)

The live site runs for free on two services:

- **[Render](https://render.com)** (free web service) builds the `Dockerfile` from this GitHub repository on every push to `main`, serves it with HTTPS on `https://<name>.onrender.com` and starts it with `start.sh` (migrations first).
- **[Neon](https://neon.tech)** (free PostgreSQL, 0.5 GB, does not expire) holds the database; `DATABASE_URL` points there.

**What the free plan means, and how the app handles it**

| Limit of Render's free plan | What we do |
| --- | --- |
| After 15 minutes without visitors the service sleeps; the next visit waits about a minute. | Accepted. An uptime monitor (e.g. UptimeRobot, free) calling `/api/health` every few minutes keeps it awake. |
| No lasting disk: files written by the app are lost on every restart or sleep. | Uploaded files (CVs, registration documents) are stored **in the database** since migration `0016`. `logs/` is temporary there; Render's own log view shows the output. |
| Render's own free PostgreSQL is deleted after 30 days. | Not used: the database is on Neon. |

**CI/CD: a machine tries every push, and only green goes live**

```
git push ──► GitHub Actions (.github/workflows/ci.yml, at most 10 minutes)
               1. build the Docker image
               2. start a PostgreSQL database
               3. run the image (migrations and the first admin run at start)
               4. /api/health answers 200? the main pages open? the admin can sign in?
                     │
          ✔ green tick ──► Render builds the image and puts it live at alumni-tracking-679i.onrender.com
          ✘ red cross  ──► nothing is deployed; the version that is live stays live
```

- **CI** (continuous integration): `.github/workflows/ci.yml` runs on every push to `main` and every pull request. The result is the tick or cross next to the commit on GitHub (*Actions* tab for the details and, on failure, the app's log).
- **CD** (continuous deployment): `render.yaml` has `autoDeployTrigger: checksPass`, so Render deploys a commit only after its checks pass. A broken commit never replaces the working site.

**Files for production**

| File | What it does |
| --- | --- |
| `.github/workflows/ci.yml` | The gate (CI): build, database, run, health check, page and login checks on a GitHub machine. |
| `render.yaml` | Render blueprint: a free Docker web service in Frankfurt, health check on `/api/health`, auto deploy from `main`, the non-secret settings. The secrets are marked `sync: false`, so Render asks for them in its panel. |
| `start.sh` | The image's start command: `alembic upgrade head`, then `python -m app.cli ensure-admin` (the first admin from `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_NAME` if no account has that email; an existing account is never changed), then uvicorn without reload, on Render's `$PORT` (8000 elsewhere), with `--proxy-headers` so the app sees HTTPS and the visitor's address behind the proxy. |
| `Dockerfile` | One image for both: production by default (`start.sh`); `docker-compose.yml` runs it with `--reload` for local development. |
| `.dockerignore` | Keeps `.env`, `.git`, `logs/` and `uploads/` out of the image. |
| `docker-compose.prod.yml` | Not used by Render. Kept for running the app on an own server (VPS) with Coolify: `api` and `db`, no host ports, named volumes. |

**Steps**

1. **Neon**: sign up (GitHub sign-in works), create a project (region Frankfurt, PostgreSQL 16). Copy the connection string **without** `-pooler` in the host name (the direct one): `postgresql://<user>:<password>@<host>/<db>?sslmode=require`.
2. **Render**: sign up with GitHub, *New → Blueprint*, choose this repository; Render reads `render.yaml`. Fill in the secret values:

   | Variable | Value |
   | --- | --- |
   | `DATABASE_URL` | the Neon connection string from step 1 |
   | `APP_BASE_URL` | `https://<name>.onrender.com` (links in emails) |
   | `MAIL_HOST`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_FROM`, `MAIL_REDIRECT_TO` | as in [Mailing](#outbound-services-mailing). `MAIL_API_URL` comes from `render.yaml`: Render's free plan blocks the SMTP ports, so mail goes over Mailtrap's HTTPS API with the same token. Mailtrap's demo domain sends only to the account owner, so keep `MAIL_REDIRECT_TO` until a domain of our own is verified in Mailtrap. |
   | `AI_API_KEY` | the Groq key ([AI assistant](#outbound-services-ai-assistant)) |

3. *Apply*. The first start creates every table (migrations `0001` to `0017`).
4. **First admin**: set `ADMIN_EMAIL`, `ADMIN_PASSWORD` and `ADMIN_NAME` in Render's *Environment*; the next start creates the admin if it does not exist (and leaves it alone afterwards). Or, since Render's free plan has no shell, run the command from your own computer against the Neon database:
   `docker compose run --rm -e DATABASE_URL='<Neon connection string>' -e ADMIN_PASSWORD='…' api python -m app.cli create-admin --name "…" --email …`
   Optional demo data the same way: `python -m app.database.seed` and `python -m app.cli demo-careers`.
5. Every push to `main` is checked by CI and, when green, deployed again; migrations run on each start.
6. **Demo sign-ins for the instructor** (one per role: admin, student, graduate, academic, staff; `demo.<role>@example.com`, example.com never receives mail): the same way, with `DEMO_PASSWORD` (student, graduate, academic, staff) and a stronger `DEMO_ADMIN_PASSWORD` (the demo admin), run `python -m app.cli create-demo-accounts`. The graduate and the student get a filled profile. Running it again only sets the password again. The password is shared privately, never in the repository.
7. **Demo content** (optional, after step 6): `python -m app.cli demo-content` gives the demo accounts and part of the seeded members drawn profile photos (not real people; `app/demo_assets/`), adds five news posts with pictures, two postings by the demo graduate, a CV and an application for the demo student, and replaces the seeder's English filler text with realistic Turkish posts and posting descriptions (only text made entirely of Faker's filler words, whoever is shown as the author; those posts move 10-30 days back so the news with pictures comes first). Each step is skipped when its content is already there, so running it again changes nothing.

Secrets stay in Render's panel and in the local `.env`, never in git.

## Project Architecture (MVC)

The project follows the **Model–View–Controller (MVC)** pattern, split into dedicated files/folders under `app/`, with middleware around every request:

```
AlumniTrackingSystem/
├── app/
│   ├── __init__.py
│   ├── main.py                                  # Creates the app, adds the middleware, wires the routers, /, /about, /404
│   ├── security.py                              # Password hashing (scrypt) for registration and login
│   ├── auth.py                                  # Login, logout, sessions, the signed-in user of the request
│   ├── policy.py                                # Who may do what: used by controllers and views (ddd.md 4.1.3)
│   ├── download.py                              # Sends a stored file (CV, registration document) from the database, inline
│   ├── static/logo-mark.svg                     # The logo mark: the trace (brand.md §3); favicon.svg is it on a dark tile
│   ├── services/                                # Service layer (outbound): notifications.py, mailer.py (SMTP), geocoding.py (OpenStreetMap), ai.py (Groq), assistant.py (the AI features)
│   ├── i18n.py                                  # TR / EN: translates each finished page into the chosen language
│   ├── i18n_catalog.py                          # The translations (English <-> Turkish)
│   ├── cli.py                                   # python -m app.cli create-admin (admins cannot register)
│   ├── controllers/
│   │   ├── __init__.py
│   │   ├── user_controller.py                   # UserController -> HTML pages under /users
│   │   ├── api_user_controller.py               # ApiUserController -> JSON under /api/users
│   │   ├── register_controller.py               # RegisterController -> /register pages
│   │   ├── login_controller.py                  # LoginController -> /login, /logout
│   │   ├── api_auth_controller.py               # ApiAuthController -> /api/login, /api/logout, /api/me
│   │   ├── admin_controller.py                  # AdminController -> the admin panel under /admin (incl. /admin/mail)
│   │   ├── map_controller.py                    # MapController -> /map, /api/map
│   │   ├── ai_controller.py                     # AIController -> /api/ai/... (the AI assistant's endpoints)
│   │   ├── verify_controller.py                 # VerifyController -> /verify-email (the link in the mail, send again)
│   │   ├── password_reset_controller.py         # PasswordResetController -> /forgot-password, /reset-password
│   │   ├── account_controller.py                # AccountController -> the person's own pages under /me
│   │   ├── api_account_controller.py            # ApiAccountController -> /api/me/...
│   │   ├── api_admin_controller.py              # ApiAdminController -> /api/admin/...
│   │   ├── admin_registration_controller.py     # AdminRegistrationController -> /admin/registrations review queue
│   │   ├── api_register_controller.py           # ApiRegisterController -> /api/register and /api/admin/registrations
│   │   ├── announcement_controller.py           # AnnouncementController -> HTML pages under /announcements
│   │   ├── api_announcement_controller.py       # ApiAnnouncementController -> JSON under /api/announcements
│   │   ├── job_posting_controller.py            # JobPostingController -> HTML pages under /job-postings
│   │   ├── api_job_posting_controller.py        # ApiJobPostingController -> direct + nested JSON routes
│   │   ├── application_controller.py            # ApplicationController -> HTML pages under /applications
│   │   └── api_application_controller.py        # ApiApplicationController -> direct + nested (user, posting) JSON routes
│   ├── middleware/
│   │   ├── __init__.py
│   │   ├── auth.py                              # Auth middleware: signed-in user, role rules, 401/403
│   │   ├── logger.py                            # Logger: one terminal line per request
│   │   ├── not_found_guardian.py                # 404 guardian: reasons, redirect of invalid browser requests to /404
│   │   └── server_error_guardian.py             # 5xx guardian: 500/503 with a reason and an error id; writes logs/error.logs
│   ├── database/
│   │   ├── __init__.py
│   │   ├── connection.py                        # DB connection from DATABASE_URL
│   │   ├── stats.py                             # Read-only queries for the home page (counters, newest open postings, latest announcements)
│   │   ├── factories.py                         # UserFactory, AnnouncementFactory, JobPostingFactory (fake data)
│   │   └── seed.py                              # Seeder: inserts fake data into the tables
│   ├── models/
│   │   ├── __init__.py
│   │   ├── base.py                              # SQLAlchemy Base for all ORM models
│   │   ├── user.py                              # User ORM model, roles, schemas + CRUD on the users table
│   │   ├── registration.py                      # Registration rules by role, the document, the admin review
│   │   ├── session.py                           # Session ORM model (the sessions table)
│   │   ├── admin.py                             # Admin panel data: counts, role and status changes, sessions, audit log
│   │   ├── account.py                           # The signed-in person's own data (/me): profile, password, sessions, own rows
│   │   ├── geo.py                               # The map's data and the geo_places cache
│   │   ├── ai.py                                # AI usage log, answer cache, prompt context without personal data
│   │   ├── verification.py                      # Email tokens: verify the email, reset the password
│   │   ├── saved_posting.py                     # SavedPosting ORM model (the saved_postings table)
│   │   ├── profile.py                           # Public profile sections (experience, education, certificates) and CVs
│   │   ├── announcement.py                      # Announcement ORM model, schemas + CRUD on the announcements table
│   │   ├── job_posting.py                       # JobPosting ORM model, schemas, validation rules + functions
│   │   └── application.py                       # Application ORM model, schemas + functions
│   ├── views/
│   │   ├── __init__.py
│   │   ├── layout.py                            # Shared page skeleton: fonts, navbar, footer, motion script, helpers (render_page, page_hero, stat_tiles, ...)
│   │   ├── home_view.py                         # HTML for the home page
│   │   ├── user_view.py                         # HTML for user list/detail/edit pages
│   │   ├── register_view.py                     # HTML for /register (Turkish) and its page script
│   │   ├── login_view.py                        # HTML for /login (Turkish)
│   │   ├── map_view.py                          # HTML and MapLibre script for /map
│   │   ├── ai_view.py                           # The chat at the bottom right and the AI buttons on the pages
│   │   ├── password_reset_view.py               # HTML for /forgot-password and /reset-password
│   │   ├── admin_view.py                        # HTML for the admin panel
│   │   ├── account_view.py                      # HTML for the /me pages
│   │   ├── admin_registration_view.py           # HTML for the review queue
│   │   ├── announcement_view.py                 # HTML for announcement list/detail/edit pages
│   │   ├── job_posting_view.py                  # HTML for job posting list/detail/edit pages
│   │   ├── application_view.py                  # HTML for the application list page
│   │   └── error_view.py                        # HTML error pages: generic 404, 404 with a reason, 5xx
│   ├── static/
│   │   ├── app.css                              # The one stylesheet used by every page (tokens and components from DESIGN.md)
│   │   └── film/
│   │       ├── frames/                          # The home page scroll film (10 s, Google Flow): 1080/ and 720/, f001.webp ... f160.webp each
│   │       └── thumbs/                          # t01.webp ... t32.webp: campus pictures for the graduate album on /users
│   └── templates/                               # Page body of /about (the layout adds navbar and footer)
│       └── about.html
├── logs/                                        # error.logs (git ignored), written by the 5xx guardian
├── uploads/                                     # old local uploads (git ignored); files are in the database since migration 0016
├── migrations/                                  # Alembic migrations (database schema)
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       ├── 0001_create_users_and_announcements.py
│       ├── 0002_create_job_postings.py
│       ├── 0003_create_applications.py
│       └── 0004_job_posting_validation_rules.py
├── alembic.ini
├── Dockerfile                                   # One image: production by default (start.sh)
├── docker-compose.yml                           # Local development (code mounted, --reload)
├── docker-compose.prod.yml                      # Production on an own server (Coolify); not used by Render
├── start.sh                                     # Production start: migrations, then uvicorn
├── render.yaml                                  # Render blueprint (free web service; database on Neon; deploys when CI is green)
├── .github/workflows/ci.yml                     # CI: build, database, run, /api/health on every push
├── .dockerignore                                # Keeps .env, logs, uploads out of the image
├── requirements.txt
├── .env                                         # Real values (git ignored)
├── .env.example                                 # Template, committed to git
├── ddd.md                                       # Data Design Documentation
├── brand.md                                     # Brand Guide (logo, colours, type, components, tone)
├── DESIGN.md                                    # Design System (tokens, components, motion, prompts)
└── README.md
```

| Layer | Location | Responsibility |
| --- | --- | --- |
| **Model** | `app/models/` — SQLAlchemy ORM models (`User`, `Announcement`, `JobPosting`, `Application`, with the `User.job_postings` ↔ `JobPosting.posted_by` relationship and `Application` linking `User` and `JobPosting`), Pydantic schemas and the functions that read and write PostgreSQL | Defines the tables, their relationships and the rules of the data (each rule written once, here), e.g. a job posting needs a description or an application URL. Described in [ddd.md](ddd.md). |
| **View** | `app/views/` (`layout.py` holds the shared navbar and page skeleton; one file per resource; `error_view.py` for error pages), `app/templates/` (body of `/about`), `app/static/app.css` | Builds the HTML returned to the browser. For the JSON API routes, the JSON response itself is the "view" served to API clients (Postman, Swagger UI). |
| **Controller** | `app/controllers/` — two independent controllers per resource: `UserController` + `ApiUserController`, `AnnouncementController` + `ApiAnnouncementController`, `JobPostingController` + `ApiJobPostingController`, `ApplicationController` + `ApiApplicationController` | Each controller has its own methods and its own `APIRouter`. The plain controller serves HTML pages; the `Api...` controller serves JSON. `main.py` registers all the routers with `app.include_router(...)`. |
| **Middleware** | `app/middleware/` — logger, 404 guardian, 5xx guardian | Runs around every request, before and after the controller: logs it, and turns errors into answers with a reason (404) or an error id (5xx). See [Middleware](#middleware-the-request-pipeline). |

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `docker compose up` says `Bind for 0.0.0.0:5432 failed: port is already allocated` (or pages are slow and answer 503) | Another program or project on the computer already uses port 5432, so the `db` container cannot start on its network. | Set another host port in `.env`, e.g. `POSTGRES_PORT=5433`, then `docker compose up -d`. The app is not affected (it uses `db:5432` inside Docker); DBeaver/psql on the host use the new port. The same works for `API_PORT` if 8000 is taken. |
| Pages answer **503** "The database is not reachable" | The `db` container is stopped or not running correctly. | `docker compose ps` should show `db` as `healthy`; start it with `docker compose up -d`. The cause is also in `logs/error.logs`. |
| `open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified` | Docker Desktop is not running. | Start Docker Desktop and wait until it says it is running. |
| A page or route answers **500**, or the tables seem missing | On a fresh database the migrations have not run yet. | `docker compose exec api alembic upgrade head`, then optionally the seeder. |
| A change in `requirements.txt` or `Dockerfile` does not show | The image was built before the change. | `docker compose up -d --build`. (Changes under `app/` show at once: the folder is mounted and the server reloads.) |
| `docker compose up` starts the wrong app | Two projects in folders with the same name shared one Compose project name. | This project sets `name: alumni-fastapi` in `docker-compose.yml`, so its containers and images have their own names. |

## Progress

The system is built incrementally, one task (and one commit) at a time, following the course.

| Step | What was built |
| --- | --- |
| Setup | Public repository, README, FastAPI scaffold, Docker and Docker Compose. |
| Routing | First routes: `/`, `/hello`, `/hello/{name}`, `/sum/{a}/{b}`, `/about`; a home page and an about page. |
| HTTP methods and CRUD | `/api/health`; users CRUD in memory (`POST`, `GET`, `PUT`, `PATCH`, `DELETE`); Postman; Swagger at `/api/swagger`. |
| MVC | Architecture in the README; user model; two controllers per resource (pages and JSON API); views; announcements (model, two controllers, routes, management pages). |
| Database and ORM | Forgetting test; `ddd.md`; PostgreSQL service with a named volume; `.env` / `.env.example`; Alembic migrations; factories and seeding; the app moved from memory to the database (only the models changed). |
| Relational data and advanced routing | `job_postings` (one-to-many) and `applications` (many-to-many, join table, unique pair); ORM relationships; direct and nested routes; seeding job postings; pages for job postings and applications; one stylesheet and layout for the whole site. |
| **Latest session (2026-11-11): rules, middleware and errors** | Job posting validation rules decided in `ddd.md` and applied by migration `0004` (title ≤ 120 characters, required company and city, at least one of description and application URL); **logger** middleware; **404 guardian** (reasons); **5xx guardian** (500/503 with an error id, no traceback); **error log** in `logs/error.logs`; **generic 404 page** at `/404` with redirect of invalid browser requests; port conflict on 5432 solved with `POSTGRES_PORT` and documented in [Troubleshooting](#troubleshooting). |

## Status

Work in progress: built incrementally week by week.

### Decided, not built yet

| Item | State |
| --- | --- |
| **User roles** (`student`, `alumni`, `academic`, `staff`, `admin`) | **Built**: migration `0005`, role rules in the models (who may publish, post, apply), role badges and lists on the pages ([ddd.md §4.1.1](ddd.md#411-roles-and-permissions)). The permission table is enforced since the login task ([Authentication and authorization](#authentication-and-authorization)). |
| **Registration** | **Built** ([ddd.md §4.1.2](ddd.md#412-registration), migration `0006`): students sign up with their `@ogr.iu.edu.tr` address, academic and administrative staff with an `@istanbul.edu.tr` address, graduates with any email; everyone uploads a document and an admin approves the account at `/admin/registrations`. The first admin: `docker compose exec api python -m app.cli create-admin --name "..." --email ...`. |
| **AI assistant** | **Built** ([ddd.md §4.1.11](ddd.md#4111-ai-assistant), migration `0015`): Groq free tier; the career assistant at the bottom right, CV and posting match, cover letter and posting description drafts, translation, summary of applications; daily limit, cache, no personal data sent; admin AI part. |
| **Map (OpenStreetMap)** | **Built** ([ddd.md §4.1.10](ddd.md#4110-map-openstreetmap), migration `0014`): task 6, a second outside service; `/map` with graduates and open postings by city, geocoding cached in `geo_places`, admin Map part. |
| **Mailing, email verification, password reset** | **Built** ([ddd.md §4.1.9](ddd.md#419-email-verification-and-mailing), migrations `0012`, `0013`): Mailtrap integrated; verification link, decision, application, password reset and password changed emails; mail test in the admin panel; README [layers](#architecture-layers) and [outbound services](#outbound-services-mailing). |
| **Rejected registrations** | **Built** ([ddd.md §4.1.2](ddd.md#412-registration), migration `0011`): a status page after signing in, applying again (3 times at most), deletion after 30 days. |
| **Two languages (TR / EN)** | **Built** ([ddd.md §4.1.8](ddd.md#418-two-languages-tr--en)): a switch in the navbar; every page fully in Turkish or English. |
| **Public profile and CVs** | **Built** ([ddd.md §4.1.7](ddd.md#417-public-profile-and-cvs), migration `0010`): LinkedIn-style profile with experience, education, certificates and activity; a CV attached to applications. |
| **User-specific pages** | **Built** ([ddd.md §4.1.6](ddd.md#416-user-specific-pages-my-account), migration `0009`): `/me` overview, career profile, my applications, saved postings, my postings and received applications, my announcements, password and sessions. |
| **Dynamic navigation** | **Built** ([ddd.md §4.1.5](ddd.md#415-dynamic-navigation-menu-by-role)): the navbar changes with the role (`MENU` in `layout.py`). |
| **Admin panel** | **Built** ([ddd.md §4.1.4](ddd.md#414-admin-panel), migration `0008`): accounts and roles, suspension, content, sessions, audit log; the admin role was given to the student's account. |
| **Test accounts and one-click login** | **Removed** before going live (2026-12-09): the five test accounts were deleted and the `/dev-login` route, its buttons and the `DEV_LOGIN` setting are gone. |
| **Profile photos and the news feed** | **Built** ([ddd.md §4.1.12](ddd.md#4112-profile-photos-and-news-posts-with-pictures), migration `0017`): photos on `/me/profile`, shown on the users page, profiles and the navbar; announcements as a feed with pictures; the users page in sections with a link to the map. |
| **Deployment** | **Prepared** ([Deployment](#deployment-render--neon)): Render (free web service, `render.yaml`) with the database on Neon; uploaded files moved into the database (migration `0016`) because the free plan has no lasting disk. |
| **Login, logout and the auth middleware** | **Built** ([ddd.md §4.1.3](ddd.md#413-login-logout-and-the-auth-middleware), migration `0007`): sessions in the database, role rules on every request, the pages show only what each role may do. Still open: a page to end one's own sessions, throttling that survives a restart, CSRF tokens. |
