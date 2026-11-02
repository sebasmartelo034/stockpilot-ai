# Seguridad de StockPilot en internet

## Qué protege a StockPilot

### Acceso
- **Verificación en dos pasos obligatoria en internet** (Google o Microsoft Authenticator).
  - Aunque alguien obtenga tu contraseña, no entra sin el código de 30 segundos de tu celular.
  - Un mismo código no se acepta dos veces.
  - Te entrega 10 códigos de recuperación de un solo uso, por si pierdes el celular.
- **Contraseñas guardadas con Argon2id**, el estándar recomendado.
  - Mínimo 12 caracteres.
  - No hay registro público de usuarios: solo existe el administrador que creó DESPLEGAR.bat.
- **Bloqueo por intentos fallidos.** Tras 5 fallos en 15 minutos, contraseña o código, se bloquea por correo y por IP.
  - La IP se toma de la que añade Google, no de la que dice el visitante, así que no se puede falsificar para
    saltarse el bloqueo.
- **Sesiones cortas y revocables.**
  - La cookie está cifrada, es `httpOnly`, `Secure` y `SameSite=Strict`.
  - Una sesión se cierra tras 60 minutos sin uso y dura como máximo 10 horas.
  - En **Seguridad de la cuenta** ves las sesiones abiertas y puedes cerrar las demás.
  - Al cambiar la contraseña se cierran las demás sesiones.

### Navegador y servidor
- **Protección contra CSRF.** El servidor rechaza cualquier cambio que no venga de la propia página de StockPilot.
- **Cabeceras de seguridad:**
  - Content-Security-Policy: solo carga código del propio sitio.
  - HSTS: siempre HTTPS.
  - Prohibido mostrarla dentro de otra página (contra el *clickjacking*).
  - Sin caché para los datos del negocio.
  - Sin acceso a cámara, micrófono ni ubicación.
- **CORS cerrado en internet:** ningún otro sitio puede llamar la API con tu sesión.
- **Documentación técnica de la API apagada en producción.**

### Datos
- **Base de datos (Neon):**
  - conexión cifrada (`sslmode=require`) y contraseña generada por Neon;
  - la auditoría de operaciones no se puede modificar ni borrar.
- **Archivos:** en Render se guardan dentro de la base de datos de Neon, sin acceso público. En Google Cloud van
  a un bucket privado, sin acceso público posible (*public access prevention*).
- **Secretos:**
  - `SECRET_KEY` firma las sesiones.
  - `CREDENTIALS_ENCRYPTION_KEY` cifra las claves de verificación en dos pasos.
  - Ambas se generan al azar en tu PC al desplegar.
  - Solo existen en la configuración del servicio de Google, visible únicamente para tu cuenta de Google.
  - La contraseña inicial se borra de esa configuración apenas se crea el usuario.
- **Permisos por rol.** Solo un administrador puede:
  - aprobar compras y cambios de precio;
  - cargar el catálogo y los clientes;
  - borrar correspondencias;
  - cambiar la configuración.

### Lecturas con IA y archivos
- **La IA no ejecuta nada.** El contenido de facturas y ventas se trata como dato, nunca como instrucción. La IA
  solo transcribe a un esquema fijo; los cálculos los hace el código.
- **Archivos cargados con límites estrictos:**
  - tamaño máximo;
  - tipos permitidos;
  - XML sin entidades externas (contra XXE);
  - ZIP con límite de tamaño descomprimido;
  - imágenes con límite de píxeles.

### Costos
- **Render gratis no tiene cobro:** sin tarjeta, un exceso de uso suspende el servicio hasta el mes siguiente en
  vez de cobrar.
- **En Google Cloud:** máximo una instancia, así que un ataque de tráfico no puede multiplicar el cobro. Hay alerta
  de presupuesto por correo a partir de 0,50 USD.

## Lo que depende de ti

1. **Activa la verificación en dos pasos apenas publiques.** La primera vez que entres, StockPilot te la pide.
   Hazlo de inmediato, antes de compartir la dirección.
2. **Guarda los códigos de recuperación** en papel o en un gestor de contraseñas, nunca en el mismo computador
   sin protección.
3. **Usa una contraseña larga y única** solo para StockPilot. Una frase de 4 o 5 palabras sirve.
4. **Protege tu cuenta de Google y tu cuenta de Neon** con verificación en dos pasos. Quien controle esas cuentas
   controla el servidor y la base de datos.
5. **No compartas la dirección `…run.app` en redes.** Aunque está protegida, es mejor que solo la conozca quien la
   usa.
6. **Revisa de vez en cuando:**
   - **Historial de operaciones**, para ver ingresos e intentos fallidos;
   - **Seguridad de la cuenta**, para ver las sesiones abiertas.

## Si pierdes el celular y los códigos de recuperación

1. Entra a https://console.neon.tech con tu cuenta.
2. Abre tu proyecto, luego **SQL Editor**.
3. Ejecuta, con tu correo:
   ```sql
   UPDATE users SET totp_secret_enc = NULL, totp_pending_enc = NULL, totp_enabled_at = NULL,
                    totp_last_step = NULL, recovery_codes = '[]'
   WHERE lower(email) = lower('tu-correo@ejemplo.com');
   UPDATE user_sessions SET revoked_at = now() WHERE revoked_at IS NULL;
   ```
4. Entra de nuevo a StockPilot: te pedirá configurar la verificación en dos pasos desde cero.

## Si crees que alguien entró

1. En **Seguridad de la cuenta**, cierra las demás sesiones y cambia la contraseña.
2. Genera nuevos códigos de recuperación.
3. Revisa el **Historial de operaciones**, que muestra quién hizo qué y desde qué IP.
4. Si sospechas de las claves del servidor, cambia `SECRET_KEY`. En Render: stockpilot → Environment →
   SECRET_KEY → Generate. En Google Cloud: Cloud Run → stockpilot → Editar → Variables. Esto cierra todas las
   sesiones. En Render, la clave de la verificación en dos pasos se deriva de `SECRET_KEY`, así que cambiarla
   también exige configurar la 2FA de nuevo (ver la sección anterior). En Google Cloud no cambies
   `CREDENTIALS_ENCRYPTION_KEY`, porque eso desactiva la verificación en dos pasos de todos.

## Lo que no cubre el plan gratuito

Un firewall de aplicaciones (Cloud Armor) o restringir el acceso solo a Colombia necesitan un balanceador de carga
de Google, que cuesta unos 18 USD al mes. Con la verificación en dos pasos y el bloqueo de intentos, el riesgo
que cubrirían es bajo para un negocio de este tamaño.
