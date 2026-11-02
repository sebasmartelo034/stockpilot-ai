"""Archivos guardados en PostgreSQL (para servicios sin disco permanente, como Render gratis).

Revision ID: 0004_stored_files
Revises: 0003_security
Create Date: 2026-11-02
"""
from alembic import op

revision = "0004_stored_files"
down_revision = "0003_security"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
CREATE TABLE stored_files (
    key VARCHAR(500) PRIMARY KEY,
    content BYTEA NOT NULL,
    content_type VARCHAR(120) NOT NULL,
    size INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

DOWNGRADE_SQL = """
DROP TABLE IF EXISTS stored_files;
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UPGRADE_SQL.strip().rstrip(";"))


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWNGRADE_SQL.strip().rstrip(";"))
