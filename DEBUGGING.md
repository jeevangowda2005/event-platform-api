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
