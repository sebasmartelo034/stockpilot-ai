# StockPilot AI

Agente supervisado para las facturas de compra de un negocio de insumos médicos, hospitalarios y ortopédicos que usa
Siigo Nube (plan POS Esencial, sin API). El usuario carga la factura, resuelve las dudas y aprueba. StockPilot le
entrega los archivos y la guía para registrarla en Siigo en minutos.

## Qué hace

- Lee facturas **XML/ZIP DIAN** (sin IA, exacto), **PDF y fotos** (IA con esquema estricto).
- Valida sumas, descuentos, IVA y totales, e indica dónde está cada diferencia.
- Identifica cada producto contra tu catálogo de Siigo sin confundir tallas, presentaciones, concentraciones, medidas
  ni referencias, y aprende las correspondencias que confirmas.
- Pregunta cuando hay dudas: producto desconocido, presentación distinta, valores que no cuadran, datos faltantes,
  medicamentos sin lote o vencimiento, cambios de costo.
- Al aprobar genera la **guía de registro** (qué producto de Siigo asociar a cada línea del XML) y el **Excel de
  productos nuevos** en la plantilla oficial de Siigo.
- Lleva el historial de costos y propone precios de venta (margen bruto o recargo, con redondeo), que se aprueban
  aparte y se exportan en la plantilla de Siigo.
- **Ventas inteligentes**: la venta se escribe en lenguaje natural o con un formulario. StockPilot identifica cliente
  y productos, calcula con los precios del catálogo, pregunta lo que no esté claro y, tras tu aprobación, genera la
  ficha de caja para el POS de Siigo. La venta queda registrada solo cuando escribes el número del documento del POS
  ([docs/ventas.md](docs/ventas.md)).
- Seguridad para internet: verificación en dos pasos obligatoria, bloqueo de intentos, sesiones con expiración por
  inactividad, protección CSRF y cabeceras estrictas ([docs/seguridad.md](docs/seguridad.md)).
- Auditoría inmutable y prevención de duplicados.

## Arranque

En Windows: descomprime el proyecto y haz doble clic en **INSTALAR.bat** (instala Docker si falta, configura,
construye, verifica y abre la aplicación). Manualmente: `copy .env.example .env`, completa los valores y
`docker compose up --build`.

Luego abre http://localhost:3000. Guía paso a paso: [docs/guia-de-uso.md](docs/guia-de-uso.md).

## Estado de verificación

| Parte | Cómo se verificó |
|---|---|
| Lectura del catálogo y archivos para Siigo | Estructura leída de la cuenta real; 11 pruebas, incluido el ida y vuelta sin alterar datos |
| Parser DIAN, validación, reglas de revisión, precios, coincidencia | 36 pruebas automáticas |
| Extracción con IA y validación de archivos | 8 pruebas con respuestas simuladas; el esquema respeta los límites de la API |
| Migración SQL | Ejecutada en PostgreSQL 16 (crear, revertir, crear) |
| Flujo completo con base de datos | `tests/test_pipeline_integration.py`: se ejecuta en tu equipo con Docker |
| Ventas: cálculos, interpretación de texto, pagos | `tests/test_sales_parsing.py` (24 pruebas) |
| Ventas: flujo completo con base de datos | `tests/test_sales_integration.py`: se ejecuta en tu equipo con Docker (ACTUALIZAR.bat) |
| Verificación en dos pasos | `tests/test_mfa.py`: vectores oficiales del RFC 6238, no reutilización, recuperación, cifrado |
| Migración 0003 (seguridad) | Ejecutada en PostgreSQL 16 (crear, revertir, crear) |
| Migración 0002 (ventas) | Ejecutada en PostgreSQL 16 (crear, revertir, crear) y restricciones probadas |
| Interfaz | Tipado verificado; falta la primera ejecución con `docker compose up` |

## Documentación

[Arquitectura](docs/architecture.md) · [Integración con Siigo](docs/siigo-integration.md) ·
[Base de datos](docs/database.md) · [Despliegue](docs/deployment.md) · [Guía de uso](docs/guia-de-uso.md) ·
[Publicar gratis en Render](docs/publicar-en-render.md) · [Publicar en Google Cloud Run](docs/publicar-en-internet.md) · [Ventas inteligentes](docs/ventas.md)

Para aplicar una versión nueva en tu PC: copia los archivos encima de la carpeta y haz doble clic en **ACTUALIZAR.bat**
(respalda la base de datos, reconstruye, migra y corre las pruebas).
