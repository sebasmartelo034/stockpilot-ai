# Arquitectura

```
Navegador ── HTTPS ──> Frontend Next.js (estático: Cloudflare Pages)
    │
    └── HTTPS + cookie de sesión httpOnly ──> Backend FastAPI (VPS)
                                                ├── PostgreSQL 16
                                                ├── Almacenamiento (carpeta local o Cloudflare R2)
                                                ├── API de Anthropic (solo PDF y fotos)
                                                └── Siigo: archivos Excel/XML (sin API en el plan actual)
```

## Flujo de una factura

```
cargar ─► procesar ─► revisar / responder dudas ─► aprobar ─► (usuario importa en Siigo) ─► marcar registrada
  │          │                  │                      │                                          │
  │          ├ XML/ZIP: parser DIAN determinista       ├ guía de asociación (Excel)               ├ historial de costos
  │          ├ PDF/foto: IA con esquema JSON estricto  ├ productos nuevos (plantilla Siigo)       └ propuestas de precio
  │          ├ validación matemática                   └ memoria de correspondencias
  │          ├ duplicados
  │          └ coincidencia con el catálogo + preguntas
  └ validación de formato, tamaño, integridad, legibilidad y hash
```

Estados: `uploaded → extracting → needs_review | ready → approved → registered`, además de `failed` y `rejected`.
Una factura solo queda `ready` si no hay dudas bloqueantes abiertas ni líneas sin producto.

## Principios

- **Supervisión humana.** StockPilot no modifica Siigo: genera archivos que el usuario importa. Nada se procesa al
  cargar y nada se genera sin aprobación.
- **IA solo donde aporta.** Solo transcribe PDF y fotos, y solo al esquema. Sumas, IVA, costos, márgenes, precios y
  coincidencias son código determinista.
- **Los documentos son datos no confiables.** El prompt indica que el texto del documento nunca es una instrucción.
  El XML se lee sin entidades externas (protección XXE) y los archivos se validan por su contenido, no por la extensión.
- **No inventar.** Lo que no aparece queda vacío y genera una pregunta. Lote, vencimiento e INVIMA solo se registran si
  aparecen o los ingresa el usuario.

## Motor de coincidencia (`services/product_matching`)

1. Correspondencias confirmadas (`product_mappings`), por NIT y código del proveedor o por descripción normalizada.
2. Código de barras / GTIN exacto, contra el campo de barras o contra códigos de producto que son GTIN.
3. Código del proveedor igual al código de Siigo (refuerza; no basta por sí solo).
4. Similitud de nombre (cobertura, Jaccard y secuencia) con sinónimos del sector (tab/tableta, und/unidad, cj/caja…).

Atributos críticos extraídos del texto: concentración o contenido (500 mg, 0,9 %, 50 g), unidades por empaque (x100),
talla (S/M/L, adulto/pediátrico), medidas (10x10, 7,5x15 cm), pulgadas y referencia o modelo (AS-35H). También el
**tipo de producto** (primera palabra: tiras ≠ lancetas ≠ glucómetro).

- Si difieren → coincidencia **baja** (nunca automática) y la pregunta explica la diferencia.
- Si un atributo está solo de un lado → máximo **media** (se pide confirmación).
- Si los dos mejores candidatos están muy cerca → **media**.
- Umbrales configurables (alta 0,85 y media 0,65 por defecto).

## Módulos del backend

| Módulo | Responsabilidad |
|---|---|
| `core/` | Configuración, BD, Argon2id, sesiones JWT revocables, almacenamiento |
| `services/siigo_service/files` | Plantilla Siigo: lectura del catálogo y generación de archivos (≤ 500 filas) |
| `services/siigo_service/api` | Cliente API oficial de Siigo (inactivo, probado) |
| `services/invoice_service` | Parser DIAN, validación, reglas de revisión, flujo completo (`pipeline.py`) |
| `services/ai_service` | Extracción de PDF/fotos con Claude y salida estructurada |
| `services/ocr_service` | Validación de archivos y preparación de imágenes |
| `services/product_matching` | Normalización, atributos críticos y motor de coincidencia |
| `services/pricing_service` | Costo unitario, variación, margen bruto vs. recargo, redondeo |
| `services/catalog_service` | Catálogo vigente en BD y construcción del motor |
