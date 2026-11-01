# Despliegue

## Local (Windows con Docker Desktop)

```powershell
cd C:\Users\<tu-usuario>\Documents\stockpilot-ai
copy .env.example .env      # luego edítalo con el Bloc de notas
docker compose up --build
```

- Aplicación: http://localhost:3000
- API (documentación interactiva): http://localhost:8000/docs
- Pruebas: `docker compose exec backend pytest -v` (incluye la prueba de punta a punta con PostgreSQL)
- Migraciones al día: `docker compose exec backend alembic check`

Los archivos (facturas y Excel generados) quedan en el volumen Docker `files`; la base de datos en `pgdata`.

## Copias de seguridad (obligatorio en uso real)

```powershell
docker compose exec -T db pg_dump -U stockpilot -Fc stockpilot > respaldo-stockpilot.dump
```

Guarda también una copia del volumen de archivos. Para restaurar:
`docker compose exec -T db pg_restore -U stockpilot -d stockpilot --clean < respaldo-stockpilot.dump`.

## Producción

- **Backend:** VPS con Docker detrás de Caddy o Nginx con HTTPS (Let's Encrypt). Con `ENVIRONMENT=production` se
  activan las cookies `Secure` y HSTS, y se desactiva `/docs`. Usa `STORAGE_BACKEND=r2`.
- **Frontend:** Cloudflare Pages con `STATIC_EXPORT=1 npm run build` y `NEXT_PUBLIC_API_URL=https://api.tudominio.com`.
  El frontend y la API deben compartir dominio raíz (app.tudominio.com y api.tudominio.com).
- **PostgreSQL:** servicio administrado o el mismo VPS con volumen cifrado y `pg_dump` diario hacia R2.
- **Secretos:** solo en variables de entorno del servidor.
