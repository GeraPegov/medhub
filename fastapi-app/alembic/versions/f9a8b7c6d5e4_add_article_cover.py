"""Add an optional cover image to articles.

Revision ID: f9a8b7c6d5e4
Revises: e2d3c4b5a6f7
Create Date: 2026-11-24
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f9a8b7c6d5e4"
down_revision: str | Sequence[str] | None = "e2d3c4b5a6f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("articles", sa.Column("cover", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("articles", "cover")
