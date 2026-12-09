# Data Design Documentation (DDD)

> Back to [README.md](README.md)

This document describes the database design of the Alumni Tracking System. The tables below are created by the migrations in [section 7](#7-migrations), and the app reads and writes them through the models in `app/models/` (see [section 8](#8-from-in-memory-models-to-tables)).

> **Status:** all sixteen tables (`users`, `announcements`, `job_postings`, `applications`, `registration_documents`, `sessions`, `admin_audit`, `saved_postings`, `experiences`, `educations`, `certificates`, `cv_files`, `email_tokens`, `geo_places`, `ai_usage`, `ai_cache`) exist in the database: migrations `0001` to `0017` have been applied (`alembic current` shows `0017 (head)`). The app uses `users` and `announcements` for its pages and API, and has JSON routes for `job_postings` and `applications` (sections [8.2](#82-routes-direct-and-nested) and [8.3](#83-applications-models-and-routes)). On a fresh database, run `alembic upgrade head` first. The validation rules for job postings are in [section 4.3.1](#431-validation-rules-for-a-job-posting). **User roles** (`student`, `alumni`, `academic`, `staff`, `admin`) and the announcement author as a user are **applied** by migration `0005` ([section 4.1.1](#411-roles-and-permissions)); its permission table is enforced by the auth middleware. **Registration** (account status, password hash, role fields, the uploaded document and the admin review) is applied by migration `0006` ([section 4.1.2](#412-registration)); email verification is deferred. **Login, logout and the auth middleware** are applied by migration `0007` ([section 4.1.3](#413-login-logout-and-the-auth-middleware)); the **admin panel** with its audit log and the `suspended` status by migration `0008` ([section 4.1.4](#414-admin-panel)); the **user pages** (career profile, saved postings) by migration `0009` ([section 4.1.6](#416-user-specific-pages-my-account)); the **public profile** (experience, education, certificates) and **CVs** on applications by migration `0010` ([section 4.1.7](#417-public-profile-and-cvs)). Since migration `0016` the uploaded files themselves (CVs and registration documents) are stored in the database, in a `content` column of their row (sections 4.1.2 and 4.1.7).

## 1. Why a Database

The app first stored records in memory. The "forgetting test" showed the problem:

1. Create a user and an announcement.
2. Run `docker compose down` followed by `docker compose up`.
3. Check the records: both lists came back empty.

Restarting the container wiped the Python process's memory, so all data was lost. A database keeps data on disk, independent of the app process, so records survive restarts. After connecting the app to PostgreSQL, the same test passes: the records are still there after `down` and `up`.

## 2. Database Choice

| Decision | Choice | Reason |
| --- | --- | --- |
| DBMS | PostgreSQL 16 | Already defined as the `db` service in `docker-compose.yml`, with a persistent `pgdata` volume. |
| Connection | `DATABASE_URL=postgresql://USER:PASSWORD@db:5432/DB_NAME` | Passed to the `api` service as an environment variable. The real values live in `.env` (git ignored); `.env.example` is the committed template. See the Environment Variables section of the README. |
| Credentials | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Read from `.env` by `docker-compose.yml`, no longer hard-coded. They apply only when the `pgdata` volume is first created. |
| Access from Python | SQLAlchemy + psycopg2 | Both are already listed in `requirements.txt`. |
| Startup order | `db` healthcheck (`pg_isready`) + `depends_on: condition: service_healthy` | The `api` container starts only after PostgreSQL accepts connections, so the app never tries to connect to a database that is still booting. |
| Table creation | Alembic migrations (`migrations/`) | Tables are created by running `alembic upgrade head` inside the `api` container. See section 7. |
| Host port | `POSTGRES_PORT` in `.env` (default `5432`) | Only for tools on the host (DBeaver, psql on the host). The app always connects inside Docker to `db:5432`, so changing this port does not touch the app. If another project already uses 5432 on the same computer, the `db` container cannot join its network; set another port (e.g. `5433`). |
| Database unreachable | `503 Service Unavailable` | When the app cannot reach PostgreSQL (container stopped, not on the network), the 5xx guardian answers 503 with an error id instead of a raw error, and writes the cause to `logs/error.logs` (README, "5xx Guardian" and "Error Log"). |

## 3. Entities

The system has four entities:

- **User**: a person in the system. Until now always an MIS graduate (alumnus/alumna); with roles (section 4.1.1, planned) a user is a `student`, a graduate (`alumni`), an `academic`, administrative `staff` or an `admin`, and the role decides what they may do.
- **Announcement**: a news item or notice published to graduates (e.g. a graduation ceremony, an event).
- **Job Posting**: a job or internship offer shared with graduates, optionally posted by a registered user (e.g. an alumnus hiring at their company).
- **Application**: a graduate's application to one job posting. It links a user and a job posting and carries its own data (status, cover letter).

## 4. Tables

### 4.1 `users`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `SERIAL` | `PRIMARY KEY` | Auto-incremented identifier. |
| `name` | `VARCHAR(100)` | `NOT NULL` | Full name of the graduate. |
| `email` | `VARCHAR(255)` | `NOT NULL`, `UNIQUE` | Contact email. Unique so the same person cannot be registered twice. |
| `role` | `VARCHAR(20)` | `NOT NULL`, `DEFAULT 'alumni'`, `CHECK (role IN ('student', 'alumni', 'academic', 'staff', 'admin'))` | What the person is in the system (section 4.1.1). |
| `graduation_year` | `INTEGER` | nullable, `CHECK (graduation_year BETWEEN 1950 AND 2100)`; required for `student` and `alumni` (see below) | Year of graduation; the expected year for a student. Empty for academic and administrative staff who are not counted as graduates. |
| `department` | `VARCHAR(100)` | `NOT NULL` | Department graduated from, studying in, or working in. |
| `created_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP` | When the record was created. |
| `updated_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP` | When the record was last changed. |

| Constraint / Index | Rule | Reason |
| --- | --- | --- |
| `ck_users_role` | `role IN ('student', 'alumni', 'academic', 'staff', 'admin')` | Only the five roles of section 4.1.1. |
| `ck_users_graduation_year_by_role` | `role NOT IN ('student', 'alumni') OR graduation_year IS NOT NULL` | Students and graduates must have a year; the others may leave it empty. |
| `ix_users_role` | `role` | Lists filtered by role (`/api/users?role=staff`, the album of students and graduates). |

#### 4.1.1 Roles and permissions

> **Status:** applied. The task was given in class: *"Update ddd.md for users and their roles in the system."* The roles were decided here first (design first, as with the job posting rules in section 4.3.1); migration `0005` then changed the tables, and the models, the API, the pages and the seed follow them. The data rules at the end of this section are enforced; the permissions in Table 2 (who may do what) are enforced since the login and auth middleware tasks (section 4.1.3).

Until now every row of `users` was a graduate. The system has other people too: students looking for an internship, academics sharing a project position, the department office publishing announcements, and someone who runs the system. Each user gets **one role**.

**Table 1: Roles**

| Role | Who | `graduation_year` | Note |
| --- | --- | --- | --- |
| `student` | A current MIS student, looking for an internship or a first job | **Required** (expected year) | Becomes `alumni` after graduation |
| `alumni` | An MIS graduate | **Required** | The default role; the 21 existing users get it |
| `academic` | Academic staff: professors, research assistants | Optional | Manages their own postings and announcements |
| `staff` | Administrative staff: department office, career centre, dean's office, alumni association | Optional | Runs the system: users, all applications |
| `admin` | The person who runs the system | Optional | The only role that can give roles |

**Why one role per user (a column), not a `roles` table:** every permission below depends on a single role, so one value answers "may this user do this?"; a graduate who works in the department becomes `staff` and keeps their graduation year. A separate `roles` table with a join table (many roles per user) would only be needed if one person had to hold two roles with different rights at the same time, which the system does not need. The column also follows the pattern already used for `job_postings.employment_type` and `applications.status`: a short `VARCHAR` limited by a `CHECK`.

**Why `academic` is not `staff`:** both work for the department, but they do different things in the system. Administrative staff run it (add users, manage every application); academics only share their own opportunities (a TÜBİTAK project position, an assistantship, an internship, a seminar). Counting academics as `staff` would let them change applications to another academic's posting or edit user records; a separate role keeps them to *their own* postings and announcements.

**Table 2: Permissions**

✓ = allowed · **own** = only their own record · ✗ = not allowed

| Action | `student` | `alumni` | `academic` | `staff` | `admin` |
| --- | :-: | :-: | :-: | :-: | :-: |
| **Users** | | | | | |
| See the graduate album and the user list | ✓ | ✓ | ✓ | ✓ | ✓ |
| See other users' email addresses | ✗ | ✗ | ✓ | ✓ | ✓ |
| Edit their own profile | own career profile (4.1.6) | own career profile | own career profile | own career profile | ✓ |
| Add a user | ✗ | ✗ | ✗ | ✓ (students and graduates) | ✓ |
| Edit another user | ✗ | ✗ | ✗ | ✓ (students and graduates) | ✓ |
| Delete a user | ✗ | ✗ | ✗ | ✗ | ✓ |
| Give or change a role | ✗ | ✗ | ✗ | ✗ | ✓ |
| **Announcements** | | | | | |
| Read announcements | ✓ | ✓ | ✓ | ✓ | ✓ |
| Publish an announcement | ✗ | ✗ | ✓ (course, seminar, research) | ✓ | ✓ |
| Edit or delete an announcement | ✗ | ✗ | own | own | ✓ |
| **Job postings** | | | | | |
| See job postings | ✓ | ✓ | ✓ | ✓ | ✓ |
| Open a job posting | ✗ | ✓ (for their company) | ✓ (project, assistantship, internship) | ✓ (for the department) | ✓ |
| Edit, close or delete a job posting | ✗ | own | own | ✓ | ✓ |
| **Applications** | | | | | |
| Apply to a job posting | ✓ | ✓ | ✗ | ✗ | ✗ |
| Withdraw their application (`withdrawn`) | own | own | ✗ | ✗ | ✗ |
| See applications | own | own + those to their postings | those to their postings | ✓ | ✓ |
| Change an application's status (review, interview, accepted, rejected) | ✗ | those to their postings | those to their postings | ✓ | ✓ |
| Delete an application | ✗ | ✗ | ✗ | ✗ | ✓ |

Reasons: a **student** does not open postings (they are on the job-seeking side); **academic**, **staff** and **admin** do not apply (they are not looking for a job in this system); a **graduate** who opens a posting is the employer for it, so they manage the applications it receives; **deleting users and giving roles** cannot be undone or changes rights, so only `admin` does it. **Academics** see email addresses because contacting students and graduates (projects, references, internships) is part of their work.

**Change to `users`** (migration `0005`, applied):

| Column / constraint | Before `0005` | After `0005` |
| --- | --- | --- |
| `role` | (none) | `VARCHAR(20) NOT NULL DEFAULT 'alumni'`, `CHECK (role IN ('student', 'alumni', 'academic', 'staff', 'admin'))` (`ck_users_role`) |
| `graduation_year` | `NOT NULL` | Nullable; the `BETWEEN 1950 AND 2100` check stays |
| `ck_users_graduation_year_by_role` | (none) | `CHECK (role NOT IN ('student', 'alumni') OR graduation_year IS NOT NULL)`: students and graduates must have a year, the others may leave it empty |
| `ix_users_role` | (none) | Index on `role`, for lists filtered by role (`?role=staff`, the album shows graduates) |

Every existing user becomes `alumni` through the default, and every one of them has a graduation year, so both checks pass and no row changes otherwise.

**Announcement author: `author` becomes `author_id`** (closes the open decision in section 5)

Until `0005` the author of an announcement was free text typed into a box (`announcements.author`, e.g. "Department Office"). That had three problems:

1. **Roles cannot be checked:** anyone could type "Dean's Office" and publish; the system does not know who the author is.
2. **Inconsistent values:** the same office can be written as "Department Office", "Department office" or "Bölüm Sekreterliği".
3. **No link:** "all announcements of the career centre" cannot be queried reliably.

Decision (applied by `0005`): the announcement stores **who published it**, as a user: `author_id INTEGER REFERENCES users(id) ON DELETE SET NULL`. The author must have the role `academic`, `staff` or `admin`.

- Migration `0005` creates one `staff` user for each author name already in the table ("Department Office", "Career Center", "Dean's Office", "Alumni Association"), links the existing announcements to them, then drops the `author` text column. The pages still show "By Department Office": the name now comes from the user.
- `ON DELETE SET NULL`, as for `job_postings.posted_by_user_id`: deleting an account keeps its announcements (they are still useful) and the page shows them as "Department".
- `author_id` is nullable only for that case; a new announcement always has an author.
- Index `ix_announcements_author_id`, because PostgreSQL does not index foreign keys automatically.
- `downgrade()` puts the `author` text back, filled from the users' names, and drops `author_id`.

**Schema after `0005`** (only the changed tables; the full diagram is in section 5):

```mermaid
erDiagram
    USERS {
        int id PK
        varchar name
        varchar email UK
        varchar role "student | alumni | academic | staff | admin"
        int graduation_year "required for student and alumni"
        varchar department
        timestamp created_at
        timestamp updated_at
    }
    ANNOUNCEMENTS {
        int id PK
        varchar title
        text content
        int author_id FK
        timestamp created_at
        timestamp updated_at
    }
    USERS |o--o{ ANNOUNCEMENTS : "publishes"
    USERS |o--o{ JOB_POSTINGS : "posts"
    USERS ||--o{ APPLICATIONS : "applies"
```

```sql
CREATE TABLE users (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    email           VARCHAR(255) NOT NULL UNIQUE,
    role            VARCHAR(20)  NOT NULL DEFAULT 'alumni',
    graduation_year INTEGER      CHECK (graduation_year BETWEEN 1950 AND 2100),
    department      VARCHAR(100) NOT NULL,
    created_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_users_role
        CHECK (role IN ('student', 'alumni', 'academic', 'staff', 'admin')),
    CONSTRAINT ck_users_graduation_year_by_role
        CHECK (role NOT IN ('student', 'alumni') OR graduation_year IS NOT NULL)
);

CREATE INDEX ix_users_role ON users (role);

CREATE TABLE announcements (
    id         SERIAL PRIMARY KEY,
    title      VARCHAR(200) NOT NULL,
    content    TEXT         NOT NULL,
    author_id  INTEGER      REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX ix_announcements_author_id ON announcements (author_id);
```

**Where each rule lives**

| Rule | Where | State |
| --- | --- | --- |
| `role` is one of the five values; students and graduates have a year | Database (`CHECK`) and the user model (`UserCreate`; a PATCH is checked on the user as it will be) | Applied; refused with **422** |
| An announcement's author is `academic`, `staff` or `admin` | `require_role()` in the user model, called by the announcement model (a `CHECK` cannot look into another table) | Applied; refused with **422**, a missing author with **404** |
| A job posting's poster is not a `student` | Job posting model | Applied; refused with **422** |
| An applicant is a `student` or `alumni` | Application model | Applied; refused with **422** |
| Table 2 ("who may do what": own records, deleting, giving roles) | The auth middleware (by address and owner) and `app/policy.py` (what only the controller sees) | Applied with the login tasks, section 4.1.3 |

The refusals read like *"A staff member cannot apply to a job posting (allowed: student, graduate)"*. The pages offer only the accounts that fit: the author list of the announcement form shows academic, staff and admin accounts; the applicant lists show students and graduates; the "posted by" list leaves students out.

Tested on a temporary database before the real one: upgrade from `0004` with old-style rows (the three author names became three `staff` accounts and every announcement was linked to the right one), the two `CHECK`s refusing a student without a year and an unknown role, seeding on top (no duplicate office accounts), `downgrade` back to `0004` (author text restored, the office accounts removed) and `upgrade` again; `alembic check` reports no difference. Then the real database was upgraded: the 21 users became `alumni`, four office accounts were created and the ten announcements kept their authors. Through the API: a student without a year, an academic turned into a graduate without a year, an announcement by a graduate, a posting by a student and an application by staff were all refused with 422; the allowed versions were accepted.

The first four rules depend only on the data (the role of the user named in the request), so they can be enforced as soon as the column exists. Table 2 depends on *who is signed in*, which needs the login that a later task adds.

**How people get their role:** by registering, section 4.1.2.

#### 4.1.2 Registration

> **Status:** applied by migration `0006`. The task was given in class: *"Prepare register page and functionality with inputs what you want."* Login (signing in with the password) is a later task; **email verification (a confirmation link) is deliberately deferred to a later task** as well.

**Who registers how.** A person picks a role and proves it twice: with the address they register with, and with a document an `admin` looks at.

| Role | Email address | Document | Extra required fields |
| --- | --- | --- | --- |
| `student` | Must end with `@ogr.iu.edu.tr` (student address) | Student certificate (e-Devlet "Öğrenci Belgesi") | Student number, expected graduation year (this year or later), department |
| `alumni` | Any address (the student address is closed after graduation) | Graduation document or diploma | Graduation year (this year or earlier), department; student number optional |
| `academic` | Must end with `@istanbul.edu.tr` | Staff ID card or duty document | Academic title, department |
| `staff` | Must end with `@istanbul.edu.tr` | Staff ID card or duty document | Unit (department), position |
| `admin` | Cannot register | — | Created with `python -m app.cli create-admin`; later admins are given the role |

The two domains are settings (`STUDENT_EMAIL_DOMAIN`, `STAFF_EMAIL_DOMAIN` in `.env`), not code. Everyone also gives a name, an email, a password (at least 8 characters with a letter and a digit, typed twice) and the consent to the processing of their data (KVKK).

**Account status.** A registered account is `pending` until an `admin` reviews the document, then `active` or `rejected` (with the reason). Only `active` accounts are in the album, the lists and the forms, and only they may publish, post or apply (the data rules of section 4.1.1 also check the status). Users that existed before `0006` and the seeded ones are `active`.

```
register (+ document) ──► pending ──(admin approves)──► active
                                 └──(admin rejects)───► rejected (reason)
```

**Columns added to `users`** (all nullable or with a default, so existing rows are untouched):

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `status` | `VARCHAR(20)` | `NOT NULL`, `DEFAULT 'active'`, `CHECK (status IN ('pending', 'active', 'rejected'))` (`ck_users_status`), indexed (`ix_users_status`) | Where the account stands. |
| `password_hash` | `VARCHAR(255)` | nullable | The password as an `scrypt` hash with its own random salt (`scrypt$n$r$p$salt$hash`); the password itself is never stored. Empty for users that never registered (the login task lets them set one). Never returned by the API or shown on a page. |
| `student_number` | `VARCHAR(20)` | nullable, `UNIQUE` (`uq_users_student_number`) | Students (required) and graduates (optional). Digits only. |
| `title` | `VARCHAR(40)` | nullable | Academics: Prof. Dr., Doç. Dr., Dr. Öğr. Üyesi, Öğr. Gör., Arş. Gör. |
| `position` | `VARCHAR(100)` | nullable | Administrative staff: their duty (e.g. "Bölüm sekreteri"). |
| `consent_at` | `TIMESTAMP` | nullable | When the person accepted the data processing text at registration. |
| `reviewed_at` | `TIMESTAMP` | nullable | When an admin approved or rejected the account. |
| `reviewed_by_user_id` | `INTEGER` | nullable, `REFERENCES users(id) ON DELETE SET NULL` | The admin who reviewed it. **Empty until the login task**: without sign-in the system cannot know who pressed the button. |
| `rejection_reason` | `VARCHAR(300)` | nullable; `CHECK (status <> 'rejected' OR rejection_reason IS NOT NULL)` (`ck_users_rejection_reason`) | Shown to the person; a rejection always says why. |

The fields that only some roles need (student number, title, position, the year rules) are checked by the registration model, because a `CHECK` would also have to accept the rows that existed before registration did.

**New table `registration_documents`** (the uploaded proof, one per registration):

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `SERIAL` | `PRIMARY KEY` | |
| `user_id` | `INTEGER` | `NOT NULL`, `UNIQUE`, `REFERENCES users(id) ON DELETE CASCADE` | The registration it proves. Deleting the user deletes the record and, since `0016`, the file with it. |
| `original_name` | `VARCHAR(255)` | `NOT NULL` | File name as uploaded, only for showing. |
| `stored_name` | `VARCHAR(64)` | `NOT NULL`, `UNIQUE` | Random name (`<uuid>.<ext>`), never built from user input. It was the name on disk until `0016`. |
| `content_type` | `VARCHAR(40)` | `NOT NULL`, `CHECK (content_type IN ('application/pdf', 'image/jpeg', 'image/png'))` | Decided from the file's first bytes, not from what the browser says. |
| `size_bytes` | `INTEGER` | `NOT NULL`, `CHECK (size_bytes BETWEEN 1 AND 5242880)` | At most 5 MB. |
| `uploaded_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP` | |
| `file_deleted_at` | `TIMESTAMP` | nullable | When the file was removed (after the review). |
| `content` | `BYTEA` | nullable (migration `0016`) | The file itself. Set to `NULL` together with `file_deleted_at` after the review. |

**Where the files live.** In the database, in `registration_documents.content` (migration `0016`; before that in `uploads/registration/`). The live site's free hosting (Render) has no lasting disk: a file written there is lost when the service restarts, so the bytes moved into the row. No URL serves them except the review page. **After the review the file is deleted** (KVKK: the document is not needed any more); the row stays, so the record of *which* document was checked remains.

**Pages and API**

| Route | What it does |
| --- | --- |
| `GET /register` | The registration page (Turkish, public): role cards, the fields of the chosen role, the document and the consent. |
| `POST /register` | Checks everything; on success creates a `pending` account and its document and redirects to `/register/done`; otherwise shows the form again with a message under each wrong field, keeping what was typed (not the passwords, and the file must be chosen again). |
| `GET /register/done` | "Your application was received" with the next steps. |
| `GET /admin/registrations` | Review queue (English, management): pending accounts with their role fields and document; Approve, or Reject with a reason. |
| `GET /admin/registrations/{user_id}/document` | Opens the document (only while it exists). |
| `POST /admin/registrations/{user_id}/approve` · `/reject` | Decide; the file is deleted afterwards. |
| `POST /api/register` | The same registration as JSON-answering multipart: `201` with the new account (no hash), `409` if the email or student number is taken, `422` with the reason otherwise. |
| `GET /api/admin/registrations` · `POST .../{user_id}/approve` · `POST .../{user_id}/reject` | The review queue as JSON. |

**Tested** (end to end, through the page and the API, everything removed afterwards): a student with a gmail address, a student year in the past, a missing student number, a weak password, two different passwords, no consent, no document, a text file named `.pdf`, a 5.3 MB file, an academic with a gmail address or without a title, staff without a position, a graduate year in the future and no role were all refused with the right message under the right field; a correct student registration redirected to `/register/done`; the same email (422 on the page, 409 on the API) and the same student number were refused; `admin` cannot register. The pending accounts were not in `/api/users` and could not apply (*"This account is pending, so it cannot apply to a job posting yet"*); the password was stored as `scrypt$16384$8$1$...`; the review queue listed them without any password field; the document opened as `application/pdf`; approving made the student active and removed the file (the document link then answers 404, a second approval 409); a rejection without a reason was refused and one with a reason stored it; deleting an account removed its file. Turkish names (`Şükrü Çağlayan Öztürk`) are stored as typed. `create-admin` made an admin whose password `verify_password` accepts (and a wrong one it refuses); a second one with the same email was refused.

**Rejected registrations: the status page, applying again, deletion after 30 days** (migration `0011`).

- **What a person sees.** Signing in with the right password while the account is `pending` or `rejected` does not open a session; it shows the **application status page**, in the same steps as the page after registering. For `pending`: received ✓, *an admin is checking your document* (highlighted), then sign in. For `rejected`: received ✓, *your application was rejected* with **the reason** and the decision date, how many applications are left, and a **Correct your details and apply again** button that opens `/register` with the email and role filled in. A wrong password still gets the usual "wrong email or password" (the page never says whether an account exists).
- **Applying again.** Registering with the email of a rejected account (and the right role domain) updates that same account with the new details, password and document: back to `pending`, the old reason and decision cleared, `application_count` + 1. **At most 3 applications** in all: after the third rejection the page says no more applications are possible, and `/register` answers *this email was used for 3 applications*. While an application is pending, the same email gets *an application is already being reviewed*. The person's own student number is not counted as taken.
- **Deleted after 30 days.** A rejected account that does not apply again within 30 days of the decision is deleted (KVKK: personal data is not kept longer than needed), together with its document record. This runs when the app starts, whenever the admin panel's overview or registrations page opens, before every registration (so the email is free again), and by `python -m app.cli purge-rejected`. Each deletion is written to the audit log as *rejected_purged* by **System**.
- **Admin panel.** The Registrations part lists **Recently rejected** accounts below the queue: the reason and decision date, applications used (*n / 3*), days left before deletion, and **Delete now**.

| Change | Type | Rule |
| --- | --- | --- |
| `users.application_count` | `INTEGER NOT NULL DEFAULT 1` | `ck_users_application_count`: 1 to 3. Existing accounts get 1. |

| Route | What it does |
| --- | --- |
| `POST /login` (pending or rejected, right password) | The status page (403, no session). |
| `GET /register?email=…&role=…` | The form with the email and role filled in (the "apply again" button). |
| `GET /register/done?n=2` | "Received", saying which application it is. |

**Tested** (end to end with a throwaway student account, removed afterwards): signing in while pending showed the status page with the review step highlighted and no session cookie; after a rejection it showed the reason, "2 applications left" and the apply-again link, in Turkish and in English; a wrong password still got the usual message. The form opened with the email filled in; the second application went through as *application 2* (`pending`, count 2, the old reason cleared, a new document); registering again while pending was refused; after the third rejection the page said all applications were used and a fourth registration was refused. The admin saw the list with *3 / 3* and the days left. With the decision moved 31 days back, `purge-rejected` deleted the account and the audit log showed *System: … rejected more than 30 days ago*; the email could register again at once.

**Not in this task (written down so they are not forgotten):** email verification with a confirmation link (deferred here, **built in section 4.1.9**); matching students and graduates against department lists, and e-Devlet barcode checks (discussed as later improvements). Signing in and protecting the review page came with the next two tasks (section 4.1.3).

#### 4.1.3 Login, logout and the auth middleware

> **Status:** applied by migration `0007`. Two tasks given in class: *"Login and logout"* and *"Auth middleware"*.

**Login.** `/login` (Turkish, public) asks for the email and the password; "Beni hatırla" (remember me) keeps the session for 30 days instead of 12 hours. The answer never tells *which* of the two was wrong ("E-posta ya da şifre hatalı"), so the page cannot be used to find out who has an account. Only `active` accounts sign in; a `pending` account is told it is waiting for approval, a `rejected` one sees the reason. Users that existed before registration have no password; an admin gives them one with `python -m app.cli set-password --email ...`. After five wrong passwords for one email within 15 minutes, that email is refused for the rest of the 15 minutes (**429**); the counter lives in the app's memory, so a restart resets it.

**Sessions are stored in the database** (not in a signed cookie), so logging out, deleting a user or an admin ending a session takes effect at once.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `SERIAL` | `PRIMARY KEY` | |
| `user_id` | `INTEGER` | `NOT NULL`, `REFERENCES users(id) ON DELETE CASCADE`, indexed (`ix_sessions_user_id`) | Whose session. Deleting the user ends their sessions. |
| `token_hash` | `CHAR(64)` | `NOT NULL`, `UNIQUE` (`uq_sessions_token_hash`) | SHA-256 of the cookie's random token (`secrets.token_urlsafe(32)`). The token itself is never stored, so a copy of the table cannot be used to sign in. |
| `created_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP` | |
| `expires_at` | `TIMESTAMP` | `NOT NULL`, indexed (`ix_sessions_expires_at`) | 12 hours, or 30 days with "remember me". Expired rows are ignored and removed when the user signs in again. |
| `last_seen_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP` | Updated at most once a minute. |
| `user_agent` | `VARCHAR(200)` | nullable | The browser, to recognise one's own sessions later. |

And `users.last_login_at TIMESTAMP` (nullable): when the user last signed in. (The career profile columns and `saved_postings` come with section 4.1.6.)

**The cookie** is `alumni_session`: `HttpOnly` (scripts cannot read it), `SameSite=Lax` (another site cannot send a form with it), `Path=/`, `Secure` when `SESSION_COOKIE_SECURE=1` (set it once the site runs on HTTPS). **Logout** (`POST /logout`, a button, not a link, so a page cannot log you out by loading an image) deletes the session row and the cookie.

**The auth middleware** (`app/middleware/auth.py`) runs on every request, inside the error guardians:

1. It reads the cookie, finds the session (not expired) and its user, and lets only `active` users through as signed in; the user is then available to the controllers and the layout (navbar) for that request.
2. It checks the address against the rules below, from the first match. A guest who needs to sign in is sent to `/login?next=...` (pages) or answered **401** (API); a signed-in user without the right gets **403** with a page or JSON that says which roles may.

| Who may | Routes |
| --- | --- |
| Everyone, signed in or not | `/`, `/about`, `/login`, `/register`, `/register/done`, `/404`, `/static/*`, `/api/health`, `/api/login`, `/api/register`, the API docs (`/docs`, `/api/swagger`, `/openapi.json`), the course's demo routes (`/hello`, `/sum`) |
| `admin` | `/admin/*`, `/api/admin/*`; deleting a user |
| `staff`, `admin` | Editing a user (`staff` only students and graduates); only `admin` changes a role (checked by the controller). The user themself no longer edits these details since 4.1.6: they were checked at registration; the person changes their career profile on `/me/profile`. |
| `staff`, `admin` | Adding a user |
| `academic`, `staff`, `admin` | Publishing an announcement; editing or deleting one: its author or `admin` |
| Everyone but `student` | Opening a job posting; editing, closing or deleting one: its poster, `staff` or `admin` |
| `student`, `alumni` | Applying; the applicant is always the signed-in user |
| The posting's owner, `staff`, `admin`; the applicant only to withdraw | Changing an application's status |
| `admin` | Deleting an application |
| Any signed-in user | Every other page and API route (lists and details) |

What the controllers add, because only they know the record or the body: the author of a new announcement, the poster of a new job posting and the applicant are the signed-in user (an `admin` may choose another; `staff` may post for the department); an applicant may only set `withdrawn`; only an `admin` changes a role. Students and graduates do not see other users' email addresses (Table 2). Lists of applications show students and graduates only their own and those to their postings.

**Tested** (end to end through the pages and the API, with an admin, a graduate, a student, an academic and a staff account; everything restored afterwards): guests reach the public pages, are sent from `/users` to `/login?next=/users`, get 401 from `/api/users` and still the 404 page for an unknown address; the guest navbar shows only Home, About and API Docs. A wrong password and an unknown email get the same message; `next=//evil.com` goes to `/` while `next=/job-postings` goes there; the cookie is `HttpOnly; SameSite=lax; Path=/` and the database holds a 64-character hash. A graduate sees other users' emails hidden, cannot publish (403) or open the admin page (403), opens a posting that stays theirs even when the request names another poster, cannot edit someone else's posting (403) or hand theirs over (403). A student cannot open a posting (403), applies as themself whatever `user_id` says, cannot accept their own application (403) but can withdraw it; the posting's owner moves it to interview; the student sees only their own application and cannot delete it (403). An academic publishes as themself and cannot edit another's announcement (403); staff edit a student but not an academic, cannot change a role or delete a user (403). The admin reaches the review page and sees "Approvals". A pending account cannot sign in (403) and its old session stops working at once (401); the sixth try after five wrong passwords is refused (429); logout ends the session and `/users` sends to the login page again.

**Still open:** a page to see and end one's own sessions (an admin can end anyone's, section 4.1.4); throttling that survives a restart; CSRF tokens (the `SameSite=Lax` cookie already stops cross-site form posts); email verification (deferred).

#### 4.1.4 Admin panel

> **Status:** applied by migration `0008`. The task was given in class: *"Create Admin panel → assign admin role to you → access panel and manipulate the data."*

**The panel** lives under `/admin` (only `admin`, by the auth middleware's first rule) and has six parts, with the same left-hand menu:

| Part | Address | What the admin does there |
| --- | --- | --- |
| Overview | `/admin` | Counts (users by role and status, pending registrations, open postings, applications, active sessions) and the latest actions of the log. |
| Users | `/admin/users` | Every account in every status, with a filter by role, status and text. Change the **role**, **suspend** or **reactivate** an account, end its sessions, delete it. |
| Registrations | `/admin/registrations` | The review queue of section 4.1.2. |
| Content | `/admin/content` | Every announcement, job posting and application in one place: open or close a posting, set an application's status, delete any of them; edit through their own pages. |
| Sessions | `/admin/sessions` | Who is signed in, since when, from which browser; end a session. |
| Audit log | `/admin/audit` | Every change made in the panel: who, what, when. |

**Rules that protect the system from its admins:** an admin cannot change their own role, suspend or delete themself, and the **last active admin** cannot lose the role or be suspended (otherwise nobody could reach the panel any more). A role change and a suspension end the account's sessions, so the new rights apply at once.

**New status `suspended`.** An admin can close an account without deleting its data: it cannot sign in, its sessions end, and it is left out of the lists like a pending one. `ck_users_status` becomes `status IN ('pending', 'active', 'rejected', 'suspended')`; reactivating sets `active` again.

**New table `admin_audit`** (one row per change made in the panel, kept even if the admin or the target is deleted):

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `SERIAL` | `PRIMARY KEY` | |
| `admin_user_id` | `INTEGER` | `REFERENCES users(id) ON DELETE SET NULL` | Who did it; empty if that account was deleted later (the name is kept in `admin_name`). |
| `admin_name` | `VARCHAR(100)` | `NOT NULL` | The admin's name at the time. |
| `action` | `VARCHAR(40)` | `NOT NULL` | e.g. `role_changed`, `user_suspended`, `user_reactivated`, `user_deleted`, `sessions_ended`, `registration_approved`, `registration_rejected`, `posting_closed`, `posting_opened`, `application_status`, `announcement_deleted`, `posting_deleted`, `application_deleted`. |
| `target_type` | `VARCHAR(30)` | `NOT NULL` | `user`, `announcement`, `job_posting`, `application`, `session`. |
| `target_id` | `INTEGER` | nullable | The record's id (no foreign key: the record may be deleted, the log stays). |
| `details` | `VARCHAR(300)` | nullable | A short sentence, e.g. "alumni → admin". |
| `created_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP`, indexed (`ix_admin_audit_created_at`) | |

**Assigning the admin role to the student (the task's second step):** done in the panel by an admin, on the student's own account (user #21): Users → role `admin`. The change is in the audit log. The account still needs a password to sign in (`python -m app.cli set-password`), which only its owner should choose.

**Test accounts and one-click login (removed on 2026-12-09, before going live; the accounts were deleted and the route, buttons and `DEV_LOGIN` setting are gone; no schema change).** With `DEV_LOGIN=1` in the local `.env` (default `0`), the login page shows one button per role (admin, academic, student, staff, graduate) that signs in as that role's test account at once, through `POST /dev-login/{role}`; with `0` the route does not exist and the buttons are not shown. The accounts (`test.admin@istanbul.edu.tr`, `test.akademisyen@istanbul.edu.tr`, `test.ogrenci@ogr.iu.edu.tr`, `test.personel@istanbul.edu.tr`, `test.mezun@example.com`) have no password and are made by `python -m app.cli create-test-users` and removed by `python -m app.cli delete-test-users`. **To be removed when testing is over; never on a server others can reach.** This is data, not a schema change.

**Done and tested** (task 5, end to end): the five one-click logins sign in as admin, academic, student, staff and graduate (an unknown role answers 404); student, graduate, academic and staff get 403 on `/admin`, the admin reaches all six parts and sees "Admin" in the navbar. **The admin role was assigned to the student's own account** (`Umut Korkmaz`, #21) in Users; the audit log shows *role_changed · user #21 · Umut Korkmaz: Graduate → Admin*. Changing one's own role, suspending or deleting oneself were refused with a reason; giving an academic without a year the student role was refused (422). Suspending the test student ended its open session at once (401) and reactivating it worked. A posting was closed and opened again, a student's application was moved to *interview* and deleted, an academic's announcement was deleted, the staff account's sessions were ended (its session then answered 401). Every one of these changes is in the audit log with the test admin's name.

#### 4.1.5 Dynamic navigation (menu by role)

The navbar is built per request from the signed-in user's role: `MENU` and `menu_for(role)` in `app/views/layout.py`. One table, one row per link (address, label, who sees it, label per role). No database change.

| Link | Guest | Student | Graduate | Academic | Staff | Admin |
| --- | :-: | :-: | :-: | :-: | :-: | :-: |
| Home | yes | yes | yes | yes | yes | yes |
| About | yes | footer | footer | footer | footer | footer |
| Users | - | "Graduates" | "Graduates" | yes | yes | yes |
| Announcements | - | yes | yes | yes | yes | yes |
| Job Postings | - | yes | yes | yes | yes | yes |
| Applications (`/applications`) | - | - | - | yes | yes | yes |
| My Applications (`/me/applications`, 4.1.6) | - | yes | yes | - | - | - |
| API Docs | footer | footer | footer | footer | footer | footer |
| Admin panel | - | - | - | - | - | yes |

Hiding a link is only convenience: the auth middleware (4.1.3) still decides what each role may open. The right end of the bar shows the person's name and role, a link to their own area `/me` (4.1.6), or Login and Register for a guest. **Tested:** the menu of a guest and of each of the five roles was read from the live pages (above table); the Admin link is highlighted on every `/admin` page. (Since 4.1.8 About and API Docs are in the footer, to make room for the TR | EN switch.)

#### 4.1.6 User-specific pages (My account)

Every signed-in person has their own area under `/me`, reached from the name pill at the right of the navbar. A left menu shows only the parts that fit the role (the same idea as the navbar, 4.1.5). Everything there works on the signed-in account only: no other account's id is taken from the address or the form, and every query is limited to the person's own rows.

| Page | Who | What it does |
| --- | --- | --- |
| `/me` Overview | everyone | Numbers for the role (applications, interviews, saved postings; open postings and applications waiting for a decision; announcements; registrations to review for an admin), shortcuts, how complete the career profile is, and open postings the person has not applied to or saved yet. |
| `/me/profile` | everyone | The account details checked at registration (name, email, role, department, year, student number, title, position), read only, and the **career profile** the person fills in: company, job title, city, LinkedIn address, a short "about you". The career profile shows on the public profile (`/users/{id}`), so the department can follow where graduates work. |
| `/me/applications` | student, graduate | Every application with its status, the posting and its poster; counts per status. The letter can be changed while the application is `submitted`; it can be withdrawn until a decision is made. |
| `/me/saved` | student, graduate | Postings kept with **Save** on a posting's page: open or closed, the deadline, whether the person has applied. |
| `/me/postings` | graduate, academic, staff, admin | The person's postings with applications counted (waiting, interview, accepted); close or open one. Below, **applications received**: the person decides (submitted, under review, interview, accepted, rejected). Staff and admins also see the department's postings (no poster), which they manage. |
| `/me/announcements` | academic, staff, admin | The person's announcements, with edit and delete. |
| `/me/security` | everyone | Change the password (current password, then a new one by the registration rule); an account without a password yet (made by an admin or the CLI) sets its first one. Changing it signs out every other session. The list of browsers signed in, with sign-out per session or for all others. Deleting the account with the password (not for an admin: another admin removes it in the panel). |

The same data as JSON under `/api/me/...` (`ApiMyAccount` tag): `GET/PATCH /api/me/profile`, `GET /api/me/applications`, `POST /api/me/applications/{id}/withdraw`, `GET /api/me/saved`, `PUT/DELETE /api/me/saved/{posting_id}`, `GET /api/me/postings`, `GET /api/me/received`, `GET /api/me/announcements`, `GET /api/me/sessions`, `POST /api/me/password`.

**Why the account details are read only here.** They were checked against the uploaded document when an admin approved the registration (4.1.2). Changing the name or the graduation year should go through someone who can check it again: staff (for students and graduates) or an admin, on the user's edit page. So the user's own **Edit** on `/users/{id}/edit` (and `PUT/PATCH /api/users/{id}` on themself) was closed: it answers 403 for the person, and their profile page shows *My account* instead of *Edit*.

**Database change (migration `0009`).**

| Change | Type | Rule |
| --- | --- | --- |
| `users.company` | `VARCHAR(150)` NULL | Career profile. |
| `users.job_title` | `VARCHAR(120)` NULL | Career profile. |
| `users.city` | `VARCHAR(100)` NULL | Career profile. |
| `users.linkedin_url` | `VARCHAR(300)` NULL | `ck_users_linkedin_url_https`: empty or starting with `https://`; the app also requires a `linkedin.com` address. |
| `users.bio` | `VARCHAR(500)` NULL | Career profile ("about you"). |
| `saved_postings` | new table | `user_id` (FK `users`, `ON DELETE CASCADE`) and `job_posting_id` (FK `job_postings`, `ON DELETE CASCADE`), together the primary key (a posting is saved once), `created_at`; `ix_saved_postings_job_posting_id`. |

Deleting an account removes its applications and saved postings; its job postings and announcements stay, shown as the department's (`ON DELETE SET NULL`, as before).

**Done and tested** (task 7, end to end, with the test accounts): a guest is sent to `/login?next=/me` (API: 401). The left menu of each role is as in the table; the parts a role does not have answer 403 (e.g. a student on `/me/postings`, staff on `/me/saved`). A graduate saved a career profile, which appeared on the public profile; a non-LinkedIn address was refused (422); a `name` sent with the profile form was ignored. A student saved a posting (the button turned to *Saved*), applied, changed the letter, was invited to an interview by staff (the department's posting) and saw *Next step: interviews* on the overview; the letter was then locked; the student withdrew, after which staff could not decide any more. Staff could not set `withdrawn`; an academic could not decide on or close another person's posting; another account could not withdraw the student's application (404). A graduate published, saw and closed their own posting. Password: a weak or mismatched one and a wrong current password were refused; a first password was set without a current one; changing it signed out the other three sessions while this one stayed; signing in with the new password worked. An admin could not delete their own account here, and a wrong password stopped a deletion. `alembic check` is clean after `0009`.

#### 4.1.7 Public profile and CVs

Every member has a **public profile** at `/users/{id}`, built the way a LinkedIn profile is: a header with the name, the role and class, a headline (job title at company, or the current job from the experience list) and the city; then **About**, **Experience**, **Education** and **Certificates** as timelines; on the side the account details and the person's **activity** here (their latest job postings and announcements). Every signed-in member sees it; guests do not (the `/users` pages need signing in, 4.1.3). The email follows the usual rule (hidden from students and graduates). The person fills it in on `/me/profile`, under *Your story*: add, edit and delete each entry in place.

Students and graduates keep a **CV** (one PDF) on `/me/profile`, and choose on a posting's apply form: *my saved CV*, *upload a PDF* (which also becomes the saved CV) or *no CV*. The application keeps the CV it was sent with, even when the person later replaces or removes theirs.

| Who opens a CV (`GET /cv/{id}`) | |
| --- | --- |
| The CV's owner | always |
| Staff and admins | always (they manage applications) |
| The poster of a job posting | only a CV sent with an application to that posting |
| Anyone else | 404, so the CV's existence is not revealed; a guest is sent to the login page |

A CV must start with the PDF signature (`%PDF-`, checked on the bytes, not the name) and be at most 5 MB. It is stored in `cv_files.content` (migration `0016`; before that under `uploads/cv/`), with a random `stored_name`, and served with its cleaned original name, `inline`, `nosniff` and `no-store`. A replaced CV that no application points to is deleted (row and file) at the person's next CV change; deleting an account deletes its CVs (`ON DELETE CASCADE`, the file is in the row).

**Database change (migration `0010`).**

| Table | Columns | Rules |
| --- | --- | --- |
| `experiences` | `id`, `user_id`, `title` (120), `company` (150), `city` (100, NULL), `start_date` DATE, `end_date` DATE NULL (empty: works there now), `description` (1000, NULL) | `ck_experiences_dates`: the end is not before the start; the app also refuses a start in the future. |
| `educations` | `id`, `user_id`, `school` (150), `degree` (100, NULL), `field` (150, NULL), `start_year`, `end_year` NULL (still studying), `description` (1000, NULL) | `ck_educations_years`: 1950 to 2100, the end not before the start. |
| `certificates` | `id`, `user_id`, `name` (150), `issuer` (150), `issued_on` DATE NULL, `credential_url` (300, NULL) | `ck_certificates_credential_url_https`: empty or `https://`. |
| `cv_files` | `id`, `user_id`, `original_name` (200), `stored_name` (80), `size_bytes`, `uploaded_at`, `replaced_at` NULL (NULL = the current CV), `content` BYTEA NULL (the PDF, added by `0016`) | `uq_cv_files_stored_name`. |
| `applications.cv_file_id` | INTEGER NULL | FK to `cv_files`, `ON DELETE SET NULL`: the CV sent with the application. |

Each `user_id` is a foreign key to `users` with `ON DELETE CASCADE` and an index `ix_<table>_user_id`. Months are entered as `YYYY-MM` and stored as the first day of the month.

API: `GET /api/users/{id}/profile` (user, sections, activity); `POST /api/me/profile/{experiences|educations|certificates}`, `PUT` and `DELETE /api/me/profile/{kind}/{id}`; `GET`, `POST` (multipart field `cv`) and `DELETE /api/me/cv`; `GET /api/cv/{id}`.

**Done and tested** (end to end with the test accounts): a graduate added a current and a past job, an education and a certificate; an end before the start, a missing title and an `http://` credential link were refused with the reason; the student saw all of it on the graduate's public profile (headline from the profile, four timeline entries) and through the API, while a guest was sent to login. The student could neither edit nor delete the graduate's entries (404). Staff could not upload a CV (403); a file that is not a PDF was refused; the student uploaded a CV and opened it (200, `application/pdf`), while a graduate not involved got 404. The student applied to the graduate's posting with the saved CV: the poster could then open it from *Applications received*, staff could too, an academic could not (404). After the student replaced the CV, the poster still opened the one sent with the application. Removing the CV and deleting the posting left no file behind. Turkish letters are stored as UTF-8 (checked on the bytes).

#### 4.1.8 Two languages (TR | EN)

Every page can be read **entirely in Turkish or entirely in English**. A **TR | EN** switch sits at the right of the navbar, next to the account; the choice is kept in a `lang` cookie for a year (`GET /lang/tr` or `/lang/en`, which goes back to the page the visitor was on, only within this site). Without a choice the site is in **Turkish**. No database change: the choice is a cookie, not a column.

| Part | What it does |
| --- | --- |
| `app/middleware/language.py` | Outermost middleware: reads the cookie (`tr` or `en`, anything else counts as `tr`) into a context variable, so even error pages are in the right language. |
| `app/controllers/language_controller.py` | `GET /lang/{tr\|en}`: sets the cookie and redirects back. Public. |
| `app/i18n.py` | `render_page` passes every finished page through `translate_html`: each piece of text between tags, and `placeholder`, `title`, `aria-label`, `alt` and `confirm('…')` texts, is looked up in the catalogue and replaced. `<html lang>` follows the language, so capitals write İ in Turkish. |
| `app/i18n_catalog.py` | The catalogue: English → Turkish for the pages written in English, Turkish → English for those written in Turkish (home, about, login, register). Headings with one gold `<em>` word are translated whole; sentences with a number or a name (e.g. "3 postings", "Suspend Ayşe Yılmaz?") are matched by patterns; texts like "Company · City · Contract" are translated piece by piece. The login and registration messages, which already existed in both languages, are added from `app/auth.py` and `app/models/registration.py`. |

Texts that a page script shows later (the label for the chosen role, *Show / Hide* on the password, the chosen document's hint) wait in `data-t-*`, `data-label-*` and `data-doc-*` attributes and are translated with the page.

**What is not translated, on purpose:** what people type (names, departments, posting titles, announcements, cover letters, profile entries) stays as written, since it is not in the catalogue and text areas are skipped; the JSON API and Swagger stay in English (they are for developers).

With the switch the navbar got one more item, so **About and API Docs moved to the footer** for signed-in users (guests still see About in the bar, section 4.1.5); between 721 and 1023 px wide the links take a second row.

**Done and tested:** a script opened 123 page and role combinations (every page for guests and the five roles, forms, edit pages, the 403 and 404 pages) in each language and listed every text still in the other language: in Turkish, nothing but people's own data and code names is left in English; in English, nothing but people's own data (Turkish names, departments, academic titles) is left in Turkish. A static scan of every string in the views and controllers checked the texts only some states show (refusals, flash messages). The navbar was measured for a guest, a student, an academic and an admin in both languages at 1920, 1440, 1280, 1100, 1024 and 901 px: every link shows. All earlier end-to-end tests (sections 4.1.6 and 4.1.7) pass again; messages after an action appear in the chosen language (e.g. *Kaydedilmedi: Başlık zorunlu.*).

#### 4.1.9 Email verification and mailing

> **Status:** applied by migrations `0012` and `0013`. The tasks were given in class: *"Update readme.md: layers, out services: mailing"*, *"register mailtrap.io"*, then *"integrate mailtrap"*, *"mail test in admin panel"* and *"apply mail sending to register and reset password"*. The instructor asked to try **Mailtrap Email Live Sending** first and fall back to the Sandbox if it does not work; Live Sending works (with Mailtrap's demo domain), so it is used.

**The mailing service.** The app sends email through an outside SMTP service (README: *Outbound services: Mailing*). Two modules form the **service layer** (`app/services/`): `notifications.py` decides which mail goes to whom and writes it (Turkish with a short English version, one plain HTML layout plus a text version); `mailer.py` sends it over SMTP with STARTTLS on a background thread, so no page waits for the mail server and a failure never breaks a request. The models call the notification service right after a change is saved, so the pages, the API and the admin panel all send the same mails.

| Event | To | Mail (`kind` in the log) |
| --- | --- | --- |
| Registration, or applying again | the person | `verify_email`: single-use link, 48 hours; `registration_received` without a link when the email is already verified |
| "Send the link again" | the person | `verify_email`: a new link (at most 1 a minute and 5 a day per account; the answer is the same for unknown emails) |
| Registration approved / rejected | the person | `registration_approved` / `registration_rejected` (reason, applications left, apply-again link) |
| New application | the posting's poster | `application_received` (none for a department posting) |
| Status changed by the poster, staff or an admin | the applicant | `application_status` |
| Withdrawn by the applicant | the poster | `application_withdrawn` |
| "Forgot my password" | the account's owner (active accounts) | `password_reset`: a single-use link, 1 hour (at most 1 a minute, 5 a day; the same answer for unknown emails) |
| Password changed (on `/me/security` or with a reset link) | the account's owner | `password_changed` |
| Admin panel → Mail → *Send test mail* | the address typed in | `test` (also `python -m app.cli send-test-mail --to …`) |

Settings come from the environment: `MAIL_HOST`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD` (secret, only in `.env`), `MAIL_FROM`, `MAIL_REDIRECT_TO` (testing: every mail goes to this one address; the subject names the real recipient), `APP_BASE_URL` (links). Without `MAIL_HOST` mails are only logged. Every mail is logged with a shortened address in `docker compose logs api` and `logs/mail.log` (not committed). `python -m app.cli send-test-mail --to …` sends one at once.

**Email verification** (decided at registration, 4.1.2, and deferred until now). After registering, the person gets a link; opening it sets `users.email_verified_at`. **An admin approves only verified registrations**: the review card shows *verified / not verified yet* and Approve is disabled until then (the model also refuses with 409, for the API). The status page after signing in shows the step with *Send the link again*; the link's page says *verified*, *already verified*, *expired* or *invalid*. The token is 32 random bytes; the database keeps only its SHA-256; a new link makes the older unused ones stop working. Accounts that existed before `0012` (approved or seeded) count as verified.

**Forgot my password.** The login page has a *Şifremi unuttum* link to `/forgot-password`: the person types their email; an **active** account gets a reset link (`/reset-password?token=…`, 1 hour, single use). The new password follows the registration rule; saving it uses up the link, **ends every session of the account** (whoever knew the old password is signed out) and mails *Your password was changed*. A used, expired or wrong link shows *invalid link* with *Ask for a new link*. Pending, rejected and suspended accounts get no link (the answer looks the same).

**Mail test in the admin panel.** A **Mail** part (`/admin/mail`, admins only): the settings from `.env` (sending on or off, server, login, *password set (hidden)*, sender, redirect, link address; the password itself is never shown), a form that sends one test mail at once and says whether it went (written to the audit log as *mail_test*), and the latest 20 lines of `logs/mail.log`, failures in red.

**Database change (migrations `0012`, `0013`).**

| Change | Type | Rule |
| --- | --- | --- |
| `users.email_verified_at` | `TIMESTAMP` NULL | When the link was opened. Existing non-pending accounts get their `created_at`. |
| `email_tokens` | new table | `id`, `user_id` (FK `users`, `ON DELETE CASCADE`, `ix_email_tokens_user_id`), `purpose` (`ck_email_tokens_purpose`: `verify_email`, and since `0013` `reset_password`), `token_hash` (`uq_email_tokens_token_hash`), `created_at`, `expires_at`, `used_at`. A new link makes the older unused links of the same purpose stop working. |

**Done and tested** (end to end through the pages, with Mailtrap Live Sending and `MAIL_REDIRECT_TO`, the throwaway accounts removed afterwards): a test mail from the CLI arrived; a new student got the verification mail; signing in showed *verify your email* with the resend button; the admin's Approve was refused (*not verified yet*) and shown disabled; asking for a new link at once sent nothing (one a minute), and an unknown email got the same answer; the link verified the email, opening it again said *already verified*, a wrong token *invalid* (400), and the status page moved on to *under review*. Approving sent *Your account is approved*; another registration was rejected and got the reason. Applying to a graduate's posting mailed the poster; setting *interview* mailed the student; withdrawing mailed the poster; changing the password mailed the owner. Nine mails in all, every one in the log as *sent*; no 500 in the log.

**Tested (reset and the Mail part):** a student got 403 on `/admin/mail`; the admin saw the settings in English and Turkish with *set (hidden)*, and the page did not contain the password; an invalid address was refused; a test mail was sent from the panel (*sent*, in the latest mails and the audit log). With a password set on a test account and an open session: the login page showed *Şifremi unuttum*; asking for a link sent one mail, asking again at once sent none, an unknown email got the same answer; the link opened the form; a weak password was refused (422); the new password was saved, the link then said *invalid* (400), the old session answered 401, the old password 401 and the new one 200, and *Your password was changed* was mailed. The test account's password was removed afterwards.

#### 4.1.10 Map (OpenStreetMap)

> **Status:** applied by migration `0014`. The task was given in class: *"pick another service to integrate your app"*: a service with an API, chosen to fit the system. Chosen: **OpenStreetMap**, because an alumni tracking system's question is *where are our graduates?*; it is free and needs no key.

**What it shows.** `/map` (signed-in members, like the user list, since it shows names) puts on a map: the active **graduates** (not students: the question is where our graduates are) at the city on their profile (`users.city`), or else the city of their current job (an `experiences` row without an end); and the **open job postings** at their city, while *Remote* and the like are counted but not placed. Each city has one marker: a small green disc with the number of graduates, with a dashed gold ring around it when the city has open postings; one popup lists both with links; a *By city* list sits under the map. `GET /api/map` returns the same data.

**The service and its rules.** Coordinates come from **Nominatim**, OpenStreetMap's search API, called by the server (`app/services/geocoding.py`); the map itself is OpenStreetMap data as vector tiles from OpenFreeMap (free, no key, *dark* style), drawn in the browser with MapLibre GL JS (with the required attribution). The tiles carry names in many languages, so every label on the map follows the site's language (`name:tr` with TR, `name:en` with EN, else the Latin or local name); zooming out stops where the world fills the box. Nominatim's usage policy asks for at most one request a second, an identifying User-Agent and caching, so: each place is asked **once**, on one background thread, 1.1 s apart; the answer is kept in `geo_places`; a page never waits (it shows what is known and how many are being located, and the map refreshes itself every 3 seconds while some are pending); "not found" is asked again after a week; a network error is not stored. Names are compared by a normalised key, so *İstanbul* and *Istanbul* are one place. Places are queued when the app starts, whenever the map or its JSON is opened, from the admin panel, and by `python -m app.cli geocode`.

**Admin panel → Map** (`/admin/map`): the settings (`GEOCODER_ENABLED`, `GEOCODER_URL`, `GEOCODER_USER_AGENT`), located / waiting counts, *Locate the missing places*, *Ask again for the places not found*, and every cached place.

**Demo data.** The made-up seed graduates had no city, so `python -m app.cli demo-careers` gave the 20 of them with `@example.*` addresses a city, company and job title (the same choice per person each time; real and test accounts are never touched). This is data, not a schema change.

**Database change (migration `0014`).**

| Table | Columns | Rules |
| --- | --- | --- |
| `geo_places` | `id`, `place_key` (150, the normalised name), `query` (150, the name as asked), `display_name` (300, NULL: OpenStreetMap's full name), `lat`, `lon` (`DOUBLE PRECISION`, NULL), `found` (`BOOLEAN`), `looked_up_at` | `uq_geo_places_place_key`; `ck_geo_places_coordinates`: a found place has a latitude between -90 and 90 and a longitude between -180 and 180. |

**Done and tested:** `demo-careers` filled 20 demo graduates; `geocode` located all 8 places (İstanbul, Ankara, İzmir, Kocaeli, Antalya, Londra, Münih, Dubai), each checked against OpenStreetMap's full name (e.g. *Londra, İngiltere, Birleşik Krallık*). The map showed 21 graduates and 8 open postings in 8 cities (students left out, at the student's request), with 3 remote postings counted apart, in Turkish and English, on a wide screen and a phone. A guest was sent to `/login?next=/map` and got 401 from `/api/map`; a student got 403 on `/admin/map`. A new city typed on a profile (*Eskisehir*) was *pending* on the first call and on the map 4 seconds later, located in the background (`GEO found 'Eskisehir' -> 39.7744, 30.5191`); the test city was removed afterwards.

### 4.2 `announcements`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `SERIAL` | `PRIMARY KEY` | Auto-incremented identifier. |
| `title` | `VARCHAR(200)` | `NOT NULL` | Headline of the announcement. |
| `content` | `TEXT` | `NOT NULL` | Body text, no length limit. |
| `author_id` | `INTEGER` | `REFERENCES users(id) ON DELETE SET NULL`, indexed (`ix_announcements_author_id`) | Who published it: an `academic`, `staff` or `admin` account (section 4.1.1). Pages show the account's name ("By Department Office"); an announcement whose author account was deleted shows "Department". Replaced the free-text `author` in migration `0005`. |
| `created_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP` | When the announcement was published. |
| `updated_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP` | When it was last edited. |

### 4.3 `job_postings`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `SERIAL` | `PRIMARY KEY` | Auto-incremented identifier. |
| `title` | `VARCHAR(120)` | `NOT NULL` | Position title (e.g. "Junior Data Analyst"). At most 120 characters (section 4.3.1). |
| `company` | `VARCHAR(150)` | `NOT NULL` | Hiring company. |
| `city` | `VARCHAR(150)` | `NOT NULL` | City of the job, or "Remote". Called `location` before migration `0004`. |
| `employment_type` | `VARCHAR(20)` | `NOT NULL`, `CHECK (employment_type IN ('full_time', 'part_time', 'internship', 'contract'))` | Kind of position. A fixed list so filtering by type is reliable. |
| `description` | `TEXT` | nullable, see the check below | Responsibilities and requirements, no length limit. Optional if `application_url` is given. |
| `application_url` | `VARCHAR(500)` | nullable, see the check below | Where to apply. Optional if `description` is given. |
| `deadline` | `DATE` | nullable | Last day to apply. Optional: some postings stay open until filled. |
| `is_active` | `BOOLEAN` | `NOT NULL`, `DEFAULT TRUE` | `FALSE` hides a filled or expired posting without deleting it. |
| `posted_by_user_id` | `INTEGER` | nullable, `REFERENCES users(id) ON DELETE SET NULL` | The user who shared the posting. `NULL` when the department posts it, or when the user is later deleted. |
| `created_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP` | When the posting was created. |
| `updated_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP` | When it was last edited. |

| Index | Columns | Reason |
| --- | --- | --- |
| `ix_job_postings_posted_by_user_id` | `posted_by_user_id` | PostgreSQL does not index foreign keys automatically. This keeps "postings by this user" lookups and user deletes fast. |

| Check constraint | Rule | Reason |
| --- | --- | --- |
| `ck_job_postings_employment_type` | `employment_type IN ('full_time', 'part_time', 'internship', 'contract')` | Only the allowed kinds of position. |
| `ck_job_postings_description_or_url` | `description IS NOT NULL OR application_url IS NOT NULL` | At least one of the two (section 4.3.1). |

#### 4.3.1 Validation rules for a job posting

> **Status:** applied. These rules were given in class and decided here first (design first); migration `0004` then changed the table, and the models, the API, the pages and the seed follow them. The table in section 4.3 shows the result.

| Field | Rule | Before `0004` | Change made by `0004` |
| --- | --- | --- | --- |
| `title` | **Required**, at most **120 characters** | `VARCHAR(200) NOT NULL` | Shorten to `VARCHAR(120)` |
| `company` | **Required** | `VARCHAR(150) NOT NULL` | None |
| `city` | **Required** | Stored as `location` (`VARCHAR(150) NOT NULL`) | Rename `location` → `city` |
| `description` | **Optional**, but see the rule below | `TEXT NOT NULL` (required) | Allow `NULL` |
| `application_url` | **Optional**, but see the rule below | `VARCHAR(500)`, nullable | None |

**Rule: at least one of `description` and `application_url` is required.**

The requirement was given in class as two possible readings:

1. `description` optional, `application_url` required; or
2. `application_url` optional, `description` required.

**Decision:** neither reading alone. A posting must have **at least one** of the two; it may have both. Whoever writes a description does not have to add a URL, and whoever adds a URL does not have to write a description. Only leaving both empty is refused:

| `description` | `application_url` | Result |
| --- | --- | --- |
| filled | empty | Accepted |
| empty | filled | Accepted |
| filled | filled | Accepted |
| empty | empty | **Refused** |

**Reason:** a posting is useless only when it says neither *what the job is* nor *where to apply*. Some postings are just a link to the company's own page, others are a full text with a contact inside it. Forcing one specific field would reject one of these valid kinds of posting, while "at least one" accepts both and still rejects an empty posting.

How the rule is enforced:

- **Model (one rule, one place):** the job posting model (`app/models/job_posting.py`) checks the rule before saving, so the JSON API (direct and nested routes) and the HTML pages all go through it. A text that is empty or contains only spaces counts as missing, and spaces around values are trimmed. A refused posting answers **422** with the message *"A job posting needs a description or an application URL (at least one of the two)."* The pages show the same message above the form and keep what was typed.
- **Database:** a `CHECK` constraint keeps the rule even if a row is written outside the app:
  `CHECK (description IS NOT NULL OR application_url IS NOT NULL)` (named `ck_job_postings_description_or_url`).
- **Update (PATCH):** the rule is checked on the posting as it will be *after* the change, so clearing the only one of the two fields that is filled is refused. Required fields (`title`, `company`, `city`, ...) cannot be set to `null` by a PATCH either (422).
- **Seed:** the factory always fills at least one of the two (description only, URL only, or both), and the database check would refuse anything else.

What migration `0004` did (a new file, `0004_job_posting_validation_rules.py`; `0002` was not edited):

- `title` became `VARCHAR(120)`. Titles longer than 120 characters would have to be shortened first, or the migration fails; before applying, the database had none.
- `location` was renamed to `city` (the data stayed).
- `description` became nullable.
- The `ck_job_postings_description_or_url` check was added. Every existing row passed it, because every row had a description.
- `downgrade()` reverses all of it. Because `description` becomes required again, a posting that only has a URL first gets its URL copied into `description`. Tested: upgrade, downgrade and upgrade again on a temporary database.

### 4.4 `applications`

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `SERIAL` | `PRIMARY KEY` | Auto-incremented identifier. |
| `user_id` | `INTEGER` | `NOT NULL`, `REFERENCES users(id) ON DELETE CASCADE` | The graduate who applied (the applicant). |
| `job_posting_id` | `INTEGER` | `NOT NULL`, `REFERENCES job_postings(id) ON DELETE CASCADE` | The posting applied to. |
| `status` | `VARCHAR(20)` | `NOT NULL`, `DEFAULT 'submitted'`, `CHECK (status IN ('submitted', 'under_review', 'interview', 'accepted', 'rejected', 'withdrawn'))` | Where the application stands. A fixed list, so filtering by status is reliable. |
| `cover_letter` | `TEXT` | nullable | Optional motivation text written by the applicant. |
| `created_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP` | When the application was submitted. |
| `updated_at` | `TIMESTAMP` | `NOT NULL`, `DEFAULT CURRENT_TIMESTAMP` | When it was last changed (e.g. the status moved on). |

| Constraint / Index | Columns | Reason |
| --- | --- | --- |
| `uq_applications_user_id_job_posting_id` (`UNIQUE`) | `user_id`, `job_posting_id` | A graduate can apply to a given posting only once. Its index also serves "applications of this user" lookups, because `user_id` is its first column. |
| `ix_applications_job_posting_id` | `job_posting_id` | "Applicants of this posting" lookups and posting deletes stay fast (PostgreSQL does not index foreign keys automatically). |

#### 4.1.11 AI assistant

> **Status:** applied by migration `0015`. Asked by the student after the map: an AI assistant for the system, on a free service.

**What it does.** Six features, all suggestions that a person checks ([README](README.md#outbound-services-ai-assistant)): (1) the **career assistant**, a chat at the bottom right of every page for everyone signed in; (2) **CV and posting match** for students and graduates (score 0–100, strengths, gaps, advice); (3) a **cover letter draft** in the apply form; (4) **translation** of a posting or an announcement into the page's language; (5) a **posting description draft** for those who publish postings; (6) a **summary of a posting's applications** for its poster, staff and admins. The answer comes in the page's language (TR or EN).

**The service and its rules.** Groq's OpenAI-compatible chat API (`app/services/ai.py`), model `openai/gpt-oss-120b`, **free tier only** (no payment method on the account, so it cannot be charged; over the free limit it answers 429 and the page says *try again in a minute*). The key is only in `.env`. Privacy: no name, email address, phone number or link is sent; a person is described by role, department, years, career profile and the CV's text with those removed; in the application summary the candidates are numbers and the names are put back by the app. The chat history stays in the browser tab, per person. Limits: `AI_DAILY_LIMIT` requests a person a day (40), counted in `ai_usage`; answers that can be reused are kept in `ai_cache` under a SHA-256 of what was asked (the feature, the language and the texts), so the same question about the same unchanged texts costs nothing and does not count. A call times out after 40 s; every failure is a short message, not an error page. Role checks: match and cover letter for students and graduates; the description draft for the posting roles; the summary for the posting's poster, staff and admins (403 otherwise).

**Personal answers (no schema change).** The answers follow the person's role and career stage. Which postings suit whom is decided by rules in `app/models/ai.py`, not by the AI: `posting_level` gives a posting *entry* (internship, or junior / intern / assistant in the title), *experienced* (specialist, senior, lead, manager, consultant, uzman, kıdemli… in the title) or *mid*; `career_stage` gives a student the entry level and a graduate a level from the months in `experiences` (internships, volunteering and projects count half: under 1 year entry, 1–3 mid, 3+ experienced); `fit_level` says *yes*, *maybe* or *no* (a student: internships and part-time yes, experienced roles no; a graduate with experience: internships no). The chat gets the postings already split by this, the person's profile and CV text (cut to 2,000 characters), what the profile misses (`profile_gaps`); academics, staff and admins get counts about graduates instead (`community_stats`, no names) and their own postings. A fit check whose level is *no* is capped at 35. Fit checks and cover letters return their sources (the CV's file name, whether it was read, the profile's gaps), shown under the result. When the model's free per-minute limit is reached, the request is tried once on `AI_FALLBACK_MODEL` (`openai/gpt-oss-20b`).

**Admin panel → AI** (`/admin/ai`): settings (key hidden), use per feature, a test question (counted, audited as `ai_test`), *Clear the cache* (audited as `ai_cache_clear`).

**Database change (migration `0015`).**

| Table | Columns | Rules |
| --- | --- | --- |
| `ai_usage` | `id`, `user_id` (FK `users.id`, `ON DELETE SET NULL`, NULL), `feature` (30), `cached` (`BOOLEAN`, default false), `ok` (`BOOLEAN`, default true), `created_at` | `fk_ai_usage_user_id`; index `ix_ai_usage_user_id_created_at` for "how many today". One row per request; the daily limit counts the rows of today with `cached = false`. |
| `ai_cache` | `id`, `cache_key` (64, SHA-256 hex), `feature` (30), `content` (`TEXT`, the answer as JSON), `created_at` | `uq_ai_cache_cache_key`. Holds answers only, never a prompt with personal data. |

**Done and tested:** every endpoint answered (Turkish and English); a second fit check and summary came from the cache in 0.01–0.04 s; with 40 requests logged the 41st got 429 with the message in Turkish and no call; an academic got 403 on the match, a student 403 on the description draft and on a summary, a guest 401; the scrubbing removed names, emails, phones and links from a CV-like text and a cover letter; the chat, fit check, description draft, translation and admin page were checked in the browser in both languages and on a phone. The two test applications used for the summary were deleted afterwards.

#### 4.1.12 Profile photos and news posts with pictures

> **Status:** applied by migration `0017`. Asked by the student at the end of the course: people put their own photo on their profile (shown on the users page, the profile and the posts), and the announcements page becomes a news feed where a post can carry a picture.

**Rules.** A picture is checked on its first bytes, not its name: only JPEG, PNG and WebP pass (no SVG, which can carry script); a profile photo is at most 2 MB, a post picture at most 4 MB (`app/images.py`). Like the CVs (migration `0016`) the bytes live in the row, because the free hosting has no lasting disk. They are served only to signed-in visitors, with `nosniff`, at `/users/{id}/photo` and `/announcements/{id}/image`; the address carries the time of the last change (`?v=`), so a new picture shows at once and an unchanged one can stay in the browser's cache. List queries select the time, never the bytes. Everyone sets or removes only their own photo; a post's picture follows the post's rules (academic, staff and admin publish; the author or an admin edits).

**Database change (migration `0017`).**

| Table | Columns | Rules |
| --- | --- | --- |
| `users` | `photo` (`BYTEA`, NULL), `photo_type` (20, NULL), `photo_updated_at` (`TIMESTAMP`, NULL) | `ck_users_photo`: both empty, or a photo with a type among `image/jpeg`, `image/png`, `image/webp`. |
| `announcements` | `image` (`BYTEA`, NULL), `image_type` (20, NULL) | `ck_announcements_image`: the same rule. |

**Demo content** (`python -m app.cli demo-content`, after `create-demo-accounts`): photos for the demo accounts and for two in three seeded people, five news posts with pictures, the graduate's two postings, the student's CV, an application and saved postings. The pictures are drawings made for the project (`app/demo_assets/`), not photos of real people. Running it again adds nothing twice.

## 5. Relationships

```mermaid
erDiagram
    USERS {
        int id PK
        varchar name
        varchar email UK
        varchar role
        int graduation_year
        varchar department
        timestamp created_at
        timestamp updated_at
    }
    ANNOUNCEMENTS {
        int id PK
        varchar title
        text content
        int author_id FK
        timestamp created_at
        timestamp updated_at
    }
    JOB_POSTINGS {
        int id PK
        varchar title
        varchar company
        varchar city
        varchar employment_type
        text description
        varchar application_url
        date deadline
        boolean is_active
        int posted_by_user_id FK
        timestamp created_at
        timestamp updated_at
    }
    APPLICATIONS {
        int id PK
        int user_id FK
        int job_posting_id FK
        varchar status
        text cover_letter
        timestamp created_at
        timestamp updated_at
    }
    USERS |o--o{ ANNOUNCEMENTS : "publishes"
    USERS |o--o{ JOB_POSTINGS : "posts"
    USERS ||--o{ APPLICATIONS : "applies"
    JOB_POSTINGS ||--o{ APPLICATIONS : "receives"
```

**`users` → `job_postings` (one-to-many, optional):** one user can post many job postings; each posting is posted by at most one user. The link is `job_postings.posted_by_user_id → users.id`.

- It is nullable, so the department can publish a posting that belongs to no user.
- `ON DELETE SET NULL`: deleting a user keeps their postings and only clears `posted_by_user_id`. Job postings are still useful to other graduates after the poster leaves, so they should not be deleted with the user.

**`users` ↔ `job_postings` through `applications` (many-to-many):** a graduate can apply to many postings, and a posting can receive applications from many graduates. A many-to-many link cannot be stored in one column, so `applications` sits in between as a *join table*. Each row is one pair (applicant, posting) and carries its own data (`status`, `cover_letter`), which is why it is a full table and not just two ids.

- `applications.user_id → users.id` is **one-to-many**: one user, many applications.
- `applications.job_posting_id → job_postings.id` is **one-to-many**: one posting, many applications.
- Both columns are `NOT NULL`: an application without an applicant or without a posting makes no sense.
- Both use `ON DELETE CASCADE`: if a user is deleted, their applications go with them (personal data of a person who left); if a posting is deleted, applications to it go with it (they point to nothing). This differs from `job_postings.posted_by_user_id`, which uses `SET NULL`, because a posting is still useful without its poster, but an application is not useful without either side.
- `UNIQUE (user_id, job_posting_id)`: the same graduate cannot apply twice to the same posting.

**`users` → `announcements` (one-to-many, optional):** one account publishes many announcements; each announcement has at most one author. The link is `announcements.author_id → users.id`, and the author must be `academic`, `staff` or `admin` (checked by the model, section 4.1.1).

- It was a free-text `author` until migration `0005` (the "open decision" of earlier versions of this document); `0005` turned each author name into a `staff` account and linked the announcements to it.
- `ON DELETE SET NULL`, as for `job_postings.posted_by_user_id`: deleting an account keeps its announcements, which are still useful; the pages then show "Department" as the author.

## 6. SQL Equivalent

```sql
CREATE TABLE users (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    email           VARCHAR(255) NOT NULL UNIQUE,
    role            VARCHAR(20)  NOT NULL DEFAULT 'alumni',
    graduation_year INTEGER      CHECK (graduation_year BETWEEN 1950 AND 2100),
    department      VARCHAR(100) NOT NULL,
    created_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_users_role
        CHECK (role IN ('student', 'alumni', 'academic', 'staff', 'admin')),
    CONSTRAINT ck_users_graduation_year_by_role
        CHECK (role NOT IN ('student', 'alumni') OR graduation_year IS NOT NULL)
);

CREATE INDEX ix_users_role ON users (role);

CREATE TABLE announcements (
    id         SERIAL PRIMARY KEY,
    title      VARCHAR(200) NOT NULL,
    content    TEXT         NOT NULL,
    author_id  INTEGER      REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX ix_announcements_author_id ON announcements (author_id);

CREATE TABLE job_postings (
    id                SERIAL PRIMARY KEY,
    title             VARCHAR(120) NOT NULL,
    company           VARCHAR(150) NOT NULL,
    city              VARCHAR(150) NOT NULL,
    employment_type   VARCHAR(20)  NOT NULL
                      CHECK (employment_type IN ('full_time', 'part_time', 'internship', 'contract')),
    description       TEXT,
    application_url   VARCHAR(500),
    deadline          DATE,
    is_active         BOOLEAN      NOT NULL DEFAULT TRUE,
    posted_by_user_id INTEGER      REFERENCES users(id) ON DELETE SET NULL,
    created_at        TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_job_postings_description_or_url
        CHECK (description IS NOT NULL OR application_url IS NOT NULL)
);

CREATE INDEX ix_job_postings_posted_by_user_id ON job_postings (posted_by_user_id);

CREATE TABLE applications (
    id             SERIAL PRIMARY KEY,
    user_id        INTEGER     NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_posting_id INTEGER     NOT NULL REFERENCES job_postings(id) ON DELETE CASCADE,
    status         VARCHAR(20) NOT NULL DEFAULT 'submitted'
                   CHECK (status IN ('submitted', 'under_review', 'interview', 'accepted', 'rejected', 'withdrawn')),
    cover_letter   TEXT,
    created_at     TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at     TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_applications_user_id_job_posting_id UNIQUE (user_id, job_posting_id)
);

CREATE INDEX ix_applications_job_posting_id ON applications (job_posting_id);
```

The SQL above is shown for reading. It is not run by hand: the migrations below produce the same tables. It is the schema after `0005`.

## 7. Migrations

Migrations are managed with [Alembic](https://alembic.sqlalchemy.org/). Each migration is a Python file in `migrations/versions/` with an `upgrade()` (apply) and a `downgrade()` (undo) function. Alembic remembers the current version in the `alembic_version` table.

| Revision | File | What it does | Status |
| --- | --- | --- | --- |
| `0001` | `migrations/versions/0001_create_users_and_announcements.py` | Creates `users` and `announcements` exactly as defined in section 4. Downgrade drops both tables. | Applied |
| `0002` | `migrations/versions/0002_create_job_postings.py` | Creates `job_postings` (section 4.3) with its foreign key to `users` and its index. Downgrade drops the table. Depends on `0001`, because the foreign key needs `users` to exist. | Applied |
| `0003` | `migrations/versions/0003_create_applications.py` | Creates `applications` (section 4.4) with its two foreign keys, the unique pair and the index. Downgrade drops the table. Depends on `0002`, because it references both `users` and `job_postings`. | Applied |
| `0004` | `migrations/versions/0004_job_posting_validation_rules.py` | Applies the job posting validation rules of section 4.3.1: `title` to `VARCHAR(120)`, `location` renamed to `city`, `description` nullable, `CHECK (description IS NOT NULL OR application_url IS NOT NULL)`. Downgrade reverses it. Depends on `0003`. | Applied |
| `0005` | `migrations/versions/0005_user_roles.py` | Applies section 4.1.1: adds `users.role` (default `alumni`, `ck_users_role`, `ix_users_role`), makes `graduation_year` nullable with `ck_users_graduation_year_by_role`; creates a `staff` user for each existing announcement author, adds `announcements.author_id` (with `ix_announcements_author_id`), links the announcements and drops `author`. Downgrade restores `author` from the users' names and removes the office accounts it created. Depends on `0004`. | Applied |
| `0006` | `migrations/versions/0006_registration.py` | Applies section 4.1.2: adds to `users` the `status` (default `active`, `ck_users_status`, `ix_users_status`), `password_hash`, `student_number` (`uq_users_student_number`), `title`, `position`, `consent_at`, `reviewed_at`, `reviewed_by_user_id` and `rejection_reason` (`ck_users_rejection_reason`); creates `registration_documents`. Downgrade drops them and removes the accounts that were never approved. Depends on `0005`. | Applied |
| `0007` | `migrations/versions/0007_sessions.py` | Applies section 4.1.3: creates `sessions` (`uq_sessions_token_hash`, `ix_sessions_user_id`, `ix_sessions_expires_at`, `ON DELETE CASCADE` to `users`) and adds `users.last_login_at`. Downgrade drops them. Depends on `0006`. | Applied |
| `0008` | `migrations/versions/0008_admin_panel.py` | Applies section 4.1.4: `ck_users_status` also allows `suspended`; creates `admin_audit` (`ix_admin_audit_created_at`, `ON DELETE SET NULL` to the admin). Downgrade drops the table and makes suspended accounts active. Depends on `0007`. | Applied |
| `0009` | `migrations/versions/0009_user_pages.py` | Applies section 4.1.6: adds `users.company`, `job_title`, `city`, `linkedin_url` (`ck_users_linkedin_url_https`), `bio`; creates `saved_postings` (primary key `user_id` + `job_posting_id`, both `ON DELETE CASCADE`; `ix_saved_postings_job_posting_id`). Downgrade drops them. Depends on `0008`. | Applied |
| `0010` | `migrations/versions/0010_profiles_and_cvs.py` | Applies section 4.1.7: creates `experiences` (`ck_experiences_dates`), `educations` (`ck_educations_years`), `certificates` (`ck_certificates_credential_url_https`) and `cv_files` (`uq_cv_files_stored_name`), each with `ix_<table>_user_id` and `ON DELETE CASCADE` to `users`; adds `applications.cv_file_id` (`ON DELETE SET NULL`). Downgrade drops them (the PDF files stay in `uploads/cv`). Depends on `0009`. | Applied |
| `0011` | `migrations/versions/0011_reapply_after_rejection.py` | Section 4.1.2 (rejected registrations): adds `users.application_count` (`NOT NULL DEFAULT 1`, `ck_users_application_count` 1 to 3). Downgrade drops it. Depends on `0010`. | Applied |
| `0012` | `migrations/versions/0012_email_verification.py` | Applies section 4.1.9: adds `users.email_verified_at` (existing non-pending accounts get `created_at`); creates `email_tokens` (`uq_email_tokens_token_hash`, `ck_email_tokens_purpose`, `ix_email_tokens_user_id`, `ON DELETE CASCADE`). Downgrade drops them. Depends on `0011`. | Applied |
| `0013` | `migrations/versions/0013_password_reset.py` | Section 4.1.9 (forgot my password): `ck_email_tokens_purpose` also allows `reset_password`. Downgrade deletes reset tokens and restores the check. Depends on `0012`. | Applied |
| `0014` | `migrations/versions/0014_geo_places.py` | Section 4.1.10 (map): creates `geo_places`, the cache of OpenStreetMap answers (`uq_geo_places_place_key`, `ck_geo_places_coordinates`). Downgrade drops it. Depends on `0013`. | Applied |
| `0015` | `migrations/versions/0015_ai_assistant.py` | Section 4.1.11 (AI assistant): creates `ai_usage` (`fk_ai_usage_user_id`, `ix_ai_usage_user_id_created_at`) and `ai_cache` (`uq_ai_cache_cache_key`). Downgrade drops both. Depends on `0014`. | Applied |
| `0016` | `migrations/versions/0016_files_in_database.py` | Uploaded files in the database (sections 4.1.2 and 4.1.7), for hosting without a lasting disk: adds `cv_files.content` and `registration_documents.content` (`BYTEA`, nullable) and copies in the files still found under `uploads/cv/` and `uploads/registration/`. Downgrade drops both columns (the stored files are lost). Depends on `0015`. | Applied |
| `0017` | `migrations/versions/0017_photos.py` | Section 4.1.12: adds `users.photo`, `photo_type`, `photo_updated_at` (`ck_users_photo`) and `announcements.image`, `image_type` (`ck_announcements_image`). Downgrade drops them. Depends on `0016`. | Applied |

`alembic upgrade head` applies the migrations that are missing, in order. It was run on the existing database (which already held 20 users and 10 announcements from the seeder): `0002` and `0003` were applied and the existing rows were untouched. Later `0004` (job posting validation rules) `0005` (user roles, announcement authors; tested first on a temporary database, section 4.1.1) `0006` (registration, section 4.1.2), `0007` (sessions, section 4.1.3) and `0008` (admin panel, section 4.1.4) `0009` (user pages, section 4.1.6) and `0010` (public profile and CVs, section 4.1.7) `0011` (applying again after a rejection, section 4.1.2) `0012` (email verification), `0013` (password reset, both section 4.1.9) `0014` (the map, section 4.1.10) `0015` (the AI assistant, section 4.1.11) `0016` (files in the database, sections 4.1.2 and 4.1.7) and `0017` (photos, section 4.1.12), each tested the same way, were applied the same way, and `alembic current` now shows `0017 (head)`. `alembic check` reports "No new upgrade operations detected", so the ORM models match the real tables.

| Command (run in the project folder) | Meaning |
| --- | --- |
| `docker compose exec api alembic upgrade head` | Apply all migrations (create the tables). |
| `docker compose exec api alembic current` | Show which revision the database is at. |
| `docker compose exec api alembic downgrade base` | Undo all migrations (drops the tables and their data). |
| `docker compose exec api alembic revision -m "message"` | Create a new empty migration file for the next schema change. |

**How the constraints are enforced:** the `UNIQUE` on `users.email`, the `CHECK` on `users.graduation_year` and the `NOT NULL` columns are enforced by PostgreSQL itself. They were tested by inserting invalid rows, which the database rejected.

**Note on `updated_at`:** it only has a default at insert time. PostgreSQL does not update it automatically on `UPDATE`, so the application sets it in every update query (see section 8).

### 7.1 Factories and Seeding

Test data is generated by factories and inserted by a seeder. This does not change the schema.

| File | Role |
| --- | --- |
| `app/database/factories.py` | `UserFactory`, `AnnouncementFactory` and `JobPostingFactory` build fake rows with [Faker](https://faker.readthedocs.io/). They respect the table rules: unique emails, title within 200 characters, `employment_type` from the allowed list, and the roles of section 4.1.1: about 75% graduates (`graduation_year` 2005 to 2025), 17% students (an expected year 2027 to 2030 and an `@ogr.iu.edu.tr` address) and 8% academics (a title such as "Prof. Dr.", an `@istanbul.edu.tr` address, no year). `staff_accounts()` gives the four offices that publish announcements. |
| `app/database/seed.py` | Seeder: first makes sure the four office accounts exist (the same addresses migration `0005` gives them, so nothing is duplicated), then inserts the factory rows into `users`, `announcements` (authors picked from academic, staff and admin accounts) and `job_postings` (posters picked from everyone but students). |
| `app/database/connection.py` | Creates the database connection from `DATABASE_URL`. |

| Command | Meaning |
| --- | --- |
| `docker compose exec api python -m app.database.seed` | Add 20 users, 10 announcements and 15 job postings. |
| `docker compose exec api python -m app.database.seed --users 50 --announcements 5 --job-postings 30` | Choose the counts (`0` skips a table). |
| `docker compose exec api python -m app.database.seed --fresh` | Empty all four tables (including `applications`) and reset ids to 1 first, then seed. |
| `docker compose exec api python -m app.database.seed --seed 7` | Fixed random seed: the same data every run (use with `--fresh`). |

Without `--fresh`, each run adds more rows on top of the existing ones. The seeded data is for development only.

**Seeded job postings** (what `JobPostingFactory` produces, matching section 4.3):
- `posted_by_user_id` is picked from the users that exist in the table when the seeder runs, so the foreign key is always valid. About 75% of the postings belong to a user and about 25% are department postings (`NULL`). If there are no users at all, every posting is a department posting.
- `employment_type` is one of `full_time`, `part_time`, `internship`, `contract`. About 85% of the postings are active; about 70% have a `deadline` 10 to 90 days ahead, the rest have none (`NULL`); every posting has a `description`, an `application_url` or both (about half have both, a quarter only a description, a quarter only a URL; never neither, section 4.3.1).
- `applications` is not seeded. It is emptied by `--fresh`, because `TRUNCATE` on `users` and `job_postings` must include every table that points to them (PostgreSQL refuses otherwise), and applications cannot outlive the users and postings they belong to.

## 8. From In-Memory Models to Tables

The app is now connected to the database. `app/models/user.py` and `app/models/announcement.py` run SQL (through SQLAlchemy and the connection in `app/database/connection.py`) instead of changing Python lists.

| Before (in memory) | Now (database) | Change |
| --- | --- | --- |
| `users: list[dict]` | `users` table | Rows persist across restarts. |
| `id = len(users) + 1` | `SERIAL` | The database assigns ids. The old approach could repeat an id after a delete; `SERIAL` never reuses one. Ids can have gaps, for example when an insert is rejected by a constraint. |
| `email: str` (no rule) | `UNIQUE` | A duplicate email is rejected and the API answers `409 Conflict`. |
| `graduation_year: int` (no rule) | `CHECK` between 1950 and 2100 | Checked twice: by the Pydantic models (answer `422`) and by the database. |
| `announcements: list[dict]` | `announcements` table | Rows persist across restarts. |
| `created_at` as a formatted string | `TIMESTAMP` | Stored as a real date/time. The API still returns it formatted as `YYYY-MM-DD HH:MM`. |
| No `updated_at` | `updated_at` column | The model sets it to `CURRENT_TIMESTAMP` on every update, which resolves the limitation noted in section 7. |
| Missing id in a list | `404 Not Found` | Unchanged: a missing id still answers `404`. |

The API contracts (request/response fields in `/api/users` and `/api/announcements`) stay the same, so controllers and views did not need to change. `created_at` and `updated_at` of users are stored but not returned by the API.

**How the error answers look now:** the models still raise `404 User not found`, `404 Job posting not found`, `409 ...` and so on, as described in this document. Two middlewares (README, "Middleware") then shape the answer that leaves the app: every 404 carries a `reason` with the id that was not found, e.g. `{"status": 404, "error": "Not Found", "reason": "User not found (user_id=999).", ...}`, and a database failure becomes `503` with an `error_id`. In the sections below, "`404 User not found`" means this answer.

### 8.1 ORM Models and Relationships

Each table also has a SQLAlchemy ORM model: a Python class whose attributes map to the table's columns. All models inherit from `Base` (`app/models/base.py`), so `Base.metadata` describes every table in this document.

| Model | File | Table |
| --- | --- | --- |
| `User` | `app/models/user.py` | `users` |
| `Announcement` | `app/models/announcement.py` | `announcements` |
| `JobPosting` | `app/models/job_posting.py` | `job_postings` |
| `Application` | `app/models/application.py` | `applications` |

The relationships from section 5 are defined on both sides, so each can be followed in either direction:

| Attribute | Points to | Kind | Example |
| --- | --- | --- | --- |
| `User.job_postings` | list of `JobPosting` | one-to-many | `user.job_postings` → every posting the user shared |
| `JobPosting.posted_by` | `User` or `None` | many-to-one | `posting.posted_by.name` → who shared it; `None` for department postings |
| `User.applications` | list of `Application` | one-to-many | `user.applications` → everything the user applied to |
| `JobPosting.applications` | list of `Application` | one-to-many | `posting.applications` → everyone who applied to the posting |
| `Application.applicant` | `User` | many-to-one | `application.applicant.name` → who applied |
| `Application.job_posting` | `JobPosting` | many-to-one | `application.job_posting.title` → what was applied to |

Each pair of attributes is linked with `back_populates`, so adding a posting to `user.job_postings` also sets `posting.posted_by`. `User.job_postings` uses `passive_deletes=True`: when a user is deleted, PostgreSQL's `ON DELETE SET NULL` clears `posted_by_user_id` on their postings, instead of the ORM loading and updating each posting.

`User.applications` and `JobPosting.applications` use `cascade="all, delete-orphan"` together with `passive_deletes=True`. The database does the work (`ON DELETE CASCADE` removes the applications). The ORM cascade is declared as well so that deleting a `User` or `JobPosting` object never tries to set the `NOT NULL` `user_id` / `job_posting_id` of an application to null.

**Models and migrations stay in sync:** `migrations/env.py` points Alembic at `Base.metadata`. Running `alembic check` against a database at `head` compares the models with the migrated schema and reports any difference (it answered "No new upgrade operations detected"). After changing a model, `alembic revision --autogenerate -m "..."` can draft the next migration, which must still be reviewed and documented here.

**Current use:** the CRUD functions for users and announcements still run plain SQL. The job posting functions in `app/models/job_posting.py` use the ORM (`Session`, `session.get`, `select`), and the `users` ↔ `job_postings` relationship is what the nested routes below rely on. The application functions in `app/models/application.py` use the ORM too. The `job_postings` and `applications` tables exist only after migrations `0002` and `0003` are applied.

### 8.2 Routes: Direct and Nested

Job postings are reachable in two ways. Both are JSON routes handled by `ApiJobPostingController` (`app/controllers/api_job_posting_controller.py`).

**Direct routes:** the posting is a resource of its own, found by its own id. The owner is a field in the body (`posted_by_user_id`, or `null` for a department posting).

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/job-postings` | List all postings. |
| POST | `/api/job-postings` | Create a posting. `404` if `posted_by_user_id` is not an existing user. |
| GET | `/api/job-postings/{id}` | One posting. |
| PUT | `/api/job-postings/{id}` | Replace a posting (all fields). |
| PATCH | `/api/job-postings/{id}` | Change some fields, e.g. `{"is_active": false}`. |
| DELETE | `/api/job-postings/{id}` | Delete a posting. |

**Nested routes:** the URL follows the relationship `users → job_postings`. The user in the path is the owner, so the body does not contain `posted_by_user_id`.

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/users/{user_id}/job-postings` | Only the postings of this user. |
| POST | `/api/users/{user_id}/job-postings` | Create a posting owned by this user. |
| GET | `/api/users/{user_id}/job-postings/{id}` | One posting of this user. |
| DELETE | `/api/users/{user_id}/job-postings/{id}` | Delete one posting of this user. |

Rules of the nested routes:
- If the user does not exist, the answer is `404 User not found`.
- If the posting exists but belongs to another user (or to nobody), the nested route answers `404 Job posting not found`: through user 2 you cannot read or delete user 1's posting. The direct route `/api/job-postings/{id}` still shows it.
- Deleting a user does not delete their postings; they stay in `/api/job-postings` with `posted_by_user_id` set to `null` (the `ON DELETE SET NULL` rule from section 5).
- `employment_type` must be one of `full_time`, `part_time`, `internship`, `contract`; anything else answers `422`.

These routes were tested before the migrations were applied (against a temporary database) and again afterwards against the real database, where a posting, two applications (one through each nested route), the duplicate `409` and the cascade delete all behaved as described.

### 8.3 Applications: Models and Routes

`Application` is the join table between users and job postings (section 5), so its routes are nested in **two** directions. All are JSON routes handled by `ApiApplicationController` (`app/controllers/api_application_controller.py`).

**Direct routes:** the application is a resource of its own. Both sides are in the body.

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/applications` | List all applications. |
| POST | `/api/applications` | Apply: body `{"user_id": 1, "job_posting_id": 2, "cover_letter": "..."}`. |
| GET | `/api/applications/{id}` | One application. |
| PATCH | `/api/applications/{id}` | Change `status` and/or `cover_letter`. |
| DELETE | `/api/applications/{id}` | Delete (withdraw) an application. |

There is no `PUT`: who applied and what they applied to must never be rewritten, so only `status` and `cover_letter` can change (`PATCH`).

**Nested under a user** (`/api/users/{user_id}/applications`): "my applications". The user in the path is the applicant.

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/users/{user_id}/applications` | Applications of this user. |
| POST | `/api/users/{user_id}/applications` | This user applies: body `{"job_posting_id": 2, "cover_letter": "..."}`. |
| GET | `/api/users/{user_id}/applications/{id}` | One application of this user. |
| DELETE | `/api/users/{user_id}/applications/{id}` | The user withdraws one of their applications. |

**Nested under a job posting** (`/api/job-postings/{posting_id}/applications`): "who applied to this posting". The posting in the path is the one applied to.

| Method | Path | Description |
| --- | --- | --- |
| GET | `/api/job-postings/{posting_id}/applications` | Applicants of this posting. |
| POST | `/api/job-postings/{posting_id}/applications` | Apply to this posting: body `{"user_id": 1, "cover_letter": "..."}`. |
| GET | `/api/job-postings/{posting_id}/applications/{id}` | One application to this posting. |
| PATCH | `/api/job-postings/{posting_id}/applications/{id}` | The poster moves the application on, e.g. `{"status": "interview"}`. |

Rules:
- Missing user or posting in the path or body: `404 User not found` / `404 Job posting not found`.
- An application that belongs to another user (or posting) than the one in the path: `404 Application not found`. The direct route still shows it.
- Applying twice to the same posting: `409` (the `UNIQUE (user_id, job_posting_id)` constraint).
- Applying to a posting that is not active, or whose `deadline` has passed: `409 This job posting is closed`.
- `status` must be one of `submitted` (default), `under_review`, `interview`, `accepted`, `rejected`, `withdrawn`; anything else answers `422`.
- Deleting a user deletes their applications; deleting a posting deletes the applications to it (`ON DELETE CASCADE`).

These routes were tested against a temporary database with all three migrations applied, and again against the real database after the migrations were applied: applying through both nested routes, the duplicate `409`, and the `ON DELETE CASCADE` when the posting was deleted.

## 9. Naming Conventions

- Table names are plural and lowercase: `users`, `announcements`, `job_postings`, `applications`.
- Column names use `snake_case`: `graduation_year`, `created_at`.
- Every table has an `id` primary key plus `created_at` and `updated_at` columns.
- Foreign keys are named `<role>_<table>_id` when the role matters: `posted_by_user_id` says both which table it points to and why.
- Indexes are named `ix_<table>_<column>`; unique constraints `uq_<table>_<columns>`; check constraints `ck_<table>_<rule>` (`ck_users_role`, `ck_users_graduation_year_by_role`, `ck_users_status`). A log table is named after what it records: `admin_audit`.
- Fixed lists (role, employment type, status) are stored as lowercase `snake_case` text checked by a `CHECK`, not as numbers: `alumni`, `under_review`, `full_time`. The pages turn them into labels.
- A foreign key to the user who did something is named after the act or the role: `posted_by_user_id` (job postings), `author_id` (announcements, planned).
