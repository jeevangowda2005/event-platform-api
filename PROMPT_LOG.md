# Prompt Log

This document records key user instructions, architectural prompt guidelines, and AI supervision details throughout the development lifecycle of the Event Platform API.

---

## Initial Phase: Architecture & Design Alignment

### Prompt Summary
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

### Prompt Summary
- Implement authentication, user roles/profile, email verification, 6-digit OTP, signup, login, and refresh token endpoints.
- Do NOT implement Events or Enrollment yet.
- Explicit Constraints:
  - User model: Django default `User` ONLY. No custom user model. No `AUTH_USER_MODEL` modification.
  - Signup accepts ONLY `email`, `password`, `role`. `username` MUST NEVER be accepted in signup request payloads.
  - `Profile` model linked 1-to-1 with `User` storing `role` (`SEEKER`, `FACILITATOR`) and `is_verified`.
  - OTP generation: Cryptographically secure 6-digit OTP code, SHA-256 salted hash storage, 300s TTL, 3-attempt limit, 60s resend cooldown, generating OTP2 invalidates OTP1 immediately.
  - Verification marks `Profile.is_verified=True`, invalidates OTP.
  - Resend enforces 60s cooldown, invalidates previous OTP, prevents account enumeration.
  - Login accepts `email`, `password`, validates user existence and verification state, returns SimpleJWT access & refresh tokens.
  - Permission classes: `IsVerified`, `IsSeeker`, `IsFacilitator`.
  - Complete test coverage for signup, verification, resend, login, JWT refresh, and security rules.

### AI Implementation Details
- Models: `Profile` (OneToOneField to `User`, role choices, `is_verified`), `EmailOTP` (`user`, `otp_hash`, `salt`, `expires_at`, `attempts`, `max_attempts`, `last_sent_at`, `is_used`, `is_invalidated`).
- Service (`apps/accounts/services.py`): `issue_and_send_otp`, `verify_user_otp`, `hash_otp`.
- Views & Endpoints (`apps/accounts/views.py`, `urls.py`):
  - `POST /api/auth/signup/`
  - `POST /api/auth/verify-email/`
  - `POST /api/auth/resend-otp/`
  - `POST /api/auth/login/`
  - `POST /api/auth/refresh/`
- Permissions (`apps/accounts/permissions.py`): `IsVerified`, `IsSeeker`, `IsFacilitator`.
- Tests (`apps/accounts/tests.py`): 18 comprehensive API and security tests.

### Acceptance & Verification
- Ran system checks: `manage.py check` (0 issues).
- Ran migration check: `manage.py makemigrations --check` (No pending changes).
- Ran test suite: `manage.py test apps.accounts.tests apps.common.tests` (20/20 tests passed).
