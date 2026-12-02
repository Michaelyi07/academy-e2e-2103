# -*- coding: utf-8 -*-
"""verify_gates.py — 验收标准逐条机械核验（退出码 0=全过）。

AC1: 5 条流程测试全部通过（收集数=5 且全过）
AC2: 每条流程 ≥3 条最终库状态断言（AST 静态计数 assert 语句）
AC3: README 含单命令运行说明与 mock 契约来源表
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent
FLOWS = [
    "test_flow1_publish.py",
    "test_flow2_member_benefit.py",
    "test_flow3_nonmember_public.py",
    "test_flow4_bootcamp.py",
    "test_flow5_cancel.py",
]

results: list[tuple[str, bool, str]] = []


def gate(name: str, ok: bool, detail: str) -> None:
    results.append((name, ok, detail))


def main() -> None:
    # AC1: pytest 真实运行（需要 DATABASE_URL 指向 PG16 测试库）
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/integration/"],
        cwd=str(ROOT), capture_output=True, text=True, timeout=600,
    )
    m = re.search(r"(\d+) passed", run.stdout or "")
    n_passed = int(m.group(1)) if m else 0
    gate("AC1 five flows pass (pytest)", run.returncode == 0 and n_passed == 5,
         f"exit={run.returncode}, '{n_passed} passed'")

    # AC2: 每流程模块 AST 统计 assert 数量（≥3）
    for f in FLOWS:
        tree = ast.parse((ROOT / "tests" / "integration" / f).read_text(encoding="utf-8"))
        n_assert = sum(isinstance(n, ast.Assert) for n in ast.walk(tree))
        gate(f"AC2 {f} >=3 DB-state assertions", n_assert >= 3, f"{n_assert} asserts")

    # AC3: README 单命令 + mock 契约来源
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    has_cmd = "python -m pytest -q tests/integration/" in readme
    has_contract = "Mock service contract source" in readme and "POST /activities" in readme \
        and "POST /interactions" in readme
    gate("AC3 README single command + contract source", has_cmd and has_contract,
         f"command={has_cmd}, contract_table={has_contract}")

    print("=" * 60)
    ok_all = True
    for name, ok, detail in results:
        ok_all = ok_all and ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}\n       {detail}")
    print("=" * 60)
    print("ALL GATES:", "PASS" if ok_all else "FAIL")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
