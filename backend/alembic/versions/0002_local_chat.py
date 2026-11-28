"""Add local chat mode and generation metadata."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

revision = "0002"
down_revision = "0001"


def upgrade():
    op.add_column("users", sa.Column("preferred_model", sa.String(180), nullable=True))
    op.add_column("conversations", sa.Column("mode", sa.String(12), nullable=False, server_default="rag"))
    op.add_column("conversations", sa.Column("model", sa.String(180), nullable=True))
    op.add_column("messages", sa.Column("model", sa.String(180), nullable=True))
    op.add_column("messages", sa.Column("thinking", sa.Text().with_variant(mysql.LONGTEXT(), "mysql"), nullable=True))
    op.add_column("messages", sa.Column("thinking_enabled", sa.Boolean(), nullable=True))
    op.add_column("messages", sa.Column("metrics", sa.JSON(none_as_null=True), nullable=True))


def downgrade():
    for col in ("metrics", "thinking_enabled", "thinking", "model"):
        op.drop_column("messages", col)
    for col in ("model", "mode"):
        op.drop_column("conversations", col)
    op.drop_column("users", "preferred_model")
