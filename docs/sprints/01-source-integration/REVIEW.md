# Sprint 01 — Review
Estado: EN CURSO. Evidencia parcial al 2026-12-22.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A01-01 | [Términos](../../data/05-provider-terms.md): StatsBomb leído; API-Football sin lectura directa (403) | BLOCKED |
| A01-02 | 429, timeout, 401, vacío, errores en envelope y paginación simulados; reintento denegado sin cuota | PASS sintético |
| A01-03 | Por registrar | PENDING |
| A01-04 | Por registrar | PENDING |
## Implementación y cambios
Control de cuota, cliente API-Football y migración 0002. ADR 010 aceptado. El cliente aún no está conectado a CLI ni aplicación.
## Pruebas y demo
- `uv run pytest -q`: 87 passed. `uv run pytest -q -m integration`: 14 passed sobre PostgreSQL 17 en `football_test`.
- Ruff, Black y mypy sin errores. Alembic `0002 (head)`.
- 20 reservas concurrentes con presupuesto 8 conceden exactamente 8. La simulación de cortes no supera 90/24 h ni 8/60 s.
- Omitido: API real. Nombres de cabeceras y forma de los errores son supuestos hasta la primera respuesta autorizada.
## Documentación y diseño
Términos, ADR 010, DESIGN, BACKLOG, TEST-PLAN y modelo de datos.
## Riesgos, deuda y acciones
- El usuario debe confirmar términos de API-Football y registrarse en StatsBomb.
- La cuota se cuenta por alias de cuenta: al conectar el cliente debe existir un único alias fijo por clave.
- Revertir la migración 0002 o restaurar una DB antigua borra el historial de consumo: esperar 24 horas antes de reanudar.
- Si falla el guardado del resultado de un 429, el intento cuenta, pero el bloqueo no queda registrado.
- Un saldo informado de 0 bloquea hasta 24 horas aunque el proveedor restablezca antes.
- Revisión de confiabilidad aprobada. Corregir antes de la primera llamada real: usar el saldo por minuto informado, acotar `Retry-After` con fecha e ignorar cabeceras numéricas desmedidas.
## Aceptación
Pendiente de revisión del usuario; no se autoriza el siguiente sprint automáticamente.
