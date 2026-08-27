# Event Platform API

Backend API built with Django 4.2+ and Django REST Framework for managing events, facilitator workflows, seeker discovery, authentication, and concurrency-safe event enrollments.

## Technical Stack & Key Technologies

- **Framework:** Django 4.2+ & Django REST Framework
- **Authentication:** SimpleJWT with JWT access and refresh token rotation
- **Database:** PostgreSQL 16+ (SQLite fallback available for local development)
- **User Model:** Django default `User` model (`AUTH_USER_MODEL` is untouched)
- **OTP:** 6-digit cryptographically secure OTP with salted SHA-256 hashing
- **Email:** Django console email backend for this assignment
- **Configuration:** Environment variables using `python-decouple`
- **Concurrency:** PostgreSQL row-level locking using `select_for_update()` inside `transaction.atomic()`

## Architecture

The project is organized into modular Django applications:

    event-platform-api/
    ├── apps/
    │   ├── accounts/
    │   │   ├── migrations/
    │   │   ├── models.py
    │   │   ├── serializers.py
    │   │   ├── services.py
    │   │   ├── permissions.py
    │   │   ├── views.py
    │   │   ├── urls.py
    │   │   └── tests.py
    │   ├── events/
    │   │   ├── migrations/
    │   │   ├── models.py
    │   │   ├── serializers.py
    │   │   ├── permissions.py
    │   │   ├── views.py
    │   │   ├── urls.py
    │   │   └── tests.py
    │   └── common/
    │       ├── exceptions.py
    │       ├── pagination.py
    │       └── tests.py
    ├── config/
    │   ├── settings.py
    │   ├── urls.py
    │   └── wsgi.py
    ├── DECISIONS.md
    ├── DEBUGGING.md
    ├── PROMPT_LOG.md
    ├── README.md
    ├── manage.py
    └── requirements.txt

The implementation separates models, serializers, views, permissions, services, and common infrastructure to keep responsibilities clear and maintainable.

## Authentication

Signup accepts only:

- `email`
- `password`
- `role`

The API does not accept `username` in the signup request.

The project uses Django's default `User` model without modifying `AUTH_USER_MODEL`. The user's email is normalized and stored internally as the Django username, while the external API remains email-based.

A `Profile` model stores:

- `role`
- `is_verified`

Supported roles are:

- `SEEKER`
- `FACILITATOR`

New users are created as unverified and must complete email OTP verification before they can log in.

Authentication endpoints:

- `POST /api/auth/signup/`
- `POST /api/auth/verify-email/`
- `POST /api/auth/resend-otp/`
- `POST /api/auth/login/`
- `POST /api/auth/refresh/`

JWT authentication is implemented using SimpleJWT with rotating refresh tokens.

## OTP Security

The OTP subsystem implements:

- 6-digit cryptographically secure OTP generation
- Per-OTP random salt
- SHA-256 OTP hashing before database storage
- 5-minute OTP TTL
- Maximum 3 failed verification attempts
- 60-second resend cooldown
- Immediate invalidation of previous unverified OTPs when a new OTP is issued
- Constant-time OTP comparison
- OTP invalidation after successful verification
- No OTP returned in API responses
- No plaintext OTP stored in the database
- No plaintext OTP written to normal application logs
- Transactional OTP verification and resend operations
- Row locking using `select_for_update()` to protect OTP state transitions

## Role-Based Authorization

The backend enforces both role and ownership rules.

### Facilitator

Facilitators can:

- Create events
- List their own events
- View event details
- Update their own events
- Delete their own events
- View active enrollment counts
- View available seat counts

A facilitator cannot update or delete another facilitator's event.

### Seeker

Seekers can:

- Discover events
- Search and filter events
- Enroll in events
- Cancel enrollments
- View their own enrollment history

Seekers cannot create, update, or delete events.

## Event Model

An event contains:

- `title`
- `description`
- `language`
- `location`
- `starts_at`
- `ends_at`
- optional `capacity`
- `created_by`
- timestamps

Validation rules include:

- `ends_at` must be later than `starts_at`
- Capacity must be greater than zero when provided
- `NULL` capacity represents unlimited capacity
- The authenticated facilitator is automatically assigned as `created_by`

Event endpoints:

- `GET /api/events/`
- `POST /api/events/`
- `GET /api/events/my-events/`
- `GET /api/events/<id>/`
- `PUT /api/events/<id>/`
- `PATCH /api/events/<id>/`
- `DELETE /api/events/<id>/`

Facilitator event listings expose:

- `active_enrollments_count`
- `available_seats_count`

## Event Discovery and Search

Seekers can discover events through:

`GET /api/events/`

Supported filters:

- `q`
- `location`
- `language`
- `starts_after`
- `starts_before`

The `q` parameter searches both event title and description.

Events are ordered with upcoming events first using ascending `starts_at` ordering.

Pagination follows the required DRF response structure:

    {
      "count": 10,
      "next": "...",
      "previous": null,
      "results": []
    }

## Enrollment

Seekers can enroll in events using:

`POST /api/events/<id>/enroll/`

They can cancel an enrollment using:

`POST /api/events/<id>/cancel/`

They can view their enrollment history using:

`GET /api/events/my-enrollments/`

Enrollment states are:

- `ENROLLED`
- `CANCELED`

The implemented lifecycle is:

`ENROLLED → CANCELED → ENROLLED`

A single database row is maintained for each `(event, seeker)` pair.

The database enforces a unique constraint on:

`(event, seeker)`

This prevents duplicate enrollment rows while allowing a canceled enrollment to be reactivated.

## Enrollment Concurrency Protection

The most important concurrency requirement is protecting event capacity when multiple seekers attempt enrollment simultaneously.

The implementation uses:

`transaction.atomic()`

together with:

`Event.objects.select_for_update()`

The event row is locked before checking active enrollments and changing enrollment state.

The transaction performs the following logical steps:

1. Start an atomic database transaction.
2. Lock the event row using `select_for_update()`.
3. Check the existing enrollment for the seeker.
4. Validate event timing.
5. Count active enrollments.
6. Check the configured capacity.
7. Reject the request if the event is full.
8. Otherwise create or reactivate the enrollment.
9. Commit the transaction.

Because competing requests for the same event must acquire the same database row lock, enrollment operations are serialized and active enrollment count cannot exceed capacity.

## Required Concurrency Scenario

The assignment requires:

- Capacity = `10`
- Existing active enrollments = `9`
- Five seekers attempting enrollment concurrently
- Only one remaining seat

The dedicated PostgreSQL concurrency test creates exactly this scenario.

Expected behavior:

- Exactly 1 request succeeds with HTTP `200`
- Exactly 4 requests are rejected with `event_full`
- Final active enrollment count is exactly `10`
- No duplicate enrollment rows are created

A second dedicated concurrency test simultaneously submits two enrollment requests from the same seeker and verifies that only one enrollment row exists.

These tests use Django `TransactionTestCase` and independent worker-thread database connections because PostgreSQL row-locking behavior must be tested across separate transactions.

## Database Constraints and Indexes

The database schema includes important domain constraints:

- Event end time must be after event start time
- Event capacity must be positive or `NULL`
- Unique `(event, seeker)` enrollment
- Enrollment status constraints

Indexes are included for common event and enrollment access patterns, including:

- `(starts_at, id)`
- `location`
- `language`
- `created_by`
- `(event, status)`
- `(seeker, status, created_at)`
- `(is_verified, role)`
- `(user, is_used, is_invalidated)`

Migrations are included for both the accounts and events applications.

## Consistent API Errors

All API errors use a consistent structure:

    {
      "detail": "Descriptive message",
      "code": "error_code"
    }

A centralized DRF exception handler normalizes validation errors, authentication errors, permission errors, and database integrity errors.

Examples of application-specific error codes include:

- `weak_password`
- `duplicate_email`
- `username_not_accepted`
- `invalid_capacity`
- `invalid_dates`
- `event_full`
- `already_enrolled`
- `enrollment_canceled`
- `otp_expired`
- `otp_attempts_exhausted`

## Configuration

Environment-specific configuration is handled through environment variables using `python-decouple`.

The repository contains `.env.example` as a safe configuration template.

The actual `.env` file is ignored by Git.

Secrets and local database files are not committed.

## Setup

Create and activate a virtual environment:

    python3 -m venv .venv
    source .venv/bin/activate

Install dependencies:

    pip install -r requirements.txt

Create the environment file:

    cp .env.example .env

Configure PostgreSQL connection details in `.env`.

Run the Django system check:

    python manage.py check

Check that no migrations are missing:

    python manage.py makemigrations --check

Apply migrations:

    python manage.py migrate

Start the development server:

    python manage.py runserver

## Running the Automated Tests

Run the complete test suite:

    python manage.py test apps.events.tests apps.accounts.tests apps.common.tests -v 2

For PostgreSQL verification:

    USE_SQLITE=False python manage.py test apps.events.tests apps.accounts.tests apps.common.tests -v 2

The test suite covers:

- Signup
- Email validation
- Duplicate email handling
- Username rejection
- Password validation
- OTP verification
- OTP expiration
- OTP attempt limits
- OTP replay protection
- OTP resend behavior
- Authentication
- JWT login
- Role permissions
- Event creation
- Event validation
- Event ownership
- Event search
- Event ordering
- Enrollment
- Cancellation
- Re-enrollment
- Unlimited-capacity events
- Capacity boundaries
- Consistent error responses
- PostgreSQL concurrent enrollment
- Same-seeker concurrent enrollment

## Final Verification

The final implementation was verified against PostgreSQL 16.

Verification results:

- Django system check: passed
- Migration check: passed
- Database engine: PostgreSQL
- PostgreSQL database: `event_platform_db`
- Automated tests: `31/31 passed`
- Skipped tests: `0`
- Failed tests: `0`
- Dedicated PostgreSQL concurrency tests: passed
- Test database teardown: completed successfully

The final concurrency scenario verified that with capacity `10`, nine existing active enrollments, and five simultaneous enrollment attempts, exactly one additional enrollment succeeds and the final active count is exactly ten.

## Evaluation and Sample Data

No permanent seed data is required for evaluation.

The automated test suite creates isolated users, profiles, events, enrollments, and OTP scenarios automatically.

For evaluation, first configure PostgreSQL and run migrations:

    python manage.py check
    python manage.py makemigrations --check
    python manage.py migrate

Then run:

    python manage.py test apps.events.tests apps.accounts.tests apps.common.tests -v 2

The development server can also be started for manual API evaluation:

    python manage.py runserver

## Known Limitations

- Email delivery uses Django's console email backend for this assignment. A production deployment would use SMTP or a transactional email provider.
- API rate limiting is not enabled. Production deployment should add throttling for signup, login, and OTP resend endpoints.
- Docker configuration is not included because Docker is optional for the assignment.
- OpenAPI/Swagger documentation is not included.
- The project is designed as a compact assignment backend rather than a complete production deployment platform.

## What I Would Improve With Another Day

With another day, I would:

- Add OpenAPI/Swagger API documentation.
- Add Docker and Docker Compose configuration for reproducible PostgreSQL setup.
- Add CI automation for tests, migrations, and code quality checks.
- Add higher-volume integration/load tests for concurrency behavior.
- Add production email delivery.
- Add API rate limiting and monitoring.
- Add structured application logging and observability.
- Add an optional management command for generating demonstration data.

## Engineering Documentation

The repository includes three required engineering documents.

### DECISIONS.md

Documents non-trivial architectural decisions, alternatives considered, selected approaches, and trade-offs.

### DEBUGGING.md

Documents real development and testing issues including symptoms, diagnosis, root causes, fixes, and verification.

### PROMPT_LOG.md

Documents material AI usage, prompts, implementation decisions, corrections, and verification.

The prompt log also includes concrete examples of issues identified in AI-generated work and how they were corrected through engineering investigation and testing.

## Git History

The repository uses meaningful incremental commits rather than a single final assignment dump.

The implementation history covers:

1. Foundation and project setup
2. Authentication and OTP subsystem
3. OTP transaction and locking improvements
4. Event management and enrollment lifecycle
5. PostgreSQL concurrency testing
6. Query performance optimization
7. Final verification and documentation

## Submission Status

The implementation is ready for submission.

The repository contains:

- Django REST API implementation
- Authentication and JWT
- OTP verification and security controls
- Seeker and Facilitator roles
- Event CRUD
- Event search and filtering
- Pagination
- Enrollment and cancellation
- Re-enrollment lifecycle
- PostgreSQL concurrency protection
- Database constraints and indexes
- Migrations
- Automated tests
- `DECISIONS.md`
- `DEBUGGING.md`
- `PROMPT_LOG.md`
- `README.md`
- Environment configuration example
- Meaningful Git commit history