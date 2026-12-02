# -*- coding: utf-8 -*-
"""academy.models — 学院 v1 ORM 模型。

统一公共列（订单【统一技术约定】逐字）：
id (UUID), org_id, site_id, created_at, created_by, updated_at, deleted_at（软删除）。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Course(Base, TimestampMixin):
    """课程。status: draft | pending_review | published"""

    __tablename__ = "course"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(
        Enum("benefit", "public", "bootcamp", name="course_kind"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        Enum("draft", "pending_review", "published", name="course_status"),
        nullable=False,
        default="draft",
    )
    created_by_role: Mapped[str] = mapped_column(String(32), nullable=False, default="ops_specialist")


class CourseSession(Base, TimestampMixin):
    """课期（一次排课）。status: scheduled | cancelled"""

    __tablename__ = "course_session"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("course.id"), nullable=False
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(
        Enum("scheduled", "cancelled", name="session_status"),
        nullable=False,
        default="scheduled",
    )


class Entitlement(Base, TimestampMixin):
    """会员权益包：可报名权益课的门数。"""

    __tablename__ = "entitlement"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    member_id: Mapped[str] = mapped_column(String(64), nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (Index("ix_entitlement_member", "member_id"),)


class Enrollment(Base, TimestampMixin):
    """报名。status: enrolled | cancelled"""

    __tablename__ = "enrollment"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("course_session.id"), nullable=False
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("course.id"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    is_member: Mapped[bool] = mapped_column(nullable=False, default=False)
    status: Mapped[str] = mapped_column(
        Enum("enrolled", "cancelled", name="enrollment_status"),
        nullable=False,
        default="enrolled",
    )


class CheckinEvent(Base, TimestampMixin):
    """签到事件（事件数量断言的对象之一）。"""

    __tablename__ = "checkin_event"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("course_session.id"), nullable=False
    )
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("enrollment.id"), nullable=False
    )


class LearningRecord(Base, TimestampMixin):
    """学习记录。status: in_progress | completed"""

    __tablename__ = "learning_record"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("enrollment.id"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("course.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        Enum("in_progress", "completed", name="learning_status"),
        nullable=False,
        default="in_progress",
    )


class CourseReview(Base, TimestampMixin):
    """课程评价。status: pending | submitted；聚合列由评价提交后汇总更新。"""

    __tablename__ = "course_review"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("course.id"), nullable=False
    )
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("enrollment.id"), nullable=False
    )
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(
        Enum("pending", "submitted", name="review_status"),
        nullable=False,
        default="pending",
    )


class ReviewAggregate(Base, TimestampMixin):
    """课程评价汇总（评价提交后的聚合更新对象）。"""

    __tablename__ = "review_aggregate"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("course.id"), nullable=False, unique=True
    )
    review_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_rating: Mapped[float] = mapped_column(nullable=False, default=0.0)


class Lead(Base, TimestampMixin):
    """招商线索：非会员报名公开课时写入。"""

    __tablename__ = "lead"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("course.id"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="public_course_enroll")


class BootcampApplication(Base, TimestampMixin):
    """训练营申请。stage: applied | preliminary_review | interview | admitted | rejected"""

    __tablename__ = "bootcamp_application"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("course.id"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    is_member: Mapped[bool] = mapped_column(nullable=False, default=False)
    stage: Mapped[str] = mapped_column(
        Enum(
            "applied",
            "preliminary_review",
            "interview",
            "admitted",
            "rejected",
            name="bootcamp_stage",
        ),
        nullable=False,
        default="applied",
    )


class Notification(Base, TimestampMixin):
    """站内通知（取消/录取等事件发送）。"""

    __tablename__ = "notification"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
