# -*- coding: utf-8 -*-
"""tests/integration/conftest.py — 集成测试公共夹具。

机制（投标承诺逐条）：
- 每会话起真实 HTTP mock 服务（activity/crm），测试端经 academy.clients 走真实 HTTP，契约真实性有保证；
- 测试库 = PostgreSQL 16（DATABASE_URL 环境变量，验收标准要求的运行环境）；
- 每次建库走 alembic upgrade head（禁 create_all 绕迁移）；
- 每条测试前 TRUNCATE 全部业务表 + 重置两个 mock 服务状态。
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
for p in (str(ROOT), str(SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

import sqlalchemy as sa  # noqa: E402

ACTIVITY_PORT = int(os.environ.get("ACTIVITY_PORT", "8101"))
CRM_PORT = int(os.environ.get("CRM_PORT", "8102"))
ACTIVITY_URL = f"http://127.0.0.1:{ACTIVITY_PORT}"
CRM_URL = f"http://127.0.0.1:{CRM_PORT}"

ALL_TABLES = [
    "checkin_event", "learning_record", "course_review", "review_aggregate",
    "notification", "bootcamp_application", "lead", "enrollment",
    "entitlement", "course_session", "course",
]


def _port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _wait_health(url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError(f"mock service not healthy: {url}")


@pytest.fixture(scope="session", autouse=True)
def mock_services():
    """启动真实 HTTP mock 服务（子进程，会话级共享）。"""
    os.environ["MOCK_ACTIVITY_URL"] = ACTIVITY_URL
    os.environ["MOCK_CRM_URL"] = CRM_URL

    procs = []
    for name, port, py in (
        ("activity", ACTIVITY_PORT, str(ROOT / "mocks" / "activity_service.py")),
        ("crm", CRM_PORT, str(ROOT / "mocks" / "crm_service.py")),
    ):
        if not _port_open(port):
            procs.append(
                subprocess.Popen(
                    [sys.executable, py],
                    env={**os.environ, "PYTHONPATH": str(ROOT)},
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )
    try:
        _wait_health(ACTIVITY_URL)
        _wait_health(CRM_URL)
        yield {"activity": ACTIVITY_URL, "crm": CRM_URL}
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            p.wait(timeout=5)


def _require_db_url() -> str:
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        pytest.fail("DATABASE_URL env var is required (PostgreSQL 16 test database)")
    return url


@pytest.fixture(scope="session", autouse=True)
def migrated_db(mock_services):
    """会话级：确认 PG16 测试库 + alembic upgrade head（每次建库走迁移，禁 create_all）。"""
    url = _require_db_url()
    env = {**os.environ, "DATABASE_URL": url}
    r = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=120,
    )
    if r.returncode != 0:
        pytest.fail(f"alembic upgrade head failed:\n{r.stdout}\n{r.stderr}")
    yield url


@pytest.fixture(autouse=True)
def clean_db(migrated_db):
    """每条测试前：TRUNCATE 全部业务表 + 重置 mock 状态（per-flow fixture 承诺）。"""
    engine = sa.create_engine(migrated_db)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            f"TRUNCATE {', '.join(ALL_TABLES)} RESTART IDENTITY CASCADE"
        )
    engine.dispose()
    # 重置两个 mock 服务内存状态（POST /_test/reset）
    for port in (ACTIVITY_PORT, CRM_PORT):
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/_test/reset", method="POST"
        )
        urllib.request.urlopen(req, timeout=5).read()
    yield


@pytest.fixture
def db_session(migrated_db):
    """每条测试独立 ORM 会话（autocommit 测试块用 engine.begin）。"""
    engine = sa.create_engine(migrated_db)
    conn = engine.connect()
    yield conn
    conn.rollback()
    conn.close()
    engine.dispose()
