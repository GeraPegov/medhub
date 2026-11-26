"""Add moderation fields, tags, preview and view counters to articles.

Revision ID: b3c9d2e1f4a7
Revises: f9a8b7c6d5e4
Create Date: 2026-11-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "b3c9d2e1f4a7"
down_revision: str | Sequence[str] | None = "f9a8b7c6d5e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "articles", sa.Column("preview", sa.String(length=300), nullable=True)
    )
    op.add_column(
        "articles",
        sa.Column(
            "tags",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "articles", sa.Column("difficulty", sa.String(length=16), nullable=True)
    )
    op.add_column(
        "articles",
        sa.Column(
            "status",
            sa.String(length=16),
            server_default="published",
            nullable=False,
        ),
    )
    op.add_column(
        "articles",
        sa.Column("views", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.create_index("ix_articles_status", "articles", ["status"])

    op.create_table(
        "article_views",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "article_id",
            sa.Integer(),
            sa.ForeignKey("articles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("viewer", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("article_id", "viewer", name="uq_article_views_viewer"),
    )


def downgrade() -> None:
    op.drop_table("article_views")
    op.drop_index("ix_articles_status", table_name="articles")
    op.drop_column("articles", "views")
    op.drop_column("articles", "status")
    op.drop_column("articles", "difficulty")
    op.drop_column("articles", "tags")
    op.drop_column("articles", "preview")
