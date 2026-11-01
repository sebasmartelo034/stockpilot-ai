"""Todo intercambio con Siigo pasa por este paquete.

- `files/`: canal en uso. El plan POS Esencial no incluye API, así que StockPilot lee la plantilla
  Excel de productos que exporta Siigo y genera archivos que Siigo acepta importar.
- `api/`: cliente de la API oficial de Siigo, probado pero inactivo. Se activa si la empresa cambia a
  un plan con API (Emprendedor o Premium).
"""
