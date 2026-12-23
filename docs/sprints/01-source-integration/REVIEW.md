# Sprint 01 — Review
Estado: EN CURSO. Evidencia parcial al 2026-12-22.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A01-01 | [Términos](../../data/05-provider-terms.md): StatsBomb leído; API-Football aportado y confirmado por el usuario. [Cobertura](../../data/06-coverage.md) de calendarios medida | PARCIAL |
| A01-02 | 429, timeout, 401, vacío, errores en envelope y paginación simulados; reintento denegado sin cuota | PASS sintético |
| A01-03 | Manifest StatsBomb con SHA-256, replay idéntico sin red y rechazo de archivos alterados; ledger registra cada intento. Muestra real de StatsBomb validada. API-Football: `bronze.raw_payloads` con SHA-256 y `metadata.ingestion_runs`, aplicado a la base principal con las 21 temporadas reales (6.667 partidos); la segunda importación no duplica | PARCIAL |
| A01-04 | Límites y desconocidos en [cobertura](../../data/06-coverage.md); lesiones medidas en 2024/25, sin fecha de publicación; latencia en vivo sin medir | PARCIAL |
## Implementación y cambios
Control de cuota, cliente API-Football y migración 0002. ADR 010 aceptado. Lector StatsBomb con commit fijo, copia local inmutable y manifest. Comando de ingesta de temporadas y migración 0003. El cliente se usa desde el comando de ingesta; aún no está conectado a la API.
## Pruebas y demo
- `uv run pytest -q`: 243 passed. `uv run pytest -q -m integration`: 33 passed sobre PostgreSQL 17 en `football_test`.
- Ruff, Black y mypy sin errores. Alembic `0003 (head)`.
- 20 reservas concurrentes con presupuesto 8 conceden exactamente 8. La simulación de cortes no supera 90/24 h ni 8/60 s.
- API real: cabeceras `x-ratelimit-requests-remaining` y `x-ratelimit-remaining` confirmadas. Los rechazos por plan llegan como HTTP 200 con `errors.plan` y sin saldo registrado. Sin comprobar: 429 y cuota diaria agotada reales.
## Documentación y diseño
Términos, ADR 010, DESIGN, BACKLOG, TEST-PLAN y modelo de datos.
## Riesgos, deuda y acciones
- El usuario debe registrarse en StatsBomb y crear la cuenta de API-Football sólo en su dashboard, nunca en RapidAPI.
- La cuota se cuenta por alias de cuenta: al conectar el cliente debe existir un único alias fijo por clave.
- Revertir la migración 0002 o restaurar una DB antigua borra el historial de consumo: esperar 24 horas antes de reanudar.
- Si falla el guardado del resultado de un 429, el intento cuenta, pero el bloqueo no queda registrado.
- Un saldo informado de 0 bloquea hasta 24 horas aunque el proveedor restablezca antes.
- Las tres observaciones de la revisión del control de cuota están corregidas: saldo por minuto informado, `Retry-After` acotado a 24 horas y cabeceras numéricas desmedidas.
- Los parsers de StatsBomb se validaron con un solo partido real.
- Los calendarios se descargaron con un script temporal; el comando reproducible existe, pero `seasons --execute` no se ha ejecutado contra el proveedor real.
- Una interrupción con Ctrl+C deja el run en estado `running`; lo guardado se conserva y la ejecución siguiente continúa.
- Una temporada rechazada se reintenta en cada ejecución. Si las tres primeras pendientes se rechazan siempre, la ejecución se detiene antes de las siguientes: ajustar `season_allowlist` a lo que cubre el plan.
- Revertir la migración 0003 elimina los datos bronze: respaldar antes.
- Faltan `metadata.coverage` y `bronze.quarantine`, previstas en el diseño.
- Una interrupción forzada entre la escritura de un archivo y su manifest deja un huérfano que se debe borrar a mano.
## Aceptación
Pendiente de revisión del usuario; no se autoriza el siguiente sprint automáticamente.
