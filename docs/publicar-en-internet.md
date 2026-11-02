# Publicar StockPilot en internet (gratis, Google Cloud Run + Neon)

Así StockPilot queda disponible siempre en una dirección `https://stockpilot-….run.app`, sin tener el PC encendido.

| Pieza | Servicio | Costo |
|---|---|---|
| Aplicación (API + interfaz) | Google Cloud Run, región us-central1 | 0 USD dentro del plan siempre gratuito (180.000 vCPU-segundos al mes) |
| Archivos (facturas y Excel) | Google Cloud Storage, privado | 0 USD hasta 5 GB |
| Base de datos | Neon (PostgreSQL) | 0 USD (1 GB) |
| Lectura de PDF y fotos | API de Anthropic (opcional) | Centavos de dólar por factura |

Google pide una tarjeta para **verificar** la cuenta de facturación. El script crea una **alerta por correo** si el
gasto pasa de 0,50 USD. Las alertas avisan, no detienen el servicio. StockPilot queda configurado con máximo una
instancia, que se apaga cuando nadie lo usa: con el uso de una tienda no se acerca al límite gratuito.

## Paso 1. Base de datos en Neon (5 minutos)
1. Entra a https://neon.com y regístrate (puedes usar tu cuenta de Google).
2. Crea un proyecto: nombre `stockpilot`, PostgreSQL 16 o superior, región **AWS US East (N. Virginia)** (la más
   cercana a Google us-central1).
3. En el panel del proyecto pulsa **Connect** y copia la cadena de conexión que empieza por `postgresql://`. Guárdala:
   la pegarás en el paso 3. Es una contraseña: no la compartas.

## Paso 2. Cuenta de Google Cloud (5 minutos)
1. Entra a https://console.cloud.google.com con tu cuenta de Google y acepta los términos.
2. Ve a **Facturación** y crea una cuenta de facturación con tu tarjeta (solo verificación).
   Si Google ofrece créditos de prueba, puedes aceptarlos; no son necesarios.

## Paso 3. Publicar (doble clic)
No necesitas Docker para esto: la construcción se hace en los servidores de Google.

1. Doble clic en **DESPLEGAR.bat**, en la carpeta del proyecto.
   - Si falta la herramienta de Google Cloud, la instala; cierra la ventana y vuelve a ejecutar DESPLEGAR.bat.
   - Se abre el navegador para que inicies sesión con Google y autorices.
   - Crea el proyecto, vincula la facturación, activa los servicios, crea el almacenamiento privado y la alerta.
   - Te pide: la cadena de conexión de Neon, tu correo y una contraseña de administrador (mínimo 12 caracteres) y,
     opcionalmente, la clave de Anthropic. Lo que escribas no se ve en pantalla ni queda guardado en la carpeta.
   - Construye y publica (5 a 15 minutos) y abre StockPilot en el navegador.
2. **Guarda la dirección** que aparece al final (`https://stockpilot-….run.app`). Agrégala a favoritos en el PC y el celular.
3. **Entra de inmediato** con tu correo y contraseña. StockPilot te pide activar la **verificación en dos pasos**:
   - Instala Google Authenticator o Microsoft Authenticator.
   - En la app elige "Ingresar una clave de configuración", escribe la clave que muestra StockPilot y luego el
     código de 6 dígitos.
   - Guarda los 10 códigos de recuperación fuera del computador.

   Detalles y qué hacer si pierdes el celular: [seguridad.md](seguridad.md).

## Después
- **Actualizar** a una nueva versión de StockPilot: reemplaza los archivos del proyecto y vuelve a ejecutar
  DESPLEGAR.bat. Solo publica; no vuelve a pedir datos. Ahí también puedes cambiar la clave de Anthropic.
- **Primera vez en la nube:** la base de datos empieza vacía. Vuelve a cargar el catálogo de Siigo en Productos y
  configura la regla de precios.
- **Velocidad:** si nadie lo usó en un rato, la primera carga tarda unos segundos mientras despierta.
- **Seguridad:** verificación en dos pasos obligatoria, HTTPS, bloqueo tras 5 intentos fallidos, sesiones que se
  cierran a los 60 minutos sin uso y protección contra CSRF. Ver [seguridad.md](seguridad.md).
- **Respaldo:** Neon guarda historial de cambios recientes. Para una copia propia: en Neon → Backup & Restore, o
  pídeme un script de respaldo hacia tu PC.
