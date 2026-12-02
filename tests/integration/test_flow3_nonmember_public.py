# -*- coding: utf-8 -*-
"""流程③：非会员报名公开课 → 写入招商线索 → 签到后不生成学习记录。

最终库状态断言（AC2，≥3 条 ORM 读库断言）：
  A3-1 lead COUNT == 1 且 user_id/course_id/source 匹配（招商线索）
  A3-2 签到后 learning_record COUNT == 0（不生成学习记录，核心负向断言）
  A3-3 checkin_event COUNT == 1（签到事件仍发生，事件计数）
  A3-4 enrollment COUNT == 1 且 is_member == false
  A3-5 CRM 无互动记录（非会员签到不进 CRM，负向计数）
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
from academy.clients import crm_snapshot  # noqa: E402
from academy.models import Course, CourseSession  # noqa: E402


def test_flow3_nonmember_public(migrated_db, mock_services):
    engine = sa.create_engine(migrated_db)
    starts_at = datetime(2026, 12, 22, 9, 30, tzinfo=timezone.utc)
    nonmember = "guest-2001"

    with engine.begin() as conn:
        with Session(bind=conn) as db:
            # 前置：公开课已发布
            course = services.create_course(
                db, org_id="org-001", site_id="site-001",
                actor="ops-user-1", actor_role="ops_specialist",
                title="Fictional Public Course 301", kind="public",
            )
            course.status = "published"
            sess = CourseSession(
                org_id="org-001", site_id="site-001", created_by="ops-user-1",
                course_id=course.id, starts_at=starts_at, status="scheduled",
            )
            db.add(sess)
            db.flush()
            cid = str(course.id)

            # ③ 非会员报名公开课（写入招商线索）
            enr = services.enroll_nonmember_public(
                db, session_row=sess, course=course, user_id=nonmember, actor="miniapp-gw"
            )
            # 签到（会员分支不触发：无学习记录、无 CRM 记录）
            services.check_in(db, enrollment=enr, actor="miniapp-gw")

        # ---- 最终库状态断言（ORM 读库）----
        # A3-1 招商线索写入
        n_lead, lead_user, lead_src = conn.execute(
            sa.text("SELECT COUNT(*), MAX(user_id), MAX(source) FROM lead WHERE course_id = :c"),
            {"c": cid},
        ).fetchone()
        assert n_lead == 1 and lead_user == nonmember
        assert lead_src == "public_course_enroll"
        # A3-2 签到后不生成学习记录（核心负向）
        n_lr = conn.execute(
            sa.text("SELECT COUNT(*) FROM learning_record WHERE user_id = :u"),
            {"u": nonmember},
        ).scalar_one()
        assert n_lr == 0
        # A3-3 签到事件仍发生（事件计数）
        n_checkin = conn.execute(sa.text("SELECT COUNT(*) FROM checkin_event")).scalar_one()
        assert n_checkin == 1
        # A3-4 报名记录：非会员 1 条
        n_enr, is_member = conn.execute(
            sa.text("SELECT COUNT(*), BOOL_OR(is_member) FROM enrollment WHERE user_id = :u"),
            {"u": nonmember},
        ).fetchone()
        assert n_enr == 1 and is_member is False
        # A3-5 CRM 无互动记录（负向事件计数）
        crm = crm_snapshot()
        assert len(crm["interactions"]) == 0
        assert len(crm["behavior_tags"]) == 0
    engine.dispose()
