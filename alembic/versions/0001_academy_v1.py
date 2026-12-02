"""academy v1 initial schema

统一公共列逐字（订单【统一技术约定】）：id (UUID), org_id, site_id,
created_at, created_by, updated_at, deleted_at（软删除）。

Revision ID: 0001_academy_v1
Revises:
Create Date: 2026-12-02
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_academy_v1"
down_revision = None
branch_labels = None
depends_on = None

ENUM_DEFS = [
    ("course_kind", ["benefit", "public", "bootcamp"]),
    ("course_status", ["draft", "pending_review", "published"]),
    ("session_status", ["scheduled", "cancelled"]),
    ("enrollment_status", ["enrolled", "cancelled"]),
    ("learning_status", ["in_progress", "completed"]),
    ("review_status", ["pending", "submitted"]),
    ("bootcamp_stage", ["applied", "preliminary_review", "interview", "admitted", "rejected"]),
]


def _common_cols() -> list[sa.Column]:
    return [
        sa.Column("org_id", sa.String(64), nullable=False),
        sa.Column("site_id", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    for name, values in ENUM_DEFS:
        enum = postgresql.ENUM(*values, name=name, create_type=False)
        enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "course",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("kind", postgresql.ENUM("benefit", "public", "bootcamp", name="course_kind", create_type=False), nullable=False),
        sa.Column("status", postgresql.ENUM("draft", "pending_review", "published", name="course_status", create_type=False), nullable=False),
        sa.Column("created_by_role", sa.String(32), nullable=False),
        *_common_cols(),
    )
    op.create_table(
        "course_session",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("course.id"), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", postgresql.ENUM("scheduled", "cancelled", name="session_status", create_type=False), nullable=False),
        *_common_cols(),
    )
    op.create_table(
        "entitlement",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("member_id", sa.String(64), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        *_common_cols(),
    )
    op.create_index("ix_entitlement_member", "entitlement", ["member_id"])
    op.create_table(
        "enrollment",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("course_session.id"), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("course.id"), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("is_member", sa.Boolean(), nullable=False),
        sa.Column("status", postgresql.ENUM("enrolled", "cancelled", name="enrollment_status", create_type=False), nullable=False),
        *_common_cols(),
    )
    op.create_table(
        "checkin_event",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("course_session.id"), nullable=False),
        sa.Column("enrollment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("enrollment.id"), nullable=False),
        *_common_cols(),
    )
    op.create_table(
        "learning_record",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("enrollment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("enrollment.id"), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("course.id"), nullable=False),
        sa.Column("status", postgresql.ENUM("in_progress", "completed", name="learning_status", create_type=False), nullable=False),
        *_common_cols(),
    )
    op.create_table(
        "course_review",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("course.id"), nullable=False),
        sa.Column("enrollment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("enrollment.id"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", postgresql.ENUM("pending", "submitted", name="review_status", create_type=False), nullable=False),
        *_common_cols(),
    )
    op.create_table(
        "review_aggregate",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("course.id"), nullable=False, unique=True),
        sa.Column("review_count", sa.Integer(), nullable=False),
        sa.Column("avg_rating", sa.Float(), nullable=False),
        *_common_cols(),
    )
    op.create_table(
        "lead",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("course.id"), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        *_common_cols(),
    )
    op.create_table(
        "bootcamp_application",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("course.id"), nullable=False),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("is_member", sa.Boolean(), nullable=False),
        sa.Column("stage", postgresql.ENUM("applied", "preliminary_review", "interview", "admitted", "rejected", name="bootcamp_stage", create_type=False), nullable=False),
        *_common_cols(),
    )
    op.create_table(
        "notification",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        *_common_cols(),
    )


def downgrade() -> None:
    for t in (
        "notification", "bootcamp_application", "lead", "review_aggregate",
        "course_review", "learning_record", "checkin_event", "enrollment",
        "entitlement", "course_session", "course",
    ):
        op.drop_table(t)
    for name, _ in ENUM_DEFS:
        postgresql.ENUM(name=name).drop(op.get_bind(), checkfirst=True)
