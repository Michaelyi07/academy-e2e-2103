# negative_check.md — reverse check on assertion authenticity

Purpose: prove the assertions are real — breaking the mock contract must turn the corresponding test red (client-side contract validation raises), never pass silently.

## Environment
- Windows Server (win32), Python 3.13.14, pytest 9.2.0
- PostgreSQL 16.9 @ 127.0.0.1:5433 (test db: academy_e2e_2103)
- Delivery venv: isolated venv (fastapi 0.165.0 / sqlalchemy 2.1.9 / alembic / psycopg 3 / httpx)

## Step 1: temporarily modify `mocks/crm_service.py` — `create_interaction` response no longer contains the `interaction_id` field

## Command and raw output (contract broken)
```
$ DATABASE_URL=postgresql://postgres@127.0.0.1:5433/academy_e2e_2103 python -m pytest -q tests/integration/test_flow2_member_benefit.py
src\academy\clients.py:26: RuntimeError
=========================== short test summary info ===========================
FAILED tests/integration/test_flow2_member_benefit.py::test_flow2_member_benefit
1 failed in 8.63s
```
Failure point: `academy/clients.py::_check` contract validation raises
`RuntimeError: crm_interaction contract violation: missing keys ['interaction_id'] ...`

## Step 2: restore `crm_service.py`, full suite rerun
```
$ DATABASE_URL=... python -m pytest -q tests/integration/
.....        [100%]
5 passed in 10.54s
```

## Conclusion
Flow 2's CRM assertions depend on the real contract response; breaking the contract turns the test red, restoring it returns the suite to green. A mock contract mismatch raises and never silently passes.
