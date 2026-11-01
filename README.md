# StockPilot AI

Agente supervisado para facturas de compra de un negocio de insumos médicos, hospitalarios y ortopédicos,
conectado con Siigo Nube. El usuario carga la factura, resuelve las dudas y aprueba. Nada llega a Siigo sin
su autorización.

## Estado

| Fase | Contenido | Estado |
|---|---|---|
| 1 | Estructura, backend, frontend, PostgreSQL, documentación | Hecha |
| 2 | Conexión con Siigo: autenticación, productos, proveedores, compras (lectura) | Código y pruebas listos; falta probar con tus credenciales |
| 3 | Carga de documentos, R2, lectura de XML DIAN, PDF e imagen | Pendiente |
| 4 | Coincidencia de productos, mapeos, preguntas | Pendiente |
| 5 | Revisión y aprobación | Pendiente |
| 6 | Registro de compras y actualización de productos y precios en Siigo | Pendiente |
| 7 | Pruebas de integración, seguridad, despliegue | Pendiente |

## Arranque rápido

```bash
cp .env.example .env     # completa los valores indicados en el archivo
docker compose up --build
```

Abre http://localhost:3000, inicia sesión con el administrador inicial, ve a **Conexión con Siigo**, ingresa
el usuario API y el access key, y pulsa **Probar conexión**. La prueba solo hace consultas de lectura.

## Documentación

- [Arquitectura](docs/architecture.md)
- [Integración con Siigo](docs/siigo-integration.md)
- [Base de datos](docs/database.md)
- [Despliegue](docs/deployment.md)
