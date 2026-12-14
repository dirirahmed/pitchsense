"""Add team_elo and evaluation_runs tables.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "team_elo",
        sa.Column("match_api_id", sa.Integer(), nullable=False),
        sa.Column("team_api_id", sa.Integer(), nullable=False),
        sa.Column("side", sa.String(length=4), nullable=False),
        sa.Column("pre_rating", sa.Float(), nullable=False),
        sa.Column("post_rating", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(
            ["match_api_id"], ["matches.match_api_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["team_api_id"], ["teams.team_api_id"]),
        sa.PrimaryKeyConstraint("match_api_id", "team_api_id"),
    )
    op.create_index("ix_team_elo_team_api_id", "team_elo", ["team_api_id"])
    op.create_index("ix_team_elo_match_api_id", "team_elo", ["match_api_id"])

    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("strategy", sa.String(length=32), nullable=False),
        sa.Column("model_name", sa.String(length=64), nullable=False),
        sa.Column("season", sa.String(length=9), nullable=False),
        sa.Column("n_train", sa.Integer(), nullable=False),
        sa.Column("n_test", sa.Integer(), nullable=False),
        sa.Column("accuracy", sa.Float(), nullable=False),
        sa.Column("log_loss", sa.Float(), nullable=False),
        sa.Column("brier", sa.Float(), nullable=False),
        sa.Column("precision_macro", sa.Float(), nullable=False),
        sa.Column("recall_macro", sa.Float(), nullable=False),
        sa.Column("f1_macro", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("strategy", "model_name", "season"),
    )


def downgrade() -> None:
    op.drop_table("evaluation_runs")
    op.drop_table("team_elo")
