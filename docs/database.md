# Base de datos

PostgreSQL 16 (se requiere 15 o superior por `NULLS NOT DISTINCT`). Migraciones con Alembic (`backend/migrations`).

| Tabla | Propósito |
|---|---|
| `users`, `user_sessions` | Usuarios (Argon2id) y sesiones revocables |
| `siigo_connections` | Credenciales y token de Siigo, cifrados con Fernet |
| `documents` | Archivo original: SHA-256 único, tipo, tamaño, ubicación en R2 |
| `invoices` | Encabezado extraído y corregido; único por (NIT, prefijo, número) salvo las rechazadas |
| `invoice_lines` | Líneas, atributos por categoría (JSONB), coincidencia con Siigo y costo anterior |
| `field_corrections` | Valor original y valor nuevo de cada corrección manual, con su autor |
| `clarification_questions` | Preguntas vinculadas a un campo o línea; una sola abierta por campo |
| `product_mappings` | Correspondencias confirmadas por usuarios, reutilizadas en facturas futuras |
| `category_attributes` | Atributos configurables por categoría; `critical_for_matching` bloquea la coincidencia automática |
| `pricing_rules` | Margen bruto **o** recargo sobre costo, redondeo y variación máxima |
| `siigo_operations` | Cada escritura en Siigo con `dedupe_key` único y estado `pending/sending/succeeded/failed/uncertain` |
| `siigo_request_logs` | Bitácora de llamadas HTTP: método, ruta, estado y duración (sin secretos) |
| `audit_logs` | Auditoría de solo inserción; un trigger impide UPDATE y DELETE |

Verificar que los modelos y la migración coinciden: `alembic check`.

Copias de seguridad: `pg_dump` diario y cifrado (ver deployment.md).
