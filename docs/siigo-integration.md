# Integración con Siigo Nube

Fuente: documentación oficial, https://developers.siigo.com/docs/siigoapi/ (consultada el 1 de noviembre de 2026).
Todo el tráfico con Siigo pasa por `backend/app/services/siigo_service/`.

## Requisitos de la cuenta

- La API de Siigo está disponible solo en algunos planes del software administrativo. Confirma con Siigo
  que tu plan la incluye.
- Las credenciales se generan en **Siigo Nube → Alianzas → Mi credencial API**: usuario API y access key.
- La empresa de pruebas de Siigo se solicita a soporte con el NIT registrado. Sin ella, todas las pruebas
  de escritura se hacen sobre la empresa real, supervisadas.

## Reglas verificadas que el cliente respeta

| Regla oficial | Cómo se implementa |
|---|---|
| `POST /auth` con `username` y `access_key`; responde `access_token` (JWT) con `expires_in: 86400` | Token en memoria y cifrado en BD; se renueva 10 min antes de vencer; ante un 401 se reautentica una sola vez |
| Header `Partner-Id` en todas las peticiones (3-100 alfanuméricos, nombre real de la app) | `SIIGO_PARTNER_ID=StockPilotAI`, validado al construir el cliente |
| Máximo 100 peticiones/min por empresa (10 en pruebas); error `requests_limit`, backoff exponencial | Limitador de ventana deslizante (90/min por defecto) y reintentos con backoff de 5, 10 y 20 s |
| Bloqueo temporal si más del 80 % de las peticiones fallan durante 7 días | Validación local antes de llamar; los errores 4xx nunca se reintentan |
| Errores: `{"Status", "Errors": [{"Code", "Message", "Params", "Detail"}]}` | `parse_error_body` → `SiigoError` con detalle por campo |
| `Idempotency-Key` solo para invoices, credit-notes, journals y vouchers | **No sirve para compras.** La deduplicación es propia (ver abajo) |

## Recursos

| Recurso | Uso en StockPilot | Estado |
|---|---|---|
| `GET /v1/products` (filtros `code`, `active`, `page`, `page_size`…) | Catálogo para emparejar productos | Verificado; implementado |
| `GET /v1/products/{id}` | Detalle de producto | Verificado; implementado |
| `GET /v1/customers` (`identification`, `type=Supplier`…) | Proveedores | Verificado; implementado |
| `GET /v1/purchases`, `GET /v1/purchases/{id}` | Compras existentes, detección de duplicados y reconciliación | Funcionalidad documentada; los filtros exactos del listado se confirman con tu cuenta |
| `POST /v1/purchases` | Registrar la compra aprobada | Verificado; se implementa en la fase 6 |
| `PUT /v1/purchases/{id}` | Edición | Verificado; no se usa |
| `GET /v1/document-types?type=FC` | Tipo de comprobante de compra | Referenciado por la documentación de compras |
| `GET /v1/payment-types` (filtro FC) | Medio de pago de la compra | Referenciado; el nombre exacto del parámetro se confirma en la fase 2 |
| `GET /v1/taxes` | IDs de impuestos y retenciones | Referenciado |
| Actualización de productos y precios | Fase 6 | Pendiente de verificar en la documentación |

## Restricciones de la factura de compra (`POST /v1/purchases`)

- `document.id`, `date`, `supplier.identification`, `provider_invoice`, `items` y `payments` son obligatorios.
- El proveedor debe **existir y estar activo**. StockPilot no lo crea automáticamente.
- Cada `items.code` debe **existir y estar activo**. Un producto desconocido bloquea la compra hasta que el
  usuario lo asocie o apruebe crearlo como operación separada.
- `provider_invoice.prefix`: alfanumérico, máximo 6 caracteres. `provider_invoice.number`: solo dígitos, máximo 11.
- `items.quantity`: máximo 2 decimales. `items.price`: máximo 6 decimales. `payments.value`: máximo 2 decimales.
- `payments.due_date` es obligatorio si el medio de pago maneja vencimiento.
- Nota: el ejemplo oficial muestra una respuesta (cantidad 3, total 3000) que no coincide con la petición
  (cantidad 8). La verificación posterior compara lo enviado con lo que Siigo devuelve.

## Prevención de duplicados (sin Idempotency-Key)

1. `documents.sha256` es único: el mismo archivo no se carga dos veces.
2. Hay un índice único sobre (NIT, prefijo, número) de las facturas no rechazadas.
3. Cada escritura crea una fila en `siigo_operations` con `dedupe_key` único **antes** de enviarse.
4. Ante timeout, corte de conexión o 5xx en una escritura, el cliente lanza `SiigoUncertainError` y la
   operación queda en `uncertain`. No se reenvía hasta consultar `GET /v1/purchases` y confirmar si existe.
5. `ConnectError` (la petición nunca salió) y 429 (Siigo la rechazó sin procesarla) sí son reintentables.
