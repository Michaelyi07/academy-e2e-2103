# negative_check.md — 反向核对（proposal Evidence Step 3 承诺）

目的：证明断言是真断言——破坏 mock 契约后对应测试必须变红，不得静默通过。

## 环境
- Windows Server (win32), Python 3.13.14, pytest 9.2.0
- PostgreSQL 16.9 @ 127.0.0.1:5433 (test db: academy_e2e_2103)
- 交付 venv: D:/tmp/delivery-venvs/2103（fastapi 0.165.0 / sqlalchemy 2.1.9 / alembic / psycopg 3 / httpx）

## 步骤 1：临时修改 mocks/crm_service.py —— create_interaction 响应去掉 interaction_id 字段

## 命令与原始输出（契约破坏态）
```
$ DATABASE_URL=postgresql://postgres@127.0.0.1:5433/academy_e2e_2103 python -m pytest -q tests/integration/test_flow2_member_benefit.py
srccademy\clients.py:26: RuntimeError
=========================== short test summary info ===========================
FAILED tests/integration/test_flow2_member_benefit.py::test_flow2_member_benefit
1 failed in 8.63s
```
失败点：academy/clients.py _check() 契约校验 raise
RuntimeError: crm_interaction contract violation: missing keys ['interaction_id'] ...

## 步骤 2：还原 crm_service.py 后全量重跑
```
$ DATABASE_URL=... python -m pytest -q tests/integration/
.....        [100%]
5 passed in 10.54s
```

结论：flow2 的 CRM 断言依赖真实契约响应；契约破坏 → 测试红；还原 → 全绿。
符合 proposal 承诺「a mock contract mismatch raises, never silently passes on stale DB state」。
