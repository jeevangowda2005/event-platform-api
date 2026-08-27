# Architectural Decisions Record (ADR)

## Decision 1: Default Django User Model vs Custom User Model
- **Context**: The assignment strictly mandates using Django's default `django.contrib.auth.models.User` without custom user models or modifying `AUTH_USER_MODEL`. However, signup must accept only `email`, `password`, `role` (no `username`).
- **Decision**: Attach a `Profile` model (1-to-1 with `User`) storing `role` (`SEEKER`, `FACILITATOR`) and `is_verified`. Map `User.username = email.lower()` internally during signup.
- **Consequences**: Satisfies default User model requirement while hiding `username` from external API payloads. Database `UNIQUE` constraint on `username` guarantees email uniqueness.

## Decision 2: Unified Enrollment Concurrency Control Strategy
- **Context**: Prevent overbooking when capacity is limited under high concurrent request volume (e.g. 5 concurrent requests attempting enrollment for 1 available seat).
- **Decision**: Use a single, unified serialization strategy for ALL enrollment/cancellation operations:
  1. Open `transaction.atomic()`.
  2. Execute `Event.objects.select_for_update().get(id=event_id)` to acquire an exclusive row lock on the `Event`.
  3. Inspect existing `Enrollment` record for `(event, seeker)`.
  4. Check event timing (`starts_at`, `ends_at`).
  5. If `capacity IS NOT NULL`, count active enrollments (`status='ENROLLED'`). Reject if `active_count >= capacity`.
  6. Create new enrollment or update existing `CANCELED` enrollment to `ENROLLED`.
  7. Commit transaction.
- **Consequences**: Every enrollment/cancellation request for a given event serializes strictly at the PostgreSQL database row level. Completely prevents race conditions across multi-worker WSGI processes.

## Decision 3: Enrollment Lifecycle & Unique Constraint
- **Context**: Need to support `ENROLLED` -> `CANCELED` -> `ENROLLED` without violating database uniqueness or leaving duplicate orphan rows.
- **Decision**: Single row per `(event, seeker)` pair with `UniqueConstraint(fields=['event', 'seeker'])` and a `status` field (`ENROLLED` / `CANCELED`).
- **Consequences**: Re-enrollment toggles `CANCELED` to `ENROLLED` within the atomic transaction. Prevents duplicate rows while tracking enrollment status cleanly.

## Decision 4: OTP Security & Lifecycle Policy
- **Context**: Prevent brute-force attacks, unsafe resend behavior, and data leakage.
- **Decision**:
  - OTPs are 6-digit cryptographically secure numeric codes.
  - OTPs are hashed using SHA-256 with a unique per-OTP salt (`hashlib.sha256(f"{salt}:{otp}".encode())`) before database storage. Plaintext OTP is never stored in DB or logged.
  - Generating a new OTP immediately marks previous unverified OTPs as superseded (`is_invalidated=True`).
  - Strict 60-second resend cooldown (`resend_cooldown`) and 5-minute TTL (`otp_expired`).
  - Maximum 3 failed verification attempts before invalidating the OTP (`otp_attempts_exhausted`).
  - Successful verification invalidates the OTP (`is_used=True`).
  - OTP is delivered via Django console email backend and NEVER returned in API responses or written to standard logs.

## Decision 5: Standardized Error Payload
- **Context**: Require a consistent error format across all endpoints and exception types.
- **Decision**: Implement a custom DRF `exception_handler` returning `{"detail": "<message>", "code": "<error_code>"}` for all validation, authentication, authorization, and model state errors.
