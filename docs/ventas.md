# Ventas inteligentes (Camino 2)

StockPilot prepara la venta y tú la registras en el POS de Siigo. Tu plan (POS Esencial) no tiene API, así que
StockPilot **no** factura en Siigo ni simula hacerlo. Una venta figura como **registrada** solo cuando escribes el
número del documento que generó el POS (en tu cuenta tienen la forma `FV-4-118`).

## Flujo

1. **Nueva venta.** Hay dos formas de hacerlo, y ambas pasan por el mismo motor:
   - **Escribir la venta**, una idea por renglón:
     ```
     cliente CC 1067939941 Mary Cruz Estrada
     2 tiras accu-chek guide x 50
     1 glucómetro accu-chek guide a 110.000
     3 gasas estériles 10x10 con 5% de descuento
     pago efectivo 100.000, nequi 150.000
     ```
     Con la clave de Anthropic configurada, la IA transcribe el texto. Sin ella se usan reglas. En ningún caso la IA
     elige productos, pone precios ni calcula.
   - **Formulario asistido.** Eliges el cliente, buscas cada producto en el catálogo y escribes cantidades,
     descuentos y pagos.
2. **Preguntas.** StockPilot pregunta lo que no esté claro antes de dejarte aprobar:
   - un cliente que no existe o que falta;
   - un producto ambiguo, por ejemplo silla de 18 o de 20 pulgadas, o acetaminofén de 500 o de 325 mg;
   - un producto sugerido que hay que confirmar;
   - una cantidad que falta (una presentación como "x 50" no se toma como cantidad);
   - un precio escrito distinto al del catálogo;
   - un producto sin precio o con un impuesto desconocido;
   - un medio de pago ambiguo ("tarjeta": ¿débito o crédito?);
   - pagos que no suman el total.
3. **Aprobación.** Necesita a un administrador si hay un precio distinto al del catálogo o un descuento por encima
   del máximo configurado.
4. **Ficha de caja.** Se imprime y tiene el cliente, los códigos de producto, las cantidades, los precios con IVA,
   los descuentos, los pagos, el cambio y los totales que debes verificar en el POS.
5. **Registro en el POS.** Facturas en Siigo con la ficha y escribes el número del documento en StockPilot. Un mismo
   número no se puede usar en dos ventas.

Si te equivocas antes de registrar, usa **Reabrir** o **Cancelar**. Una venta registrada se anula en Siigo con una
nota crédito; StockPilot conserva el registro.

## Reglas de cálculo

- El precio es el de la lista de precios configurada del catálogo de Siigo (por defecto, "Precio de venta 1").
- Si el catálogo dice que el precio **no** incluye IVA, se suma el IVA del producto. Un producto sin impuesto en el
  catálogo se vende sin IVA. Si tiene otro impuesto (p. ej. impoconsumo), StockPilot te pregunta la tarifa.
- Por línea se calcula así:
  - bruto = cantidad × precio con IVA;
  - descuento = bruto × %;
  - total = bruto − descuento;
  - IVA = total − total ÷ (1 + tarifa).
- Pagos:
  - Con un solo medio de pago sin monto, se entiende que paga el total.
  - Con varios medios, cada uno necesita su monto.
  - Solo el efectivo puede superar el total, y la diferencia es el cambio.

## Clientes

- El número de documento es único, así que no hay clientes duplicados. Consumidor Final (222222222222) viene creado.
- **Cargar Excel de Siigo** (en Clientes, solo administrador):
  - reconoce las columnas por su nombre (identificación, nombre, teléfono, correo, ciudad);
  - completa los datos que falten en los clientes que ya existen;
  - informa las filas que omitió.
- Un cliente creado en StockPilot aparece como "StockPilot": quizá no exista en Siigo. La ficha te lo recuerda
  para que lo crees en el POS con los mismos datos.

## Lo que StockPilot no hace

- **Existencias.** Siigo no entrega el inventario a StockPilot en tu plan, así que las existencias las confirma el
  POS al facturar.
- **Registro en Siigo.** No registra nada en Siigo por su cuenta ni usa automatización del navegador.

## Memoria de nombres

Cuando confirmas a mano qué producto era "tirillas accu", StockPilot lo recuerda y la próxima vez lo reconoce
directamente. Estas correspondencias aparecen en Productos con el proveedor "VENTAS" y se pueden borrar allí.
