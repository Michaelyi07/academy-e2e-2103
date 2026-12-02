# -*- coding: utf-8 -*-
"""academy.services — 学院 v1 五条主流程的业务服务层。

流程（订单【本单范围】原文）：
① 运营专员建课 → 排课（同步活动）→ 提交审核 → 运营主管审批发布
② 会员在小程序报名权益课 → 扣 1 门 → 签到事件 → 学习记录 completed
   → CRM 收到互动记录与行为标签 → 提交评价 → 汇总更新
③ 非会员报名公开课 → 写入招商线索 → 签到后不生成学习记录
④ 训练营：会员与非会员各提交 1 份申请 → 初审 → 面试 → 录取与不录取 → 录取者获得报名
⑤ 课期取消 → 全部报名取消 → 权益退回 → 通知发送
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from . import clients
from .models import (
    BootcampApplication,
    CheckinEvent,
    Course,
    CourseReview,
    CourseSession,
    Enrollment,
    Entitlement,
    Lead,
    LearningRecord,
    Notification,
    ReviewAggregate,
)


class FlowError(Exception):
    """流程契约违规（例如契约校验失败、状态机非法迁移）。"""


# ---------- 流程①：建课 → 排课 → 提审 → 审批发布 ----------

def create_course(
    db: Session,
    *,
    org_id: str,
    site_id: str,
    actor: str,
    actor_role: str,
    title: str,
    kind: str,
) -> Course:
    if actor_role != "ops_specialist":
        raise FlowError("course creation is restricted to 运营专员 (ops_specialist)")
    course = Course(
        org_id=org_id, site_id=site_id, created_by=actor, created_by_role=actor_role,
        title=title, kind=kind, status="draft",
    )
    db.add(course)
    db.flush()
    return course


def schedule_session(
    db: Session, *, course: Course, actor: str, starts_at: Any
) -> CourseSession:
    """排课并同步到活动模块（同步活动）。契约校验失败即 raise（不静默吞）。"""
    session_row = CourseSession(
        org_id=course.org_id, site_id=course.site_id, created_by=actor,
        course_id=course.id, starts_at=starts_at, status="scheduled",
    )
    db.add(session_row)
    db.flush()
    resp = clients.activity_sync(
        {
            "org_id": course.org_id,
            "site_id": course.site_id,
            "session_id": str(session_row.id),
            "course_id": str(course.id),
            "title": course.title,
            "starts_at": starts_at.isoformat() if hasattr(starts_at, "isoformat") else str(starts_at),
        }
    )
    if "activity_id" not in resp:
        raise FlowError(f"activity service contract violation: missing activity_id in {resp!r}")
    return session_row


def submit_course_for_review(db: Session, *, course: Course, actor: str) -> Course:
    if course.status != "draft":
        raise FlowError(f"cannot submit course in status {course.status}")
    course.status = "pending_review"
    db.flush()
    return course


def approve_and_publish(db: Session, *, course: Course, actor: str, actor_role: str) -> Course:
    """运营主管审批发布。"""
    if actor_role != "ops_manager":
        raise FlowError("publish approval is restricted to 运营主管 (ops_manager)")
    if course.status != "pending_review":
        raise FlowError(f"cannot approve course in status {course.status}")
    course.status = "published"
    db.flush()
    return course


# ---------- 流程②：会员报名权益课 → 签到 → 评价 ----------

def enroll_member_benefit(
    db: Session, *, session_row: CourseSession, course: Course,
    member_id: str, actor: str,
) -> tuple[Enrollment, Entitlement]:
    """会员报名权益课：扣 1 门（qty_before - 1 == qty_after）。"""
    ent = db.scalar(select(Entitlement).where(Entitlement.member_id == member_id))
    if ent is None:
        raise FlowError(f"no entitlement for member {member_id}")
    if ent.qty < 1:
        raise FlowError("entitlement exhausted")
    ent.qty -= 1
    enr = Enrollment(
        org_id=course.org_id, site_id=course.site_id, created_by=actor,
        session_id=session_row.id, course_id=course.id,
        user_id=member_id, is_member=True, status="enrolled",
    )
    db.add(enr)
    db.flush()
    return enr, ent


def check_in(db: Session, *, enrollment: Enrollment, actor: str) -> CheckinEvent:
    """签到事件：会员→学习记录 completed + CRM 互动/标签；非会员→无学习记录（流程③共用）。"""
    evt = CheckinEvent(
        org_id=enrollment.org_id, site_id=enrollment.site_id, created_by=actor,
        session_id=enrollment.session_id, enrollment_id=enrollment.id,
    )
    db.add(evt)
    db.flush()

    course = db.get(Course, enrollment.course_id)
    if enrollment.is_member:
        lr = LearningRecord(
            org_id=enrollment.org_id, site_id=enrollment.site_id, created_by=actor,
            enrollment_id=enrollment.id, user_id=enrollment.user_id,
            course_id=enrollment.course_id, status="in_progress",
        )
        db.add(lr)
        db.flush()
        lr.status = "completed"  # 学习记录 completed
        db.flush()
        # CRM 收到互动记录与行为标签（真实 HTTP → mock 服务）
        clients.crm_interaction(
            {
                "org_id": enrollment.org_id,
                "user_id": enrollment.user_id,
                "session_id": str(enrollment.session_id),
                "checkin_event_id": str(evt.id),
                "type": "course_checkin",
            }
        )
        clients.crm_behavior_tag(
            {
                "org_id": enrollment.org_id,
                "user_id": enrollment.user_id,
                "tag": "course_attendee",
                "checkin_event_id": str(evt.id),
            }
        )
    return evt


def submit_review(
    db: Session, *, enrollment: Enrollment, actor: str, rating: int, content: str
) -> CourseReview:
    """提交评价 → 汇总更新（COUNT/AVG 聚合列）。"""
    review = CourseReview(
        org_id=enrollment.org_id, site_id=enrollment.site_id, created_by=actor,
        course_id=enrollment.course_id, enrollment_id=enrollment.id,
        rating=rating, content=content, status="pending",
    )
    db.add(review)
    db.flush()
    review.status = "submitted"
    agg = db.scalar(select(ReviewAggregate).where(ReviewAggregate.course_id == enrollment.course_id))
    if agg is None:
        agg = ReviewAggregate(
            org_id=enrollment.org_id, site_id=enrollment.site_id, created_by=actor,
            course_id=enrollment.course_id,
        )
        db.add(agg)
        db.flush()
    reviews = db.scalars(
        select(CourseReview).where(
            CourseReview.course_id == enrollment.course_id,
            CourseReview.status == "submitted",
        )
    ).all()
    agg.review_count = len(reviews)
    agg.avg_rating = round(sum(r.rating for r in reviews) / len(reviews), 2)
    db.flush()
    return review


# ---------- 流程③：非会员报名公开课 ----------

def enroll_nonmember_public(
    db: Session, *, session_row: CourseSession, course: Course, user_id: str, actor: str
) -> Enrollment:
    """非会员报名公开课：写入招商线索，无权益扣减。"""
    if course.kind != "public":
        raise FlowError("non-member enrollment requires a public course")
    enr = Enrollment(
        org_id=course.org_id, site_id=course.site_id, created_by=actor,
        session_id=session_row.id, course_id=course.id,
        user_id=user_id, is_member=False, status="enrolled",
    )
    db.add(enr)
    db.flush()
    db.add(
        Lead(
            org_id=course.org_id, site_id=course.site_id, created_by=actor,
            user_id=user_id, course_id=course.id,
            source="public_course_enroll",
        )
    )
    db.flush()
    return enr


# ---------- 流程④：训练营申请 → 初审 → 面试 → 录取/不录取 ----------

def apply_bootcamp(
    db: Session, *, course: Course, user_id: str, is_member: bool, actor: str
) -> BootcampApplication:
    app = BootcampApplication(
        org_id=course.org_id, site_id=course.site_id, created_by=actor,
        course_id=course.id, user_id=user_id, is_member=is_member, stage="applied",
    )
    db.add(app)
    db.flush()
    return app


def advance_bootcamp(
    db: Session, *, app: BootcampApplication, decision: str, actor: str
) -> BootcampApplication:
    """状态机：applied → preliminary_review → interview → admitted/rejected。"""
    transitions = {
        "applied": {"preliminary_review"},
        "preliminary_review": {"interview"},
        "interview": {"admitted", "rejected"},
    }
    if decision not in transitions.get(app.stage, set()):
        raise FlowError(f"illegal bootcamp transition {app.stage} -> {decision}")
    app.stage = decision
    db.flush()
    if decision == "admitted":
        # 录取者获得报名（同时发通知）
        session_row = db.scalar(
            select(CourseSession).where(
                CourseSession.course_id == app.course_id, CourseSession.status == "scheduled"
            )
        )
        course = db.get(Course, app.course_id)
        if session_row is None or course is None:
            raise FlowError("no scheduled session for bootcamp admission")
        db.add(
            Enrollment(
                org_id=course.org_id, site_id=course.site_id, created_by=actor,
                session_id=session_row.id, course_id=course.id,
                user_id=app.user_id, is_member=app.is_member, status="enrolled",
            )
        )
        db.add(
            Notification(
                org_id=course.org_id, site_id=course.site_id, created_by=actor,
                user_id=app.user_id, kind="bootcamp_admitted",
                payload='{"course_id": "%s"}' % app.course_id,
            )
        )
        db.flush()
    return app


# ---------- 流程⑤：课期取消 → 退权益 → 通知 ----------

def cancel_session(db: Session, *, session_row: CourseSession, actor: str) -> int:
    """课期取消：全部报名取消 → 权益退回 → 通知发送。返回取消的报名数。"""
    if session_row.status != "scheduled":
        raise FlowError(f"cannot cancel session in status {session_row.status}")
    session_row.status = "cancelled"
    enrollments = db.scalars(
        select(Enrollment).where(
            Enrollment.session_id == session_row.id, Enrollment.status == "enrolled"
        )
    ).all()
    course = db.get(Course, session_row.course_id)
    for enr in enrollments:
        enr.status = "cancelled"
        # 权益退回：仅会员权益课报名退回 1 门
        if enr.is_member and course is not None and course.kind == "benefit":
            ent = db.scalar(select(Entitlement).where(Entitlement.member_id == enr.user_id))
            if ent is not None:
                ent.qty += 1
        db.add(
            Notification(
                org_id=enr.org_id, site_id=enr.site_id, created_by=actor,
                user_id=enr.user_id, kind="session_cancelled",
                payload='{"session_id": "%s"}' % str(session_row.id),
            )
        )
    db.flush()
    return len(enrollments)
