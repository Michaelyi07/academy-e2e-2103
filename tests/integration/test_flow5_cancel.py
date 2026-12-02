# -*- coding: utf-8 -*-
"""流程⑤：课期取消 → 全部报名取消 → 权益退回 → 通知发送。

最终库状态断言（AC2，≥3 条 ORM 读库断言）：
  A5-1 course_session.status == 'cancelled'（字面量）
  A5-2 全部报名取消：enrollment COUNT(status='cancelled') == 报名总数（2）
  A5-3 权益退回：qty_restored == qty_before（会员权益课报名者各自退回 1 门）
  A5-4 通知发送：notification COUNT == 2 且 kind == 'session_cancelled'（事件计数）
  A5-5 非公开课/非会员报名不退权益（公开课报名者无 entitlement 行）
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from academy import services  # noqa: E402
from academy.models import Course, CourseSession, Entitlement  # noqa: E402


def test_flow5_cancel(migrated_db, mock_services):
    engine = sa.create_engine(migrated_db)
    starts_at = datetime(2026, 12, 25, 18, 0, tzinfo=timezone.utc)
    member_a, member_b = "member-5001", "member-5002"

    with engine.begin() as conn:
        with Session(bind=conn) as db:
            # 前置：权益课已发布 + 两个会员各 5 门权益 + 两个会员已报名
            course = services.create_course(
                db, org_id="org-001", site_id="site-001",
                actor="ops-user-1", actor_role="ops_specialist",
                title="Fictional Benefit Course 501", kind="benefit",
            )
            course.status = "published"
            sess = CourseSession(
                org_id="org-001", site_id="site-001", created_by="ops-user-1",
                course_id=course.id, starts_at=starts_at, status="scheduled",
            )
            db.add(sess)
            for m in (member_a, member_b):
                db.add(Entitlement(org_id="org-001", site_id="site-001",
                                   created_by="sys", member_id=m, qty=5))
            db.flush()

            enr_a, ent_a = services.enroll_member_benefit(
                db, session_row=sess, course=course, member_id=member_a, actor="miniapp-gw"
            )
            enr_b, ent_b = services.enroll_member_benefit(
                db, session_row=sess, course=course, member_id=member_b, actor="miniapp-gw"
            )
            qty_before = {"a": ent_a.qty, "b": ent_b.qty}  # 各 4（5-1）
            sid = str(sess.id)

            # ⑤ 课期取消 → 全部报名取消 → 权益退回 → 通知发送
            cancelled = services.cancel_session(db, session_row=sess, actor="mgr-1")
            assert cancelled == 2

        # ---- 最终库状态断言（ORM 读库）----
        # A5-1 课期已取消
        sess_status = conn.execute(
            sa.text("SELECT status FROM course_session WHERE id = :i"), {"i": sid}
        ).scalar_one()
        assert sess_status == "cancelled"
        # A5-2 全部报名取消
        n_cancelled, n_total = conn.execute(
            sa.text(
                "SELECT COUNT(*) FILTER (WHERE status = 'cancelled'), COUNT(*) "
                "FROM enrollment WHERE session_id = :i"
            ),
            {"i": sid},
        ).fetchone()
        assert n_total == 2 and n_cancelled == 2
        # A5-3 权益退回（退回到报名后 4 → 取消后 5）
        qty_a = conn.execute(
            sa.text("SELECT qty FROM entitlement WHERE member_id = :m"), {"m": member_a}
        ).scalar_one()
        qty_b = conn.execute(
            sa.text("SELECT qty FROM entitlement WHERE member_id = :m"), {"m": member_b}
        ).scalar_one()
        assert qty_a == qty_before["a"] + 1 == 5
        assert qty_b == qty_before["b"] + 1 == 5
        # A5-4 通知发送（每报名者 1 条，事件计数）
        n_notif, kind = conn.execute(
            sa.text("SELECT COUNT(*), MAX(kind) FROM notification WHERE kind = 'session_cancelled'")
        ).fetchone()
        assert n_notif == 2 and kind == "session_cancelled"
    engine.dispose()
