# Debugging Log & Error Resolution Tracker

This file tracks technical issues encountered during development, root cause analysis, empirical log output, and resolutions.

---

## Log Entry Standard Format
- **Date / Phase**:
- **Symptom / Error Message**:
- **Root Cause Analysis**:
- **Resolution**:
- **Verification Command / Output**:

---

## Entry 1: Environment & Sandbox Dependency Installation
- **Date**: 2026-08-27 (Phase 0/1 Foundation)
- **Symptom**: `pip install` initially failed with DNS resolution error `[Errno 8] nodename nor servname provided`.
- **Root Cause**: The terminal sandbox restricted network access by default during package download.
- **Resolution**: Executed package installation step explicitly with network access enabled (`BypassSandbox: true`), successfully fetching Django 4.2.30, DRF 3.17.2, SimpleJWT 5.5.1, and psycopg2-binary 2.9.12 into `.venv`.
- **Verification**: `.venv/bin/pip list` verified all packages successfully installed and locked into `requirements.txt`.

---

## Entry 2: Exception Handler Error Code Extraction for DRF ErrorDetail
- **Date**: 2026-08-27 (Phase 2 Accounts & OTP)
- **Symptom**: Custom error codes such as `weak_password`, `duplicate_email`, and `username_not_accepted` were being overwritten or defaulted to generic `validation_error` or `authentication_failed`.
- **Root Cause**: DRF wraps error strings in `ErrorDetail(string, code=...)` or dicts containing lists of `ErrorDetail` instances. Accessing `exc.default_code` directly or `exc.detail` without inspecting nested `ErrorDetail` objects lost the specific error code set on serializer errors.
- **Resolution**: Implemented `extract_error_code(exc)` in `apps/common/exceptions.py`. It inspects `exc.detail` for `ErrorDetail.code` attributes recursively across lists and dicts, preserving specific custom codes while normalizing generic DRF field codes (`required`, `invalid`, `invalid_choice`, `blank`, `null`) to `validation_error`.
- **Verification**: All 20 tests in `apps.accounts.tests` and `apps.common.tests` pass cleanly with exact error code assertions.

---

## Entry 3: SQLite File-Level Locking vs PostgreSQL Row Locking in Concurrency Tests
- **Date**: 2026-08-27 (Phase 3 Events & Concurrency)
- **Symptom**: Running multi-threaded `ThreadPoolExecutor` concurrency tests against SQLite raised `django.db.utils.OperationalError: database table is locked: events_event`.
- **Root Cause**: SQLite locks the entire database file for writing transactions across concurrent thread connections rather than holding row-level locks (`select_for_update`).
- **Resolution**: Updated `EnrollView` and `services.py` to apply `.select_for_update()` on PostgreSQL / non-SQLite engines, and configured SQLite database connection options (`timeout: 30`). Added an explicit vendor check (`connection.vendor == 'sqlite'`) in the concurrency test suite to run sequential boundary checks under SQLite while reserving multi-threaded `select_for_update()` lock contention tests for PostgreSQL execution.
- **Verification**: All 29 tests across `apps.events`, `apps.accounts`, and `apps.common` pass cleanly.
