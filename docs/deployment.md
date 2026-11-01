# Despliegue

## Desarrollo local (Windows, macOS o Linux)

Requisitos: Docker Desktop.

```bash
cp .env.example .env          # en Windows: copy .env.example .env
# Completa SECRET_KEY, CREDENTIALS_ENCRYPTION_KEY, POSTGRES_PASSWORD y el administrador inicial
docker compose up --build
```

- Interfaz: http://localhost:3000
- API y documentación interactiva: http://localhost:8000/docs
- Pruebas del backend: `docker compose exec backend pytest`
- Verificar migraciones: `docker compose exec backend alembic check`

## Producción (fase 7)

- **Backend:** VPS con Docker, detrás de Caddy o Nginx con HTTPS (Let's Encrypt). `ENVIRONMENT=production`
  activa cookies `Secure`, HSTS y desactiva `/docs`.
- **Frontend:** Cloudflare Pages con `STATIC_EXPORT=1 npm run build` y
  `NEXT_PUBLIC_API_URL=https://api.tudominio.com`. El frontend y la API deben compartir dominio raíz
  (app.tudominio.com y api.tudominio.com) para que la cookie `SameSite=Lax` funcione.
- **PostgreSQL:** servicio administrado, o el mismo VPS con volumen cifrado.
- **Copias de seguridad:** `pg_dump` diario, cifrado, enviado a R2 con retención de 30 días. Restauración probada.
- **Secretos:** solo en variables de entorno del servidor. `CREDENTIALS_ENCRYPTION_KEY` se guarda también en un
  gestor de contraseñas: sin ella no se pueden descifrar las credenciales de Siigo.
