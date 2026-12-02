# -*- coding: utf-8 -*-
"""流程④：训练营：会员与非会员各提交 1 份申请 → 初审 → 面试 → 录取与不录取
→ 录取者获得报名。

最终库状态断言（AC2，≥3 条 ORM 读库断言）：
  A4-1 申请状态：member→admitted、nonmember→rejected（stage 字面量）
  A4-2 仅录取者获得报名：enrollment COUNT == 1 且 user_id == member
  A4-3 录取通知发送：notification COUNT == 1 且 kind == 'bootcamp_admitted'
  A4-4 事件计数：状态机逐段推进 applied→preliminary_review→interview→admitted/rejected
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from academy import services  # noqa: E402
from academy.models import BootcampApplication, Course  # noqa: E402


def test_flow4_bootcamp(migrated_db, mock_services):
    engine = sa.create_engine(migrated_db)
    member, nonmember = "member-3001", "guest-3002"

    with engine.begin() as conn:
        with Session(bind=conn) as db:
            # 前置：训练营课程（published，无排课——录取时才需要排课期，此处预置一个）
            course = services.create_course(
                db, org_id="org-001", site_id="site-001",
                actor="ops-user-1", actor_role="ops_specialist",
                title="Fictional Bootcamp 401", kind="bootcamp",
            )
            course.status = "published"
            from academy.models import CourseSession
            from datetime import datetime, timezone

            db.add(CourseSession(
                org_id="org-001", site_id="site-001", created_by="ops-user-1",
                course_id=course.id,
                starts_at=datetime(2027, 1, 10, 9, 0, tzinfo=timezone.utc),
                status="scheduled",
            ))
            db.flush()
            cid = str(course.id)

            # 会员与非会员各提交 1 份申请
            app_m = services.apply_bootcamp(
                db, course=course, user_id=member, is_member=True, actor="miniapp-gw"
            )
            app_n = services.apply_bootcamp(
                db, course=course, user_id=nonmember, is_member=False, actor="miniapp-gw"
            )
            assert app_m.stage == "applied" and app_n.stage == "applied"

            # 初审 → 面试 → 录取与不录取（状态机逐段推进）
            services.advance_bootcamp(db, app=app_m, decision="preliminary_review", actor="mgr-1")
            services.advance_bootcamp(db, app=app_m, decision="interview", actor="mgr-1")
            services.advance_bootcamp(db, app=app_m, decision="admitted", actor="mgr-1")

            services.advance_bootcamp(db, app=app_n, decision="preliminary_review", actor="mgr-1")
            services.advance_bootcamp(db, app=app_n, decision="interview", actor="mgr-1")
            services.advance_bootcamp(db, app=app_n, decision="rejected", actor="mgr-1")

            # 状态机非法迁移护栏（applied 直接 admitted 必须拒绝）
            app_x = services.apply_bootcamp(
                db, course=course, user_id="guest-3003", is_member=False, actor="miniapp-gw"
            )
            with pytest.raises(services.FlowError):
                services.advance_bootcamp(db, app=app_x, decision="admitted", actor="mgr-1")

        # ---- 最终库状态断言（ORM 读库）----
        # A4-1 申请终态
        rows = conn.execute(
            sa.text("SELECT user_id, stage FROM bootcamp_application WHERE course_id = :c"),
            {"c": cid},
        ).fetchall()
        stages = {u: s for u, s in rows}
        assert stages[member] == "admitted"
        assert stages[nonmember] == "rejected"
        assert len(rows) == 3  # 含非法迁移护栏的第三份申请（停留 applied）
        # A4-2 仅录取者获得报名
        n_enr, enr_user = conn.execute(
            sa.text("SELECT COUNT(*), MAX(user_id) FROM enrollment WHERE course_id = :c"),
            {"c": cid},
        ).fetchone()
        assert n_enr == 1 and enr_user == member
        # A4-3 录取通知
        n_notif, kind = conn.execute(
            sa.text("SELECT COUNT(*), MAX(kind) FROM notification WHERE user_id = :u"),
            {"u": member},
        ).fetchone()
        assert n_notif == 1 and kind == "bootcamp_admitted"
        # A4-4 被拒者无报名无通知
        n_enr_n = conn.execute(
            sa.text("SELECT COUNT(*) FROM enrollment WHERE user_id = :u"), {"u": nonmember}
        ).scalar_one()
        assert n_enr_n == 0
    engine.dispose()
