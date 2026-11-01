# Integración con Siigo Nube

## Por qué por archivos y no por API

La empresa tiene el plan **POS Esencial**. En Siigo Nube no aparece la opción de credenciales API: ni en
Alianzas («Mi credencial API») ni en Configuración → Alianzas e integraciones, donde solo están Siigo Pay y Mercado
Pago. Según la documentación de integradores, la API se incluye en los planes del software administrativo
(Profesional Independiente, Emprendedor y Premium).

Por eso StockPilot se conecta con Siigo mediante las funciones de importación y exportación que el plan sí trae.
El cliente de la API oficial (`backend/app/services/siigo_service/api/`) queda implementado y probado, pero inactivo,
por si en el futuro la empresa cambia de plan.

## Lo que se verificó en la cuenta (1 de noviembre de 2026)

| Función de Siigo | Ruta en Siigo | Uso en StockPilot |
|---|---|---|
| Plantilla para modificar productos existentes | Productos → Crear / Importar → Importación de productos y servicios → Paso 1 | **Entrada:** catálogo (535 productos) |
| Importación de productos (Excel) | Mismo lugar → Paso 2 | **Salida:** productos nuevos y precios |
| Importa una Compra o Gasto desde XML o ZIP | Inicio | **Salida:** guía de asociación línea por línea |
| Crear compra manual | Mismo diálogo | Facturas sin XML (PDF o foto) |
| Valorización de inventarios (costos) | Productos → Ver reportes | **No disponible:** el plan lo bloquea |

### Plantilla de productos (columnas exactas)

Se leyó la definición oficial de columnas (`importProduct/GetColumnsList`) y el archivo generado por Siigo:

- Hoja visible **Datos** con 32 columnas (A a AF) y hoja oculta **Listas** con los valores permitidos.
- Columnas obligatorias: Tipo de Producto, Categoría de Inventarios / Servicios, Código del Producto, Nombre,
  ¿Inventariable?.
- **Máximo 500 registros y 1 MB por archivo.** StockPilot divide los archivos automáticamente.
- El código debe ser **idéntico** al existente para modificar; si no, Siigo crea un duplicado. "001" ≠ "1":
  StockPilot escribe los códigos como texto.
- Precios: **una celda vacía no modifica** el precio; "0.00" lo pone en cero.
- Marca y Modelo: sin espacios y con máximo 50 caracteres, por regla de Siigo.
- Valores de la hoja Listas en la cuenta: Tipo `P-Producto`/`S-Servicio`, Categoría `1 Productos`, impuestos
  `1-IVA 19%`, `2-IVA 5%`, `22-IVA 0%`, `23-IVA 16%`, `16-Impoconsumo 8%`, `17-Impoconsumo por valor`, y
  retenciones `3-Retefuente 11%`…`93-Retefuente 20%`.

### Datos del catálogo actual (para calibrar la coincidencia)

- 535 productos, todos en la categoría "1 Productos"; ninguno tiene marca, modelo ni referencia de fábrica.
- 205 tienen código de barras y 169 usan el código de barras como código del producto. 275 usan códigos `PD…`.
- 508 no tienen impuesto configurado; 199 no controlan inventario.
- Hay códigos irregulares (`)94=7328501`, `PD`, `pd102155`) que conviene corregir en Siigo.

### Importación de compras desde XML

Siigo lee el XML o ZIP del proveedor, pero **cada ítem queda «Por asociar»** hasta que el usuario busca el producto
de Siigo correspondiente. Esa es la tarea que StockPilot resuelve: la guía dice, línea por línea (mismo N° y orden
del XML), qué código de Siigo elegir. Siigo indica además que en facturas con varias formas de pago se importan todos
los datos excepto el valor de cada forma.

## Prevención de duplicados

1. Archivo idéntico (SHA-256) → no se vuelve a cargar.
2. Mismo NIT + prefijo + número de factura → la segunda queda rechazada como duplicada (índice único en BD).
3. Cada factura se marca como registrada con el número de comprobante de Siigo (p. ej. FC-1-73), que no se puede
   reutilizar en otra factura.
4. Los archivos generados registran si ya se importaron en Siigo.

## Costos

Como el reporte de valorización está bloqueado en el plan, StockPilot construye su propio historial de costos con
cada factura que se marca como registrada. La primera compra de cada producto no tiene «costo anterior».
