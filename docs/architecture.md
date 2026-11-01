# Arquitectura

```
Navegador ── HTTPS ──> Frontend Next.js (Cloudflare Pages, estático)
    │
    └── HTTPS, cookie de sesión httpOnly ──> Backend FastAPI (VPS)
                                               ├── PostgreSQL (metadatos, auditoría, operaciones)
                                               ├── Cloudflare R2 (documentos originales)       [fase 3]
                                               ├── Modelo multimodal (PDF / imagen → JSON)      [fase 3]
                                               └── siigo_service ── HTTPS ──> api.siigo.com
```

## Principios

- **Supervisión humana.** Nada se escribe en Siigo sin una aprobación explícita registrada en auditoría.
- **IA solo donde aporta.** El XML de factura electrónica DIAN (UBL 2.1) se lee con un parser determinista.
  La IA se usa para PDF e imágenes, siempre con salida en un esquema JSON estricto. Las sumas, los impuestos,
  los márgenes y los precios se calculan en código.
- **Los documentos son datos no confiables.** El texto extraído nunca se interpreta como instrucciones; el
  modelo recibe el documento como contenido y solo puede devolver el esquema.
- **No inventar.** Un campo que no aparece en el documento queda vacío y genera una pregunta. Nunca se rellena.
- **Un solo punto hacia Siigo.** `siigo_service` centraliza autenticación, límites, reintentos y bitácora.

## Módulos del backend

| Módulo | Responsabilidad | Fase |
|---|---|---|
| `core/` | Configuración, BD, hashing Argon2id, sesiones JWT revocables, cifrado Fernet | 1 |
| `services/siigo_service` | Cliente Siigo, token, límites, reintentos seguros, recursos | 2 |
| `services/ocr_service`, `ai_service` | Lectura de XML, PDF e imagen; extracción estructurada | 3 |
| `services/invoice_service` | Validación matemática y estados de la factura | 3–5 |
| `services/product_matching` | Mapeos → código/barras → aproximada con atributos críticos | 4 |
| `services/pricing_service` | Costo vs. costo anterior, margen bruto vs. recargo, redondeo | 6 |
| `services/approval_service` | Vista previa, aprobación y ejecución de operaciones | 5–6 |

## Motor de coincidencia (diseño para la fase 4)

1. Mapeo confirmado (`product_mappings`) por NIT y código del proveedor, o por descripción normalizada.
2. Código de referencia exacto, o código de barras exacto contra Siigo.
3. Búsqueda aproximada sobre nombre y descripción normalizados, con puntaje.
4. Los **atributos críticos** de la categoría (concentración, presentación, talla, medidas, modelo) se
   comparan aparte. Si difieren o faltan en un lado, la coincidencia **nunca** supera "media", sin importar
   el puntaje del texto.
5. Umbrales configurables: exacta (se propone), alta (se revisa), media (se confirma), baja (no se asigna).
