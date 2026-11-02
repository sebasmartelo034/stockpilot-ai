"""Ventas inteligentes: clientes, ventas y líneas de venta.

Revision ID: 0002_sales
Revises: 0001_initial
Create Date: 2026-11-02
"""
from alembic import op

revision = "0002_sales"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

TS = "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now()"
MONEY = "NUMERIC(18, 4)"

UPGRADE_SQL = f"""
CREATE TABLE customers (
    id UUID PRIMARY KEY,
    id_type VARCHAR(10) NOT NULL,
    id_number VARCHAR(30) NOT NULL,
    check_digit VARCHAR(2),
    name VARCHAR(300) NOT NULL,
    phone VARCHAR(40),
    email VARCHAR(200),
    address VARCHAR(300),
    city VARCHAR(120),
    is_final_consumer BOOLEAN NOT NULL,
    source VARCHAR(20) NOT NULL,
    is_active BOOLEAN NOT NULL,
    created_by UUID REFERENCES users (id),
    {TS}
);
CREATE UNIQUE INDEX uq_customers_id_number ON customers (id_number);
CREATE INDEX ix_customers_name ON customers (name);

CREATE TABLE sales (
    id UUID PRIMARY KEY,
    status VARCHAR(30) NOT NULL,
    source VARCHAR(20) NOT NULL,
    raw_text TEXT,
    idempotency_key VARCHAR(64) NOT NULL,
    customer_id UUID REFERENCES customers (id),
    customer_hint JSONB NOT NULL,
    customer_snapshot JSONB,
    payments JSONB NOT NULL,
    subtotal {MONEY},
    discount_total {MONEY},
    vat_total {MONEY},
    total {MONEY},
    change_due {MONEY},
    notes TEXT,
    warnings JSONB NOT NULL,
    ai_meta JSONB,
    created_by UUID NOT NULL REFERENCES users (id),
    approved_by UUID REFERENCES users (id),
    approved_at TIMESTAMPTZ,
    pos_document_number VARCHAR(40),
    registered_by UUID REFERENCES users (id),
    registered_at TIMESTAMPTZ,
    cancelled_reason TEXT,
    {TS},
    CONSTRAINT ck_sales_status CHECK (status IN
        ('pendiente_informacion', 'pendiente_aprobacion', 'aprobada', 'registrada', 'cancelada')),
    CONSTRAINT ck_sales_registered_has_pos CHECK (status <> 'registrada' OR pos_document_number IS NOT NULL)
);
CREATE INDEX ix_sales_status ON sales (status);
CREATE UNIQUE INDEX uq_sales_pos_document ON sales (pos_document_number) WHERE pos_document_number IS NOT NULL;
CREATE UNIQUE INDEX uq_sales_idempotency ON sales (idempotency_key);

CREATE TABLE sale_lines (
    id UUID PRIMARY KEY,
    sale_id UUID NOT NULL REFERENCES sales (id) ON DELETE CASCADE,
    line_no INTEGER NOT NULL,
    requested_text VARCHAR(500) NOT NULL,
    quantity NUMERIC(14, 4),
    match_status VARCHAR(20) NOT NULL,
    match_level VARCHAR(10),
    match_candidates JSONB NOT NULL,
    siigo_code VARCHAR(30),
    product_name VARCHAR(500),
    catalog_price {MONEY},
    catalog_price_includes_vat BOOLEAN,
    vat_rate NUMERIC(6, 3),
    tax_label VARCHAR(60),
    unit_price {MONEY},
    price_overridden BOOLEAN NOT NULL,
    price_reason VARCHAR(300),
    mentioned_price {MONEY},
    discount_pct NUMERIC(6, 3) NOT NULL,
    discount_amount {MONEY},
    subtotal {MONEY},
    vat_amount {MONEY},
    total {MONEY}
);
CREATE INDEX ix_sale_lines_sale ON sale_lines (sale_id);

INSERT INTO customers (id, id_type, id_number, name, is_final_consumer, source, is_active)
VALUES ('00000000-0000-4000-8000-000000000001', 'CF', '222222222222', 'Consumidor Final', true, 'siigo', true);

INSERT INTO app_settings (key, value) VALUES
    ('sales', '{{"pos_prefix": "FV-4-", "max_discount_pct": 10, "price_column": 1,
      "payment_methods": ["Efectivo", "Tarjeta débito", "Tarjeta crédito", "Transferencia", "Nequi", "Daviplata"]}}')
ON CONFLICT (key) DO NOTHING;
"""

DOWNGRADE_SQL = """
DELETE FROM app_settings WHERE key = 'sales';
DROP TABLE IF EXISTS sale_lines, sales, customers CASCADE;
"""


def _run(sql: str) -> None:
    import importlib.util
    from pathlib import Path

    # Reutiliza el separador de sentencias de la migración inicial (respeta bloques $$).
    spec = importlib.util.spec_from_file_location("_m0001", Path(__file__).with_name("0001_initial.py"))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(mod)
    bind = op.get_bind()
    for stmt in mod.split_sql(sql):
        bind.exec_driver_sql(stmt)


def upgrade() -> None:
    _run(UPGRADE_SQL)


def downgrade() -> None:
    _run(DOWNGRADE_SQL)
