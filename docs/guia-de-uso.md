# Guía de uso de StockPilot AI

## Parte 1. Instalación (una sola vez)

1. Descomprime `stockpilot-ai.zip`, por ejemplo en `Documentos\stockpilot-ai`.
2. Haz doble clic en **INSTALAR.bat**.
   - Si Docker Desktop no está instalado, lo instala con winget (Windows te pedirá permiso de administrador:
     acepta). Luego **reinicia el PC**, abre **Docker Desktop**, acepta sus términos (puedes omitir crear cuenta) y
     vuelve a hacer doble clic en INSTALAR.bat. Si Windows pide activar WSL o la virtualización, acepta.
   - Te pide tu correo y una contraseña (mínimo 12 caracteres): serán tu usuario de StockPilot.
   - Opcional: la clave de la API de Anthropic para leer PDF y fotos (Enter para omitir).
   - Genera solo las claves internas, construye todo, ejecuta las pruebas automáticas y abre http://localhost:3000.
3. Inicia sesión con tu correo y contraseña.

Después usa **INICIAR.bat** para encender, **DETENER.bat** para apagar y **RESPALDAR.bat** para hacer copia de
seguridad de la base de datos (hazlo al menos una vez por semana y guarda la carpeta `respaldos` en otro lugar).

**Lectura de PDF y fotos (opcional):** crea una cuenta en https://platform.claude.com, agrega saldo y crea una API
key. Pégala en la línea `ANTHROPIC_API_KEY=` del archivo `.env` (ábrelo con el Bloc de notas) y ejecuta DETENER.bat
e INICIAR.bat. Los XML y ZIP de factura electrónica no la necesitan.

## Parte 2. Preparación en Siigo (una vez, y cada vez que cambien productos)

### 7. Carga tu catálogo de Siigo
1. En Siigo Nube: **Productos y servicios** → **Crear / Importar** → **Importación de productos y servicios**.
2. Paso 1: **Descargar plantilla para modificar los productos existentes**.
3. Grupo de inventario: **Todos**. Deja **todos los campos marcados** → **Descargar plantilla**.
4. En StockPilot: **Productos** → **Cargar catálogo** → elige ese archivo sin modificarlo.

Repite esto cada vez que crees productos, cambies precios o importes archivos de StockPilot en Siigo.

### 8. Configura tus reglas (Configuración)
- **Regla de precio:** margen bruto (recomendado) o recargo sobre costo, porcentaje, redondeo (p. ej. 100) y a partir
  de qué variación de costo preguntar (p. ej. 10 %).
- **IVA como costo:** márcalo solo si tu empresa **no** descuenta el IVA de las compras (no responsable de IVA).
  Pregúntaselo a tu contador.
- **Prefijo de productos nuevos:** `PD` (como tus códigos actuales).

### Recomendado en Siigo
Tienes códigos irregulares (`)94=7328501`, `PD`, `pd102155`) y ningún producto con marca. Corregirlos en Siigo mejora
la identificación. Más importante aún: que los nombres incluyan talla, presentación o concentración
(«GUANTES NITRILO TALLA M CAJA X 100», no «GUANTES DE NITRILO AZUL»).

## Parte 3. Uso diario: de la factura a Siigo

### 9. Carga la factura
**Nueva factura** → arrastra el archivo. Prefiere siempre el **ZIP o XML** que te envía el proveedor por correo
(viene con la factura electrónica). Si solo tienes papel, toma la foto de frente, con buena luz y toda la hoja.
Pulsa **Procesar factura**.

### 10. Revisa y resuelve las dudas
La pantalla muestra:
- **Dudas por resolver.** Las que dicen «impiden aprobar» son obligatorias. Para cada una puedes elegir el producto
  correcto, buscar otro, marcarlo como producto nuevo, no registrar la línea, corregir el dato o confirmar que la
  factura viene así. Las no bloqueantes (lote y vencimiento, cambios de costo) puedes responderlas o posponerlas.
- **Productos de la factura**, con el producto de Siigo asociado y por qué se asoció (código de barras,
  correspondencia guardada, nombre), además del costo anterior → nuevo y su variación.
  - *Confirmado*: seguro. *Propuesto*: revísalo y pulsa **Confirmar** o **Cambiar producto**.
  - *Sin identificar*: elige el producto o márcalo como producto nuevo.
- **Corregir encabezado / Corregir datos**: cada cambio queda en el historial con el valor original.

### 11. Aprueba
**Aprobar factura** muestra exactamente qué se va a generar. Al confirmar, StockPilot crea:
- la **guía de registro** (Excel), y
- si hay productos nuevos, el **Excel de productos nuevos** en la plantilla oficial de Siigo.

Las correspondencias quedan guardadas: la próxima factura de ese proveedor se reconocerá sola.

### 12. Registra en Siigo (en la misma pantalla aparecen los pasos)
1. **Si hay productos nuevos:** Siigo → Productos → Crear / Importar → Importación de productos y servicios →
   Paso 2 → selecciona el Excel de StockPilot → **Importar**. En StockPilot pulsa «Ya lo importé en Siigo».
2. **Compra:** Siigo → Inicio → **Importa una Compra o Gasto desde XML o ZIP** → selecciona el **mismo XML/ZIP**.
   En la tabla de ítems, a cada N° asígnale el código de Siigo que dice la guía hasta que todos queden «Asociado».
   Revisa la forma de pago y la bodega, y guarda.
   *Si la factura era PDF o foto:* usa **Crear compra manual** y digita cada línea según la guía.
3. Copia el número que Siigo le dio a la compra (por ejemplo `FC-1-73`) y, en StockPilot, pulsa
   **Marcar como registrada en Siigo**.

Al marcarla se guardan los costos de esa compra y se proponen los cambios de precio.

### 13. Actualiza precios (cuando aparezcan)
**Actualización de precios** muestra cada producto con su costo anterior y nuevo, el precio y margen actuales, y el
precio y margen sugeridos. Para cada uno: escribe otro precio si quieres, pulsa **Aprobar** o
**Conservar precio actual**. Luego **Generar archivo para Siigo** → descárgalo → impórtalo en Siigo (misma ruta del
paso 12.1). El archivo solo cambia «Precio de venta 1» y copia el resto de cada producto tal como está. Después
vuelve a cargar el catálogo (paso 7).

## Qué hace y qué no hace StockPilot

- No modifica Siigo por su cuenta: todo pasa por archivos que tú importas.
- No inventa datos: si algo no se lee, pregunta.
- No asocia productos solo porque el nombre se parezca: una talla, presentación, concentración, medida o referencia
  distinta siempre requiere tu decisión.
- No valida cumplimiento regulatorio: registra lote, vencimiento e INVIMA solo si aparecen o los ingresas.
- La primera compra de cada producto no tiene «costo anterior»: el historial se construye con el uso, porque tu plan
  de Siigo no permite exportar costos.

## Problemas frecuentes

| Situación | Qué hacer |
|---|---|
| «Este archivo ya fue cargado» | Es el mismo archivo; abre la factura existente |
| Factura rechazada como «Duplicada» | Ya existe otra con el mismo NIT y número; revisa esa |
| «No se pudo leer» en un PDF | Configura `ANTHROPIC_API_KEY` o carga el XML/ZIP |
| La foto es «muy pequeña» | Tómala más cerca o con mejor resolución |
| Siigo rechaza el Excel | Revisa que importas el archivo sin abrirlo ni guardarlo en Excel (Excel puede cambiar códigos como 007 → 7) |
| No aparece un producto que creaste en Siigo | Vuelve a cargar el catálogo (paso 7) |
