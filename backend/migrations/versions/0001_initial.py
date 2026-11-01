"""Esquema inicial de StockPilot AI (flujo con archivos de Siigo, sin API).

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-01

Escrita en SQL explícito para poder verificarla directamente en PostgreSQL 16.
Debe coincidir con app/models; compruébalo con `alembic check` después de `alembic upgrade head`.
"""
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

TS = "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now()"
MONEY = "NUMERIC(18, 4)"

UPGRADE_SQL = f"""
CREATE TABLE users (
    id UUID PRIMARY KEY,
    email VARCHAR(255) NOT NULL,
    full_name VARCHAR(200) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL,
    is_active BOOLEAN NOT NULL,
    last_login_at TIMESTAMPTZ,
    {TS}
);
CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE TABLE user_sessions (
    id VARCHAR(32) PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    ip_address VARCHAR(64),
    user_agent VARCHAR(400)
);
CREATE INDEX ix_user_sessions_user_id ON user_sessions (user_id);

CREATE TABLE documents (
    id UUID PRIMARY KEY,
    sha256 VARCHAR(64) NOT NULL UNIQUE,
    original_filename VARCHAR(255) NOT NULL,
    mime_type VARCHAR(100) NOT NULL,
    size_bytes BIGINT NOT NULL,
    storage_key VARCHAR(500) NOT NULL,
    uploaded_by UUID NOT NULL REFERENCES users (id),
    {TS}
);

CREATE TABLE invoices (
    id UUID PRIMARY KEY,
    document_id UUID NOT NULL REFERENCES documents (id),
    status VARCHAR(20) NOT NULL,
    source_kind VARCHAR(10) NOT NULL,
    error_message TEXT,
    supplier_name VARCHAR(300),
    supplier_nit VARCHAR(30),
    supplier_dv VARCHAR(2),
    invoice_prefix VARCHAR(20),
    invoice_number VARCHAR(40),
    cufe VARCHAR(120),
    issue_date DATE,
    due_date DATE,
    currency VARCHAR(3),
    payment_form VARCHAR(100),
    observations TEXT,
    subtotal {MONEY},
    discount_total {MONEY},
    tax_base {MONEY},
    vat_total {MONEY},
    other_taxes_total {MONEY},
    withholdings_total {MONEY},
    total {MONEY},
    extracted_original JSONB,
    validation_report JSONB,
    warnings JSONB NOT NULL,
    ai_meta JSONB,
    created_by UUID NOT NULL REFERENCES users (id),
    approved_by UUID REFERENCES users (id),
    approved_at TIMESTAMPTZ,
    siigo_document_ref VARCHAR(60),
    registered_by UUID REFERENCES users (id),
    registered_at TIMESTAMPTZ,
    rejected_reason TEXT,
    {TS}
);
CREATE INDEX ix_invoices_status ON invoices (status);
CREATE UNIQUE INDEX uq_invoices_supplier_number ON invoices (supplier_nit, invoice_prefix, invoice_number)
    NULLS NOT DISTINCT
    WHERE status <> 'rejected' AND supplier_nit IS NOT NULL AND invoice_number IS NOT NULL;

CREATE TABLE invoice_lines (
    id UUID PRIMARY KEY,
    invoice_id UUID NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
    line_no INTEGER NOT NULL,
    name VARCHAR(500) NOT NULL,
    supplier_code VARCHAR(100),
    barcode VARCHAR(60),
    brand VARCHAR(120),
    model VARCHAR(120),
    unit VARCHAR(40),
    quantity NUMERIC(14, 4),
    unit_price {MONEY},
    discount {MONEY},
    vat_rate NUMERIC(6, 3),
    vat_amount {MONEY},
    subtotal {MONEY},
    total {MONEY},
    attributes JSONB NOT NULL,
    extracted_original JSONB,
    match_status VARCHAR(20) NOT NULL,
    match_level VARCHAR(10),
    match_method VARCHAR(20),
    match_confidence NUMERIC(5, 4),
    match_candidates JSONB NOT NULL,
    siigo_code VARCHAR(30),
    siigo_name VARCHAR(500),
    new_product JSONB,
    unit_cost {MONEY},
    previous_cost {MONEY},
    current_sale_price {MONEY},
    {TS},
    UNIQUE (invoice_id, line_no)
);

CREATE TABLE field_corrections (
    id SERIAL PRIMARY KEY,
    invoice_id UUID NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
    line_id UUID REFERENCES invoice_lines (id) ON DELETE CASCADE,
    field VARCHAR(80) NOT NULL,
    original_value JSONB,
    new_value JSONB,
    user_id UUID NOT NULL REFERENCES users (id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_field_corrections_invoice_id ON field_corrections (invoice_id);

CREATE TABLE clarification_questions (
    id UUID PRIMARY KEY,
    invoice_id UUID NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
    line_id UUID REFERENCES invoice_lines (id) ON DELETE CASCADE,
    field VARCHAR(80),
    kind VARCHAR(40) NOT NULL,
    question TEXT NOT NULL,
    options JSONB,
    blocking BOOLEAN NOT NULL,
    status VARCHAR(20) NOT NULL,
    answer JSONB,
    answered_by UUID REFERENCES users (id),
    answered_at TIMESTAMPTZ,
    {TS}
);
CREATE INDEX ix_clarification_questions_invoice_id ON clarification_questions (invoice_id);
CREATE UNIQUE INDEX uq_open_question_per_field ON clarification_questions (invoice_id, line_id, field, kind)
    NULLS NOT DISTINCT
    WHERE status IN ('open', 'postponed');

CREATE TABLE product_mappings (
    id UUID PRIMARY KEY,
    siigo_product_code VARCHAR(100) NOT NULL,
    siigo_product_id VARCHAR(100),
    supplier_nit VARCHAR(30) NOT NULL,
    supplier_code VARCHAR(100),
    supplier_description VARCHAR(500) NOT NULL,
    supplier_description_normalized VARCHAR(500) NOT NULL,
    brand VARCHAR(120),
    presentation VARCHAR(200),
    is_active BOOLEAN NOT NULL,
    confirmed_at TIMESTAMPTZ NOT NULL,
    confirmed_by UUID NOT NULL REFERENCES users (id),
    {TS}
);
CREATE INDEX ix_product_mappings_supplier_code ON product_mappings (supplier_nit, supplier_code);
CREATE INDEX ix_product_mappings_supplier_desc ON product_mappings (supplier_nit, supplier_description_normalized);

CREATE TABLE category_attributes (
    id UUID PRIMARY KEY,
    category VARCHAR(80) NOT NULL,
    attribute_key VARCHAR(60) NOT NULL,
    label VARCHAR(120) NOT NULL,
    required BOOLEAN NOT NULL,
    critical_for_matching BOOLEAN NOT NULL,
    sort_order INTEGER NOT NULL,
    UNIQUE (category, attribute_key)
);

CREATE TABLE pricing_rules (
    id UUID PRIMARY KEY,
    scope VARCHAR(20) NOT NULL,
    category VARCHAR(80),
    target_gross_margin NUMERIC(6, 4),
    markup_on_cost NUMERIC(6, 4),
    rounding_step NUMERIC(12, 2),
    max_cost_variation NUMERIC(6, 4),
    is_active BOOLEAN NOT NULL,
    {TS}
);

CREATE TABLE catalog_imports (
    id UUID PRIMARY KEY,
    filename VARCHAR(255) NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    product_count INTEGER NOT NULL,
    lists JSONB NOT NULL,
    warnings JSONB NOT NULL,
    imported_by UUID NOT NULL REFERENCES users (id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE catalog_products (
    id UUID PRIMARY KEY,
    import_id UUID NOT NULL REFERENCES catalog_imports (id) ON DELETE CASCADE,
    code VARCHAR(30) NOT NULL,
    name VARCHAR(500) NOT NULL,
    barcode VARCHAR(60),
    active BOOLEAN NOT NULL,
    sale_price_1 NUMERIC(18, 2),
    charge_tax VARCHAR(60),
    price_includes_vat BOOLEAN NOT NULL,
    row JSONB NOT NULL
);
CREATE UNIQUE INDEX uq_catalog_products_import_code ON catalog_products (import_id, code);
CREATE INDEX ix_catalog_products_barcode ON catalog_products (barcode);

CREATE TABLE siigo_exports (
    id UUID PRIMARY KEY,
    kind VARCHAR(30) NOT NULL,
    invoice_id UUID REFERENCES invoices (id),
    filename VARCHAR(255) NOT NULL,
    storage_key VARCHAR(500) NOT NULL,
    rows INTEGER NOT NULL,
    created_by UUID NOT NULL REFERENCES users (id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    imported_at TIMESTAMPTZ,
    notes TEXT
);
CREATE INDEX ix_siigo_exports_invoice_id ON siigo_exports (invoice_id);

CREATE TABLE cost_records (
    id UUID PRIMARY KEY,
    siigo_code VARCHAR(30) NOT NULL,
    invoice_id UUID NOT NULL REFERENCES invoices (id),
    line_id UUID NOT NULL REFERENCES invoice_lines (id),
    supplier_nit VARCHAR(30),
    unit_cost NUMERIC(18, 2) NOT NULL,
    quantity NUMERIC(14, 4) NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_cost_records_code_date ON cost_records (siigo_code, recorded_at);

CREATE TABLE price_changes (
    id UUID PRIMARY KEY,
    siigo_code VARCHAR(30) NOT NULL,
    product_name VARCHAR(500) NOT NULL,
    invoice_id UUID REFERENCES invoices (id),
    previous_cost NUMERIC(18, 2),
    new_cost NUMERIC(18, 2) NOT NULL,
    current_price NUMERIC(18, 2),
    suggested_price NUMERIC(18, 2),
    approved_price NUMERIC(18, 2),
    rule_snapshot JSONB NOT NULL,
    status VARCHAR(20) NOT NULL,
    decided_by UUID REFERENCES users (id),
    decided_at TIMESTAMPTZ,
    export_id UUID REFERENCES siigo_exports (id),
    {TS}
);
CREATE INDEX ix_price_changes_status ON price_changes (status);

CREATE TABLE app_settings (
    key VARCHAR(60) PRIMARY KEY,
    value JSONB NOT NULL,
    updated_by UUID REFERENCES users (id),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_logs (
    id SERIAL PRIMARY KEY,
    user_id UUID REFERENCES users (id),
    action VARCHAR(80) NOT NULL,
    entity_type VARCHAR(60),
    entity_id VARCHAR(100),
    details JSONB NOT NULL,
    ip_address VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);
CREATE INDEX ix_audit_logs_entity ON audit_logs (entity_type, entity_id);

-- Auditoría de solo inserción: impide UPDATE y DELETE incluso desde la aplicación.
CREATE OR REPLACE FUNCTION audit_logs_immutable() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'audit_logs es de solo inserción'; END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER audit_logs_no_update BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION audit_logs_immutable();

-- Atributos por categoría iniciales.
INSERT INTO category_attributes (id, category, attribute_key, label, required, critical_for_matching, sort_order) VALUES
    (gen_random_uuid(), 'medicamentos', 'principio_activo', 'Principio activo', false, true, 1),
    (gen_random_uuid(), 'medicamentos', 'concentracion', 'Concentración', false, true, 2),
    (gen_random_uuid(), 'medicamentos', 'forma_farmaceutica', 'Forma farmacéutica', false, true, 3),
    (gen_random_uuid(), 'medicamentos', 'registro_invima', 'Registro sanitario INVIMA', false, false, 4),
    (gen_random_uuid(), 'medicamentos', 'lote', 'Lote', false, false, 5),
    (gen_random_uuid(), 'medicamentos', 'fecha_vencimiento', 'Fecha de vencimiento', false, false, 6),
    (gen_random_uuid(), 'dispositivos_medicos', 'referencia', 'Referencia o modelo', false, true, 7),
    (gen_random_uuid(), 'dispositivos_medicos', 'registro_invima', 'Registro sanitario INVIMA', false, false, 8),
    (gen_random_uuid(), 'dispositivos_medicos', 'lote_serie', 'Lote o serie', false, false, 9),
    (gen_random_uuid(), 'ortopedia', 'talla', 'Talla', false, true, 10),
    (gen_random_uuid(), 'movilidad', 'medidas', 'Medidas', false, true, 11),
    (gen_random_uuid(), 'insumos', 'presentacion', 'Unidades por empaque', false, true, 12);

-- Configuración por defecto (editable en Configuración).
INSERT INTO app_settings (key, value) VALUES
    ('matching', '{{"high": 0.85, "medium": 0.65, "ambiguity_gap": 0.05}}'),
    ('costs', '{{"vat_is_cost": false}}'),
    ('new_products', '{{"code_prefix": "PD", "category": "1 Productos", "inventory_control": "SI"}}');
"""

DOWNGRADE_SQL = """
DROP TRIGGER IF EXISTS audit_logs_no_update ON audit_logs;
DROP FUNCTION IF EXISTS audit_logs_immutable();
DROP TABLE IF EXISTS audit_logs, app_settings, price_changes, cost_records, siigo_exports, catalog_products,
    catalog_imports, pricing_rules, category_attributes, product_mappings, clarification_questions,
    field_corrections, invoice_lines, invoices, documents, user_sessions, users CASCADE;
"""


def split_sql(sql: str) -> list[str]:
    """Separa sentencias por ';' respetando bloques $$ ... $$ y comentarios de línea."""
    statements, buf, in_dollar = [], [], False
    for line in sql.splitlines():
        if not in_dollar and line.strip().startswith("--"):
            continue
        buf.append(line)
        if line.count("$$") % 2 == 1:
            in_dollar = not in_dollar
        if not in_dollar and line.rstrip().endswith(";"):
            stmt = "\n".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
    tail = "\n".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def _run(sql: str) -> None:
    bind = op.get_bind()
    for stmt in split_sql(sql):
        bind.exec_driver_sql(stmt)


def upgrade() -> None:
    _run(UPGRADE_SQL)


def downgrade() -> None:
    _run(DOWNGRADE_SQL)
