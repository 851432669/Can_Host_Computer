# Local History Account Isolation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ensure every Local offline account, including ADMIN, can query only its own flashing history.

**Architecture:** Make the authenticated operator a required input to the audit-store query so account scoping applies to count, pagination, and rows in one SQL predicate. The main window supplies the current session username.

**Tech Stack:** Python 3, SQLite, unittest, PyQt6 application boundary

## Global Constraints

- USER and ADMIN accounts have identical own-record-only history visibility.
- Username matching is case-insensitive.
- Records with null or empty `operator_username` are not visible to logged-in accounts.
- Preserve all unrelated workspace changes.

---

### Task 1: Storage-level account isolation

**Files:**
- Modify: `Local/CanPython_Local/tests/test_audit_history.py`
- Modify: `Local/CanPython_Local/app/storage/audit.py`

**Interfaces:**
- Consumes: `upgrade_records.operator_username`
- Produces: `query_usage_logs(operator_username: str, start_epoch_ms: int | None = None, end_epoch_ms: int | None = None, hardware_id: str = "", page: int = 1, page_size: int = 20) -> dict[str, object]` and `recent_usage_logs(operator_username: str, limit: int = 200) -> list[dict[str, object]]`

- [ ] **Step 1: Write the failing isolation test**

  Add two users' completed records plus an unowned legacy record, then assert each account receives only its own rows and totals, with case-insensitive lookup.

- [ ] **Step 2: Run test to verify it fails**

  Run `python -m unittest tests.test_audit_history -v` from `Local/CanPython_Local`; expect failure because queries are not scoped by account.

- [ ] **Step 3: Implement the minimal SQL filter**

  Require a non-empty operator username and prepend `u.operator_username = ? COLLATE NOCASE` to the shared count-and-row conditions.

- [ ] **Step 4: Update current tests and run them**

  Pass `tester` to existing calls and rerun `python -m unittest tests.test_audit_history -v`; expect all tests to pass.

### Task 2: Authenticated GUI query boundary

**Files:**
- Modify: `Local/CanPython_Local/app/gui/main_window.py`
- Test: `Local/CanPython_Local/tests/test_audit_history.py`

**Interfaces:**
- Consumes: `MainWindow._operator_username`
- Produces: storage calls whose first argument is the current authenticated username

- [ ] **Step 1: Pass the current operator into every history query**

  Change `_query_usage_history()` to call `query_usage_logs(self._operator_username, start_ms, end_ms, hardware_id, page, page_size)`.

- [ ] **Step 2: Search all call sites**

  Run `rg -n "query_usage_logs\\(|recent_usage_logs\\(" Local/CanPython_Local -g "*.py"` and verify every caller supplies an account.

### Task 3: Final verification

- [ ] **Step 1: Run the complete relevant regression suite**

  Run the audit history and available GUI-history tests, report any environment dependency that prevents a test from executing, and inspect `git diff --check` plus the scoped diff.
