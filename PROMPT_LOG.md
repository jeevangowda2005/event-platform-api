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
