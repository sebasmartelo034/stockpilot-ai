"""Seguridad: verificación en dos pasos, cambio de contraseña y expiración por inactividad.

Revision ID: 0003_security
Revises: 0002_sales
Create Date: 2026-11-02
"""
from alembic import op

revision = "0003_security"
down_revision = "0002_sales"
branch_labels = None
depends_on = None

UPGRADE_SQL = """
ALTER TABLE users ADD COLUMN totp_secret_enc TEXT;
ALTER TABLE users ADD COLUMN totp_pending_enc TEXT;
ALTER TABLE users ADD COLUMN totp_enabled_at TIMESTAMPTZ;
ALTER TABLE users ADD COLUMN totp_last_step BIGINT;
ALTER TABLE users ADD COLUMN recovery_codes JSONB NOT NULL DEFAULT '[]';
ALTER TABLE users ALTER COLUMN recovery_codes DROP DEFAULT;
ALTER TABLE users ADD COLUMN password_changed_at TIMESTAMPTZ;
ALTER TABLE user_sessions ADD COLUMN last_seen_at TIMESTAMPTZ;
"""

DOWNGRADE_SQL = """
ALTER TABLE user_sessions DROP COLUMN last_seen_at;
ALTER TABLE users DROP COLUMN password_changed_at;
ALTER TABLE users DROP COLUMN recovery_codes;
ALTER TABLE users DROP COLUMN totp_last_step;
ALTER TABLE users DROP COLUMN totp_enabled_at;
ALTER TABLE users DROP COLUMN totp_pending_enc;
ALTER TABLE users DROP COLUMN totp_secret_enc;
"""


def _run(sql: str) -> None:
    bind = op.get_bind()
    for stmt in (s.strip() for s in sql.split(";")):
        if stmt:
            bind.exec_driver_sql(stmt)


def upgrade() -> None:
    _run(UPGRADE_SQL)


def downgrade() -> None:
    _run(DOWNGRADE_SQL)
