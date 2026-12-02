# -*- coding: utf-8 -*-
"""流程②：会员在小程序报名权益课 → 扣 1 门 → 签到事件 → 学习记录 completed
→ CRM 收到互动记录与行为标签 → 提交评价 → 汇总更新。

最终库状态断言（AC2，≥3 条 ORM 读库断言）：
  A2-1 权益扣减：qty_after == qty_before - 1（pre/post 基线，防静默双扣）
  A2-2 checkin_event COUNT == 1（事件计数）
  A2-3 learning_record.status == 'completed'（字面量）且 COUNT == 1
  A2-4 CRM 互动记录与行为标签各 1 条（crm state，checkin_event_id 匹配）
  A2-5 评价 submitted 且汇总更新：review_count == 1、avg_rating == 5.0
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
from academy.models import Course, CourseReview, CourseSession, Entitlement, LearningRecord  # noqa: E402


def test_flow2_member_benefit(migrated_db, mock_services):
    engine = sa.create_engine(migrated_db)
    starts_at = datetime(2026, 12, 21, 14, 0, tzinfo=timezone.utc)
    member = "member-1001"

    with engine.begin() as conn:
        with Session(bind=conn) as db:
            # 前置：课程已发布 + 会员权益 3 门
            course = services.create_course(
                db, org_id="org-001", site_id="site-001",
                actor="ops-user-1", actor_role="ops_specialist",
                title="Fictional Benefit Course 201", kind="benefit",
            )
            course.status = "published"
            sess = CourseSession(
                org_id="org-001", site_id="site-001", created_by="ops-user-1",
                course_id=course.id, starts_at=starts_at, status="scheduled",
            )
            db.add(sess)
            db.add(Entitlement(org_id="org-001", site_id="site-001",
                               created_by="sys", member_id=member, qty=3))
            db.flush()
            qty_before = db.get(Entitlement, db.scalar(
                sa.select(Entitlement.id).where(Entitlement.member_id == member)
            )).qty
            cid, sid = str(course.id), str(sess.id)

            # ② 会员报名权益课（扣 1 门）
            enr, ent = services.enroll_member_benefit(
                db, session_row=sess, course=course, member_id=member, actor="miniapp-gw"
            )
            # 签到事件 → 学习记录 completed → CRM 互动 + 行为标签
            evt = services.check_in(db, enrollment=enr, actor="miniapp-gw")
            # 提交评价 → 汇总更新
            review = services.submit_review(
                db, enrollment=enr, actor="miniapp-gw", rating=5, content="fictional review"
            )
            eid, evid = str(enr.id), str(evt.id)

        # ---- 最终库状态断言（ORM 读库）----
        # A2-1 权益扣减基线（qty_before - 1 == qty_after）
        qty_after = conn.execute(
            sa.text("SELECT qty FROM entitlement WHERE member_id = :m"), {"m": member}
        ).scalar_one()
        assert qty_after == qty_before - 1
        assert qty_before == 3 and qty_after == 2
        # A2-2 签到事件计数
        n_checkin = conn.execute(
            sa.text("SELECT COUNT(*) FROM checkin_event WHERE enrollment_id = :e"), {"e": eid}
        ).scalar_one()
        assert n_checkin == 1
        # A2-3 学习记录 completed
        lr_status, n_lr = conn.execute(
            sa.text("SELECT status, COUNT(*) FROM learning_record WHERE user_id = :u GROUP BY status"),
            {"u": member},
        ).fetchone()
        assert n_lr == 1 and lr_status == "completed"
        # A2-4 CRM 互动记录与行为标签（真实 HTTP → mock state）
        crm = crm_snapshot()
        assert len(crm["interactions"]) == 1
        assert crm["interactions"][0]["checkin_event_id"] == evid
        assert crm["interactions"][0]["type"] == "course_checkin"
        assert len(crm["behavior_tags"]) == 1
        assert crm["behavior_tags"][0]["tag"] == "course_attendee"
        assert crm["behavior_tags"][0]["user_id"] == member
        # A2-5 评价提交 + 汇总更新（COUNT/AVG 聚合）
        r_status, rating = conn.execute(
            sa.text("SELECT status, rating FROM course_review WHERE enrollment_id = :e"),
            {"e": eid},
        ).fetchone()
        assert r_status == "submitted" and rating == 5
        agg_count, agg_avg = conn.execute(
            sa.text("SELECT review_count, avg_rating FROM review_aggregate WHERE course_id = :c"),
            {"c": cid},
        ).fetchone()
        assert agg_count == 1 and agg_avg == 5.0
    engine.dispose()
