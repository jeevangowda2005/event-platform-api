# Event Platform API

Backend API built with Django 4.2+ and Django REST Framework for managing events, facilitator workflows, seeker discovery, and concurrency-safe event enrollments.

---

## Technical Stack & Key Technologies
- **Framework**: Django 4.2+ & Django REST Framework (DRF 3.17+)
- **Authentication**: SimpleJWT (JWT Access & Refresh token rotation) with salted SHA-256 OTP email verification
- **Database**: PostgreSQL 16+ (with SQLite fallback for local dev)
- **User Model**: Django default `User` model (`AUTH_USER_MODEL` untouched) with 1-to-1 `Profile` for role management (`SEEKER`, `FACILITATOR`)
- **Concurrency Protection**: Pessimistic row-level locking (`select_for_update()`) on `Event` rows within atomic DB transactions (`transaction.atomic()`)

---

## Key Features & Architectural Constraints

### 1. Accounts & OTP Subsystem
- **Strict Email Signup**: Accepts `email`, `password`, and `role` (`SEEKER` or `FACILITATOR`). Rejects `username` payloads.
- **Salted SHA-256 OTP Engine**: 6-digit CSPRNG OTP with per-record 16-byte salt, 300s TTL, 60s resend cooldown, 3 max attempt limit, and immediate invalidation of prior active OTPs.
- **Verification Barrier**: Unverified users cannot log in.
- **JWT Authentication**: `/api/auth/login/` and `/api/auth/refresh/` return rotating JWT tokens.

### 2. Events & Concurrency Engine
- **Facilitator Management**: Facilitators can CRUD their own events and inspect `active_enrollments_count` and `available_seats_count`.
- **Seeker Event Discovery**: Search and filter events by query term `q` (title/description), `location`, `language`, `starts_after`, and `starts_before`. Returns upcoming-first ordered paginated results.
- **Concurrency-Safe Enrollment**: Capacity limits are enforced using PostgreSQL `select_for_update()` row locking inside `transaction.atomic()` blocks, ensuring active enrollment count never exceeds capacity under high contention.
- **Enrollment Lifecycle**: Idempotent state transitions (`ENROLLED` $\leftrightarrow$ `CANCELED`) backed by database `UniqueConstraint(event, seeker)`.

### 3. Consistent API Error Contract
All API errors return a standardized JSON response:
```json
{
  "detail": "Descriptive error message",
  "code": "error_code"
}
```

---

## Setup & Local Development Instructions

### 1. Virtual Environment & Dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Environment Configuration
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```

### 3. Database Migrations & System Check
```bash
python manage.py check
python manage.py migrate
```

### 4. Running Automated Tests against PostgreSQL
```bash
USE_SQLITE=False python manage.py test apps.events.tests apps.accounts.tests apps.common.tests -v 2
```

---

## Empirical Verification Summary

- **System Check**: `0 issues` identified.
- **Migration Check**: `No changes detected` (models match database schema).
- **Test Suite**: 31 automated tests executed and passed 100% against PostgreSQL 16.
- **Concurrency Suite**: Multi-threaded PostgreSQL `TransactionTestCase` tests verified capacity limit protection under concurrent load (10 capacity, 9 active, 5 simultaneous seekers) with zero race conditions or overbooking.
