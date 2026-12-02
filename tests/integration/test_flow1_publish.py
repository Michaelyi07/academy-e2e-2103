# -*- coding: utf-8 -*-
"""流程①：运营专员建课 → 排课（同步活动）→ 提交审核 → 运营主管审批发布。

最终库状态断言（AC2，≥3 条 ORM 读库断言）：
  A1-1 course.status == 'published'（字面量，订单原文「审批发布」）
  A1-2 活动模块 mock 收到同步记录（activity state 1 条，session_id/course_id 匹配）
  A1-3 course_session 1 条、status == 'scheduled'
  A1-4 事件计数：checkin_event COUNT == 0（发布流程不产生签到）
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import sqlalchemy as sa

ROOT = Path(__file__).resolve().parents[2]
for p in (str(ROOT), str(ROOT / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

from academy import services  # noqa: E402
from academy.clients import activity_state  # noqa: E402
from academy.models import Course, CourseSession  # noqa: E402


def test_flow1_publish(migrated_db, mock_services):
    engine = sa.create_engine(migrated_db)
    starts_at = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)

    with engine.begin() as conn:
        # ① 运营专员建课
        with sa.orm.Session(bind=conn) as db:
            course = services.create_course(
                db, org_id="org-001", site_id="site-001",
                actor="ops-user-1", actor_role="ops_specialist",
                title="Fictional Academy Course 101", kind="benefit",
            )
            # 排课（同步活动 → mock 服务真实 HTTP）
            session_row = services.schedule_session(
                db, course=course, actor="ops-user-1", starts_at=starts_at
            )
            # 提交审核
            services.submit_course_for_review(db, course=course, actor="ops-user-1")
            assert course.status == "pending_review"
            sid, cid = str(session_row.id), str(course.id)

        # 运营主管审批发布
        with sa.orm.Session(bind=conn) as db:
            course = db.get(Course, course.id)
            services.approve_and_publish(
                db, course=course, actor="mgr-user-1", actor_role="ops_manager"
            )

        # ---- 最终库状态断言（ORM 读库）----
        # A1-1 课程已发布
        status = conn.execute(
            sa.text("SELECT status FROM course WHERE id = :i"), {"i": cid}
        ).scalar_one()
        assert status == "published"
        # A1-2 活动模块收到同步（事件数量断言）
        acts = activity_state()["activities"]
        assert len(acts) == 1
        assert acts[0]["session_id"] == sid
        assert acts[0]["course_id"] == cid
        assert acts[0]["title"] == "Fictional Academy Course 101"
        # A1-3 课期排课状态
        sess_status, n_sess = conn.execute(
            sa.text("SELECT status, COUNT(*) FROM course_session WHERE id = :i GROUP BY status"),
            {"i": sid},
        ).fetchone()
        assert n_sess == 1 and sess_status == "scheduled"
        # A1-4 事件计数：无签到事件
        n_checkin = conn.execute(sa.text("SELECT COUNT(*) FROM checkin_event")).scalar_one()
        assert n_checkin == 0
    engine.dispose()
