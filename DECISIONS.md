# Architectural Decisions Record (ADR)

## Decision 1: Default Django User Model

### Context
The assignment requires using Django's default User model and does not allow a custom User model. However, signup should accept email instead of username.

### Options Considered
1. Create a custom User model.
2. Use the default Django User model and store email in username.
3. Create a separate user identity table.

### Decision
Use Django's default User model.

During signup, the normalized lowercase email is stored in `User.username`.

A separate Profile model stores:
- role
- is_verified

### Trade-off
This satisfies the assignment requirement and keeps the API email-based. The trade-off is that the internal Django username field is used to store the email.

---

## Decision 2: Enrollment Concurrency

### Context
Multiple seekers can try to enroll in the same event at the same time. Without locking, the event capacity could be exceeded.

Example:

- Capacity = 10
- Current enrollments = 9
- 5 seekers try to enroll at the same time

Only one should succeed.

### Options Considered
1. Check capacity without database locking.
2. Use optimistic locking and retries.
3. Lock the Event row using `select_for_update()`.
4. Use only a database constraint.

### Decision
Use PostgreSQL row-level locking with `select_for_update()` inside `transaction.atomic()`.

The process is:

1. Start a transaction.
2. Lock the Event row.
3. Check the seeker's existing enrollment.
4. Check event timing.
5. Count active enrollments.
6. Check capacity.
7. Create or reactivate the enrollment.
8. Commit the transaction.

### Trade-off
This guarantees that concurrent enrollment requests for the same event are processed safely.

The trade-off is that requests for the same event must wait for the row lock. This is acceptable because preventing overbooking is more important than maximum concurrency.

---

## Decision 3: Enrollment Lifecycle

### Context
A seeker should be able to:

ENROLLED → CANCELED → ENROLLED

A simple unique `(event, seeker)` rule could cause problems if a new row is created after cancellation.

### Options Considered
1. Create a new row for every enrollment.
2. Allow duplicate enrollment rows.
3. Keep one row and change its status.
4. Use a partial unique constraint for active enrollments.

### Decision
Keep one Enrollment row for each `(event, seeker)` pair.

Use:

- `ENROLLED`
- `CANCELED`

The database has a unique constraint on:

`(event, seeker)`

When a canceled seeker enrolls again, the existing row is changed from `CANCELED` to `ENROLLED`.

### Trade-off
This prevents duplicate enrollment rows and supports re-enrollment.

The trade-off is that multiple enrollment cycles are represented using the same row and status changes instead of creating a new row for every cycle.

---

## Decision 4: OTP Security and Resend

### Context
OTP verification needs protection against brute-force attempts, replay attacks, expiry, and unsafe resend behavior.

### Options Considered
1. Store OTP in plaintext.
2. Store a simple hash.
3. Store a salted hash with expiry and attempt limits.
4. Return the OTP in the API response.

### Decision
Use a secure 6-digit OTP system.

Rules:

- OTP is randomly generated.
- OTP is 6 digits.
- Each OTP has a unique salt.
- Only the SHA-256 hash is stored.
- OTP expires after 5 minutes.
- Maximum 3 failed attempts are allowed.
- OTP becomes invalid after 3 failed attempts.
- Resend cooldown is 60 seconds.
- A new OTP immediately invalidates the previous OTP.
- OTP is invalidated after successful verification.
- OTP is never returned in an API response.
- Plaintext OTP is not stored in the database.
- Plaintext OTP is not written to normal application logs.
- OTP operations use `transaction.atomic()` and `select_for_update()`.

### Trade-off
This provides better protection against OTP guessing, replay, and database exposure.

The trade-off is that the OTP system requires additional database fields and transaction logic.

For this assignment, Django's console email backend is used, so the OTP can be seen in the development console for testing.

---

## Decision 5: Standard API Error Format

### Context
Different DRF errors can have different response formats. The assignment requires a consistent error structure.

### Options Considered
1. Use DRF's default error responses.
2. Handle errors separately inside every view.
3. Use one centralized exception handler.

### Decision
Use a centralized DRF exception handler.

All API errors follow this format:

```json
{
  "detail": "Descriptive message",
  "code": "error_code"
}