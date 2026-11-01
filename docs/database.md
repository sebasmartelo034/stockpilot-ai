# Base de datos

PostgreSQL 16 (mínimo 15, por `NULLS NOT DISTINCT`). La migración inicial (`backend/migrations/versions/0001_initial.py`)
está escrita en SQL explícito y se verificó en PostgreSQL 16: creación, reversión y nueva creación.

| Tabla | Propósito |
|---|---|
| `users`, `user_sessions` | Usuarios (Argon2id) y sesiones revocables |
| `documents` | Archivo original: SHA-256 único, tipo real, tamaño, ubicación |
| `invoices` | Encabezado extraído y corregido, estado, validación, referencia del comprobante en Siigo. Único por NIT + prefijo + número (salvo rechazadas) |
| `invoice_lines` | Líneas en el orden del documento, decisión de producto, candidatos, producto nuevo propuesto, costos |
| `field_corrections` | Valor original y nuevo de cada corrección manual, con su autor |
| `clarification_questions` | Dudas ligadas a un campo o línea; una sola abierta por campo y tipo; no se repiten las respondidas |
| `product_mappings` | Correspondencias proveedor → producto Siigo confirmadas al aprobar |
| `catalog_imports`, `catalog_products` | Cada carga del catálogo de Siigo; `row` guarda las 32 columnas exactas |
| `cost_records` | Historial de costo unitario por producto (al marcar registrada) |
| `price_changes` | Propuestas de precio: sugerido → aprobado → exportado, o descartado |
| `siigo_exports` | Archivos generados para Siigo y si ya se importaron |
| `pricing_rules` | Margen bruto **o** recargo, redondeo y variación máxima |
| `category_attributes` | Atributos por categoría (medicamentos, dispositivos, ortopedia…) |
| `app_settings` | Umbrales, IVA como costo y valores por defecto de productos nuevos |
| `audit_logs` | Auditoría de solo inserción (un trigger impide UPDATE y DELETE) |

Para verificar que los modelos coinciden con la migración: `docker compose exec backend alembic check`.
Las copias de seguridad están en [deployment.md](deployment.md).
