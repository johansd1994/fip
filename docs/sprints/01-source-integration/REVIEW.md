# Sprint 01 — Review
Estado: EN CURSO. Evidencia parcial al 2026-12-22.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A01-01 | [Términos](../../data/05-provider-terms.md): StatsBomb leído; API-Football aportado y confirmado por el usuario. Cobertura sin medir | PARCIAL |
| A01-02 | 429, timeout, 401, vacío, errores en envelope y paginación simulados; reintento denegado sin cuota | PASS sintético |
| A01-03 | Manifest StatsBomb con SHA-256, replay idéntico sin red y rechazo de archivos alterados; ledger registra cada intento. Falta muestra real y raw de API-Football | PARCIAL |
| A01-04 | Por registrar | PENDING |
## Implementación y cambios
Control de cuota, cliente API-Football y migración 0002. ADR 010 aceptado. Lector StatsBomb con commit fijo, copia local inmutable y manifest. El cliente aún no está conectado a CLI ni aplicación.
## Pruebas y demo
- `uv run pytest -q`: 161 passed. `uv run pytest -q -m integration`: 15 passed sobre PostgreSQL 17 en `football_test`.
- Ruff, Black y mypy sin errores. Alembic `0002 (head)`.
- 20 reservas concurrentes con presupuesto 8 conceden exactamente 8. La simulación de cortes no supera 90/24 h ni 8/60 s.
- Omitido: API real. Nombres de cabeceras y forma de los errores son supuestos hasta la primera respuesta autorizada.
## Documentación y diseño
Términos, ADR 010, DESIGN, BACKLOG, TEST-PLAN y modelo de datos.
## Riesgos, deuda y acciones
- El usuario debe registrarse en StatsBomb y crear la cuenta de API-Football sólo en su dashboard, nunca en RapidAPI.
- La cuota se cuenta por alias de cuenta: al conectar el cliente debe existir un único alias fijo por clave.
- Revertir la migración 0002 o restaurar una DB antigua borra el historial de consumo: esperar 24 horas antes de reanudar.
- Si falla el guardado del resultado de un 429, el intento cuenta, pero el bloqueo no queda registrado.
- Un saldo informado de 0 bloquea hasta 24 horas aunque el proveedor restablezca antes.
- Las tres observaciones de la revisión del control de cuota están corregidas: saldo por minuto informado, `Retry-After` acotado a 24 horas y cabeceras numéricas desmedidas.
- Los parsers de StatsBomb no se han contrastado con archivos reales; hacerlo en T01-04 antes de ingerir.
- Una interrupción forzada entre la escritura de un archivo y su manifest deja un huérfano que se debe borrar a mano.
## Aceptación
Pendiente de revisión del usuario; no se autoriza el siguiente sprint automáticamente.
