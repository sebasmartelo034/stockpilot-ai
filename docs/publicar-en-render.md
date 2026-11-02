# Publicar StockPilot gratis en Render (sin tarjeta)

| Pieza | Servicio | Costo |
|---|---|---|
| Aplicación (API + interfaz) | Render, plan Free, región Virginia | 0 USD; no pide tarjeta |
| Base de datos y archivos | Neon (PostgreSQL), AWS US East 1 | 0 USD (0,5 GB) |
| Lectura de PDF y fotos | API de Anthropic (opcional) | Centavos de dólar por factura |

**Cómo se comporta el plan gratuito:**
- Si nadie usa StockPilot por 15 minutos, el servidor se duerme. El siguiente ingreso tarda cerca de 1 minuto en
  despertar; después va normal.
- El plan da 750 horas al mes, suficientes para tener un servicio encendido todo el mes.
- Las facturas, los Excel y los demás archivos se guardan dentro de la base de datos de Neon, porque Render
  gratis no tiene disco permanente.

## Paso 1. Código en GitHub (privado)
StockPilot está en el repositorio **privado** `stockpilot-ai` de tu cuenta de GitHub. No contiene contraseñas ni
claves.

## Paso 2. Crear el servicio en Render
1. Entra a https://render.com y elige **Sign in with GitHub** con tu cuenta.
2. Pulsa **New → Blueprint**.
3. Autoriza a Render a ver el repositorio `stockpilot-ai`. Basta con ese repositorio; no hace falta darle acceso
   a todos.
4. Elige el repositorio. Render lee `render.yaml` y te pide cuatro valores:

   | Variable | Qué poner |
   |---|---|
   | `DATABASE_URL` | La cadena de Neon tal cual (empieza por `postgresql://`) |
   | `BOOTSTRAP_ADMIN_EMAIL` | Tu correo de administrador |
   | `BOOTSTRAP_ADMIN_PASSWORD` | Una contraseña nueva, larga y única, de mínimo 12 caracteres |
   | `ANTHROPIC_API_KEY` | Opcional. Puedes dejarla vacía y agregarla después |

5. Pulsa **Apply / Deploy Blueprint**. La primera construcción tarda de 5 a 10 minutos.
6. Arriba aparece la dirección, del tipo `https://stockpilot-xxxx.onrender.com`. Guárdala en favoritos.

## Paso 3. Primer ingreso (hazlo de inmediato)
1. Abre la dirección y entra con el correo y la contraseña del paso 2.
2. StockPilot te pide activar la **verificación en dos pasos**:
   - Instala Google Authenticator o Microsoft Authenticator.
   - En la app elige "Ingresar una clave de configuración" y escribe la clave que muestra StockPilot.
   - Escribe en StockPilot el código de 6 dígitos que aparece en la app.
3. Guarda los 10 códigos de recuperación fuera del computador.
4. En Render: **stockpilot → Environment**. Borra `BOOTSTRAP_ADMIN_PASSWORD` y pulsa **Save changes**. Tu usuario
   ya existe; esa variable solo se usaba para crearlo.
5. En StockPilot carga el catálogo de Siigo (**Compras → Productos**) y revisa la configuración. La base de datos
   de internet empieza vacía; lo que tienes en el PC no se copia.

## Después
- **Actualizar:** cada vez que se suba una versión nueva al repositorio, Render la publica sola.
- **Agregar la clave de IA:** en Render, **stockpilot → Environment → ANTHROPIC_API_KEY → Save changes**.
- **Seguridad:** ver [seguridad.md](seguridad.md). Activa también la verificación en dos pasos en tus cuentas de
  GitHub, Render y Neon: quien controle esas cuentas controla StockPilot.
- **Respaldo:** Neon guarda 6 horas de historial en el plan gratuito. Para una copia propia, usa RESPALDAR en el
  PC o pídeme un script de respaldo de la base de Neon.
