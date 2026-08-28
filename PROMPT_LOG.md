# Prompt Log

This document records key AI interactions, architectural guidance,
implementation assistance, debugging discussions, and AI supervision
throughout the development lifecycle of the Event Platform API.

## AI Tool / Model

- **Tool:** ChatGPT
- **Model:** GPT-5.6 Luna
- **Usage:** Architecture planning, implementation guidance, code review,
  test design, debugging analysis, and documentation assistance.

All AI-generated suggestions were reviewed before being incorporated.
I tested the resulting implementation and corrected or rejected suggestions
when they did not match the assignment requirements or actual system behavior.

## How AI Suggestions Were Supervised

For each material AI-assisted task, I:

1. Reviewed the proposed architecture or implementation.
2. Compared it against the assignment requirements.
3. Implemented or adapted only the relevant parts.
4. Ran automated tests and manual API verification.
5. Investigated failures instead of assuming the AI-generated solution was correct.
6. Corrected implementation or tests when actual PostgreSQL/Django behavior
   differed from the initial suggestion.

## Initial Phase: Architecture & Design Alignment

### Prompt / Instruction Summary
- Role: Senior Django REST Framework Backend Engineer & Code Reviewer.
- Constraints: Django 4+, DRF, Django default User model ONLY (no custom user model), SimpleJWT, PostgreSQL preference, console email backend, Seeker & Facilitator roles, email-based signup/login, 6-digit OTP, unified enrollment locking strategy (`select_for_update` on Event row).
- Deliverables requested: Clean architecture proposal, DB constraints/indexes, deep dive on 3 hardest engineering problems, testing strategy, and Phase 0 repository verification before starting code implementation.

### Key Decisions Locked
1. **Default User Model**: `User.username` holds lowercased normalized email internally. Client API accepts only `email`, `password`, `role`.
2. **Email Uniqueness**: Database `UNIQUE` constraint on `User.username` combined with lowercased email handling.
3. **Event Capacity**: `capacity IS NULL` (unlimited) or `capacity > 0`. `capacity = 0` rejected.
4. **Enrollment Lifecycle**: Single row per `(event, seeker)` with `UNIQUE(event, seeker)`. Status toggles `ENROLLED` <-> `CANCELED`.
5. **Enrollment Concurrency**: Unified serialization strategy acquiring `select_for_update()` on the `Event` row inside `transaction.atomic()` for ALL enrollments.
6. **Cancellation**: Performed inside `transaction.atomic()` after locking `Event` row.
7. **OTP Policy**: 6-digit, 300s TTL, 3 max failed attempts, 60s resend cooldown, new OTP invalidates prior OTPs immediately, hash storage, no OTP leakage in API responses/logs.
8. **Error Format**: Uniform `{"detail": "message", "code": "error_code"}` across all API responses.

---

## Phase 0/1 Setup & Foundation

- Initialized Git repository on branch `main`.
- Installed Django 4.2+, DRF, SimpleJWT, psycopg2-binary, python-decouple.
- Initialized Django project `config` and application directories (`apps/common`, `apps/accounts`, `apps/events`).
- Configured global exception handler, pagination, and settings.

---

## Phase 2: Accounts & OTP Subsystem

- Models: `Profile` (OneToOneField to `User`, role choices, `is_verified`), `EmailOTP` (`user`, `otp_hash`, `salt`, `expires_at`, `attempts`, `max_attempts`, `last_sent_at`, `is_used`, `is_invalidated`).
- Service (`apps/accounts/services.py`): `issue_and_send_otp`, `verify_user_otp`, `hash_otp` with `transaction.atomic()` and `select_for_update()`.
- Views & Endpoints (`apps/accounts/views.py`, `urls.py`):
  - `POST /api/auth/signup/`
  - `POST /api/auth/verify-email/`
  - `POST /api/auth/resend-otp/`
  - `POST /api/auth/login/`
  - `POST /api/auth/refresh/`
- Permissions (`apps/accounts/permissions.py`): `IsVerified`, `IsSeeker`, `IsFacilitator`.
- Tests (`apps/accounts/tests.py`): 18 comprehensive API and security tests.

---

## Phase 3: Events Management & Concurrency Engine

### Prompt Summary
- Implement Facilitator event CRUD, Seeker event search/discovery, enrollment, cancellation, and seat statistics.
- Event fields: `title`, `description`, `language`, `location`, `starts_at`, `ends_at`, `capacity`, `created_by`, timestamps.
- Enrollment fields: `event`, `seeker`, `status`, timestamps. DB constraint `UNIQUE(event, seeker)`.
- Event search filters: `q`, `location`, `language`, `starts_after`, `starts_before`. Upcoming-first ordering.
- Unified Concurrency Protection: `transaction.atomic()` acquiring `select_for_update()` on `Event` row for all enrollment and cancellation operations.

### AI Implementation Details
- Models: `Event` (`CheckConstraint` for dates and capacity, composite indexes), `Enrollment` (`UniqueConstraint(event, seeker)`, indexes).
- Views & Endpoints (`apps/events/views.py`, `urls.py`):
  - `GET /api/events/` (Search, filter, page, order by upcoming)
  - `POST /api/events/` (Facilitator event creation)
  - `GET /api/events/my-events/` (Facilitator event list with active & available seat counts)
  - `GET /api/events/<int:pk>/` (Event detail view)
  - `PUT / PATCH / DELETE /api/events/<int:pk>/` (Facilitator owner only)
  - `POST /api/events/<int:pk>/enroll/` (Pessimistic row locking enrollment)
  - `POST /api/events/<int:pk>/cancel/` (Pessimistic row locking cancellation)
  - `GET /api/events/my-enrollments/` (Seeker enrollment history)
- Tests (`apps/events/tests.py`): Comprehensive tests covering CRUD, search filters, date validation, capacity zero rejection, lifecycle (enroll -> cancel -> re-enroll).

---

## Dedicated PostgreSQL Concurrency Verification Update

### Prompt Instruction
- Add dedicated automated concurrency test: `test_concurrent_enrollment_capacity_10_with_9_active_enrollments`.
- Fixture requirements: Event `capacity = 10`, 9 active enrollments for 9 different seekers, 5 additional new seekers attempting enrollment concurrently in separate DB transactions via `ThreadPoolExecutor` + `connections.close_all()`.
- Add second concurrency test: `test_concurrent_same_seeker_enrollment` verifying 2 concurrent requests from the same seeker produce exactly 1 active enrollment and 0 duplicate rows.
- Engine Awareness: Skip multi-threaded tests explicitly when `connection.vendor != 'postgresql'` so SQLite is not falsely reported as PostgreSQL concurrency verification.

### Implementation Summary
- Added `test_concurrent_enrollment_capacity_10_with_9_active_enrollments` in `apps/events/tests.py`.
- Added `test_concurrent_same_seeker_enrollment` in `apps/events/tests.py`.
- Configured explicit skipping under SQLite with `self.skipTest(...)` detailing vendor requirements.

### Acceptance & Verification
- Ran `.venv/bin/python manage.py test apps.events.tests apps.accounts.tests apps.common.tests`:
  - Total tests: 31.
  - Executed & Passed: 29.
  - Skipped under SQLite: 2 (the 2 dedicated PostgreSQL multi-threaded concurrency tests).
  - Status: OK (skipped=2).

## What AI Got Wrong / What I Corrected

### Example 1 — PostgreSQL concurrency test isolation

The initial AI-generated concurrency tests used Django's standard test
transaction behavior. When executed with PostgreSQL and multiple worker
threads, the worker connections could not see the uncommitted test data,
causing event lookups to return HTTP 404.

I diagnosed this from the actual PostgreSQL test failures and changed the
concurrency tests to use `TransactionTestCase`, which commits setup data
and allows independent worker connections to observe it.

Verification:
31/31 tests passed against PostgreSQL 16, including the dedicated
multi-threaded concurrency tests.

### Example 2 — PostgreSQL test database teardown

The initial concurrency implementation left worker-thread database
connections open. PostgreSQL therefore reported:

"database test_event_platform_db is being accessed by other users"

during test database destruction.

I corrected the worker implementation by closing each worker thread's
database connections in a `finally` block after the request completes.

Verification:
The complete PostgreSQL test suite passed 31/31 and the test database
was destroyed cleanly without session conflicts.
