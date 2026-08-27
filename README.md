# Event Platform API

Production-ready backend API built with Django 4+ and Django REST Framework for managing events, facilitator workflows, seeker discovery, and concurrency-safe event enrollments.

---

## Technical Stack & Key Technologies
- **Framework**: Django 4.2+ & Django REST Framework
- **Authentication**: SimpleJWT (JWT Access/Refresh tokens) with OTP email verification
- **Database**: PostgreSQL (with SQLite support for local dev/testing)
- **User Management**: Django default `User` model with 1-to-1 `Profile` for role management (`SEEKER`, `FACILITATOR`)
- **Concurrency Control**: Pessimistic row-level locking (`select_for_update`) on `Event` model within atomic DB transactions

---

## Key Features & Constraints

### 1. Account & Authentication
- Email-based signup (accepts `email`, `password`, `role`).
- Automatic 6-digit OTP generation with 5-min TTL, 60s resend cooldown, and 3-attempt limit.
- Unverified users cannot log in.
- JWT Access & Refresh token management.

### 2. Events & Concurrency Engine
- Facilitators can CRUD their own events and inspect enrollment/seat statistics.
- Seekers can discover events with filtering (`q`, `location`, `language`, date ranges).
- Concurrency-safe enrollment: Capacity limits are strictly enforced via PostgreSQL `select_for_update()` row locks to prevent overbooking.
- Idempotent enrollment lifecycle (`ENROLLED` <-> `CANCELED`).

### 3. Consistent Error Response Format
All errors follow the normalized payload format:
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

### 2. Environment Variables
Copy `.env.example` to `.env` and adjust configuration:
```bash
cp .env.example .env
```

### 3. Database & Migrations
```bash
python manage.py migrate
```

### 4. Running the Development Server
```bash
python manage.py runserver
```

### 5. Running Automated Tests
```bash
python manage.py test
```
