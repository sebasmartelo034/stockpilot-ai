# Imagen única para Google Cloud Run: interfaz (export estático de Next.js) + API FastAPI.
# Uso local opcional: docker build -t stockpilot . && docker run -p 8080:8080 --env-file .env stockpilot

FROM node:20-alpine AS frontend
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
ENV STATIC_EXPORT=1 NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STATIC_DIR=/app/static PORT=8080
WORKDIR /app
RUN useradd --create-home --uid 1000 stockpilot
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /web/out /app/static
USER stockpilot
EXPOSE 8080
# Aplica migraciones (idempotente) y arranca. --forwarded-allow-ips: Cloud Run pone el proxy delante.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
