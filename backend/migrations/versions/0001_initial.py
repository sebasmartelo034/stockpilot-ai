"""Esquema inicial de StockPilot AI.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-01
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

MONEY = sa.Numeric(18, 4)
QTY = sa.Numeric(14, 4)


def _pk():
    return sa.Column("id", pg.UUID(as_uuid=True), primary_key=True)


def _ts():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def _user_fk(name, nullable=True):
    return sa.Column(name, pg.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "users",
        _pk(),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
        *_ts(),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("ip_address", sa.String(64)),
        sa.Column("user_agent", sa.String(400)),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])

    op.create_table(
        "siigo_connections",
        _pk(),
        sa.Column("username_enc", sa.Text, nullable=False),
        sa.Column("access_key_enc", sa.Text, nullable=False),
        sa.Column("access_token_enc", sa.Text),
        sa.Column("token_expires_at", sa.DateTime(timezone=True)),
        sa.Column("is_active", sa.Boolean, nullable=False),
        sa.Column("last_test_at", sa.DateTime(timezone=True)),
        sa.Column("last_test_ok", sa.Boolean),
        sa.Column("last_error", sa.Text),
        _user_fk("updated_by"),
        *_ts(),
    )

    op.create_table(
        "documents",
        _pk(),
        sa.Column("sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger, nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False),
        _user_fk("uploaded_by", nullable=False),
        *_ts(),
    )

    op.create_table(
        "invoices",
        _pk(),
        sa.Column("document_id", pg.UUID(as_uuid=True), sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("source_kind", sa.String(10), nullable=False),
        sa.Column("supplier_name", sa.String(300)),
        sa.Column("supplier_nit", sa.String(30)),
        sa.Column("invoice_prefix", sa.String(20)),
        sa.Column("invoice_number", sa.String(40)),
        sa.Column("issue_date", sa.Date),
        sa.Column("due_date", sa.Date),
        sa.Column("currency", sa.String(3)),
        sa.Column("payment_form", sa.String(100)),
        sa.Column("observations", sa.Text),
        sa.Column("subtotal", MONEY),
        sa.Column("discount_total", MONEY),
        sa.Column("tax_base", MONEY),
        sa.Column("vat_total", MONEY),
        sa.Column("other_taxes_total", MONEY),
        sa.Column("withholdings_total", MONEY),
        sa.Column("total", MONEY),
        sa.Column("extracted_original", pg.JSONB),
        sa.Column("validation_report", pg.JSONB),
        _user_fk("created_by", nullable=False),
        _user_fk("approved_by"),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("siigo_purchase_id", sa.String(100)),
        sa.Column("siigo_purchase_name", sa.String(60)),
        *_ts(),
    )
    op.create_index("ix_invoices_status", "invoices", ["status"])
    op.create_index(
        "uq_invoices_supplier_number",
        "invoices",
        ["supplier_nit", "invoice_prefix", "invoice_number"],
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text("status <> 'rejected' AND supplier_nit IS NOT NULL AND invoice_number IS NOT NULL"),
    )

    op.create_table(
        "invoice_lines",
        _pk(),
        sa.Column("invoice_id", pg.UUID(as_uuid=True), sa.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("line_no", sa.Integer, nullable=False),
        sa.Column("supplier_code", sa.String(100)),
        sa.Column("reference", sa.String(100)),
        sa.Column("barcode", sa.String(60)),
        sa.Column("name", sa.String(500), nullable=False),
        sa.Column("description", sa.Text),
        sa.Column("brand", sa.String(120)),
        sa.Column("presentation", sa.String(200)),
        sa.Column("unit", sa.String(40)),
        sa.Column("quantity", QTY),
        sa.Column("unit_price", MONEY),
        sa.Column("discount", MONEY),
        sa.Column("vat_rate", sa.Numeric(6, 3)),
        sa.Column("vat_amount", MONEY),
        sa.Column("subtotal", MONEY),
        sa.Column("total", MONEY),
        sa.Column("attributes", pg.JSONB, nullable=False),
        sa.Column("extracted_original", pg.JSONB),
        sa.Column("matched_siigo_code", sa.String(100)),
        sa.Column("matched_siigo_product_id", sa.String(100)),
        sa.Column("match_confidence", sa.Numeric(5, 4)),
        sa.Column("match_method", sa.String(30)),
        sa.Column("match_status", sa.String(20), nullable=False),
        sa.Column("previous_cost", MONEY),
        *_ts(),
        sa.UniqueConstraint("invoice_id", "line_no"),
    )

    op.create_table(
        "field_corrections",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("invoice_id", pg.UUID(as_uuid=True), sa.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("line_id", pg.UUID(as_uuid=True), sa.ForeignKey("invoice_lines.id", ondelete="CASCADE")),
        sa.Column("field", sa.String(80), nullable=False),
        sa.Column("original_value", pg.JSONB),
        sa.Column("new_value", pg.JSONB),
        _user_fk("user_id", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_field_corrections_invoice_id", "field_corrections", ["invoice_id"])

    op.create_table(
        "clarification_questions",
        _pk(),
        sa.Column("invoice_id", pg.UUID(as_uuid=True), sa.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("line_id", pg.UUID(as_uuid=True), sa.ForeignKey("invoice_lines.id", ondelete="CASCADE")),
        sa.Column("field", sa.String(80)),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("options", pg.JSONB),
        sa.Column("blocking", sa.Boolean, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("answer", pg.JSONB),
        _user_fk("answered_by"),
        sa.Column("answered_at", sa.DateTime(timezone=True)),
        *_ts(),
    )
    op.create_index("ix_clarification_questions_invoice_id", "clarification_questions", ["invoice_id"])
    op.create_index(
        "uq_open_question_per_field",
        "clarification_questions",
        ["invoice_id", "line_id", "field", "kind"],
        unique=True,
        postgresql_where=sa.text("status IN ('open', 'postponed')"),
    )

    op.create_table(
        "product_mappings",
        _pk(),
        sa.Column("siigo_product_code", sa.String(100), nullable=False),
        sa.Column("siigo_product_id", sa.String(100)),
        sa.Column("supplier_nit", sa.String(30), nullable=False),
        sa.Column("supplier_code", sa.String(100)),
        sa.Column("supplier_description", sa.String(500), nullable=False),
        sa.Column("supplier_description_normalized", sa.String(500), nullable=False),
        sa.Column("brand", sa.String(120)),
        sa.Column("presentation", sa.String(200)),
        sa.Column("is_active", sa.Boolean, nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False),
        _user_fk("confirmed_by", nullable=False),
        *_ts(),
    )
    op.create_index("ix_product_mappings_supplier_code", "product_mappings", ["supplier_nit", "supplier_code"])
    op.create_index("ix_product_mappings_supplier_desc", "product_mappings", ["supplier_nit", "supplier_description_normalized"])

    op.create_table(
        "category_attributes",
        _pk(),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("attribute_key", sa.String(60), nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("required", sa.Boolean, nullable=False),
        sa.Column("critical_for_matching", sa.Boolean, nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        sa.UniqueConstraint("category", "attribute_key"),
    )

    op.create_table(
        "pricing_rules",
        _pk(),
        sa.Column("scope", sa.String(20), nullable=False),
        sa.Column("category", sa.String(80)),
        sa.Column("target_gross_margin", sa.Numeric(6, 4)),
        sa.Column("markup_on_cost", sa.Numeric(6, 4)),
        sa.Column("rounding_step", sa.Numeric(12, 2)),
        sa.Column("max_cost_variation", sa.Numeric(6, 4)),
        sa.Column("is_active", sa.Boolean, nullable=False),
        *_ts(),
    )

    op.create_table(
        "siigo_operations",
        _pk(),
        sa.Column("invoice_id", pg.UUID(as_uuid=True), sa.ForeignKey("invoices.id")),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("dedupe_key", sa.String(200), nullable=False, unique=True),
        sa.Column("request_payload", pg.JSONB, nullable=False),
        sa.Column("response_body", pg.JSONB),
        sa.Column("http_status", sa.Integer),
        sa.Column("siigo_resource_id", sa.String(100)),
        sa.Column("attempts", sa.Integer, nullable=False),
        _user_fk("approved_by"),
        sa.Column("error_message", sa.Text),
        *_ts(),
    )
    op.create_index("ix_siigo_operations_invoice_id", "siigo_operations", ["invoice_id"])

    op.create_table(
        "siigo_request_logs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("operation_id", pg.UUID(as_uuid=True), sa.ForeignKey("siigo_operations.id")),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("path", sa.String(500), nullable=False),
        sa.Column("status_code", sa.Integer),
        sa.Column("duration_ms", sa.Integer, nullable=False),
        sa.Column("error_code", sa.String(100)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_siigo_request_logs_created_at", "siigo_request_logs", ["created_at"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        _user_fk("user_id"),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("entity_type", sa.String(60)),
        sa.Column("entity_id", sa.String(100)),
        sa.Column("details", pg.JSONB, nullable=False),
        sa.Column("ip_address", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])
    # Auditoría de solo inserción: impide UPDATE/DELETE incluso desde la aplicación.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION audit_logs_immutable() RETURNS trigger AS $$
        BEGIN RAISE EXCEPTION 'audit_logs es de solo inserción'; END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER audit_logs_no_update BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION audit_logs_immutable();
        """
    )

    # Atributos por categoría iniciales (configurables desde la app en fases siguientes).
    seed = sa.table(
        "category_attributes",
        sa.column("id", pg.UUID(as_uuid=True)),
        sa.column("category", sa.String),
        sa.column("attribute_key", sa.String),
        sa.column("label", sa.String),
        sa.column("required", sa.Boolean),
        sa.column("critical_for_matching", sa.Boolean),
        sa.column("sort_order", sa.Integer),
    )
    import uuid

    rows = [
        ("medicamentos", "principio_activo", "Principio activo", False, True),
        ("medicamentos", "concentracion", "Concentración", False, True),
        ("medicamentos", "forma_farmaceutica", "Forma farmacéutica", False, True),
        ("medicamentos", "presentacion", "Presentación", False, True),
        ("medicamentos", "registro_invima", "Registro sanitario INVIMA", False, False),
        ("medicamentos", "lote", "Lote", True, False),
        ("medicamentos", "fecha_vencimiento", "Fecha de vencimiento", True, False),
        ("dispositivos_medicos", "referencia", "Referencia", False, True),
        ("dispositivos_medicos", "modelo", "Modelo", False, True),
        ("dispositivos_medicos", "registro_invima", "Registro sanitario INVIMA", False, False),
        ("dispositivos_medicos", "lote_serie", "Lote o serie", False, False),
        ("dispositivos_medicos", "garantia", "Garantía", False, False),
        ("ortopedia", "talla", "Talla", False, True),
        ("ortopedia", "material", "Material", False, False),
        ("movilidad", "medidas", "Medidas", False, True),
        ("movilidad", "referencia", "Referencia", False, True),
        ("insumos", "presentacion", "Presentación (unidades por empaque)", False, True),
        ("insumos", "talla", "Talla", False, True),
        ("insumos", "lote", "Lote", False, False),
        ("insumos", "fecha_vencimiento", "Fecha de vencimiento", False, False),
    ]
    op.bulk_insert(
        seed,
        [
            {"id": uuid.uuid4(), "category": c, "attribute_key": k, "label": label, "required": r, "critical_for_matching": crit, "sort_order": i}
            for i, (c, k, label, r, crit) in enumerate(rows)
        ],
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_update ON audit_logs; DROP FUNCTION IF EXISTS audit_logs_immutable();")
    for table in (
        "audit_logs",
        "siigo_request_logs",
        "siigo_operations",
        "pricing_rules",
        "category_attributes",
        "product_mappings",
        "clarification_questions",
        "field_corrections",
        "invoice_lines",
        "invoices",
        "documents",
        "siigo_connections",
        "user_sessions",
        "users",
    ):
        op.drop_table(table)
