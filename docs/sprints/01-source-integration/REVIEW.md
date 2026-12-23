# Sprint 01 — Review
Estado: ACEPTADO por el usuario. Fecha: 2026-12-22.
| Criterio | Evidencia real | Resultado |
|---|---|---|
| A01-01 | [Términos](../../data/05-provider-terms.md): StatsBomb leído; API-Football aportado y confirmado por el usuario. [Cobertura](../../data/06-coverage.md) de calendarios, lesiones y muestra de detalle medida; cohorte en ADR 009; commit StatsBomb fijo | PASS |
| A01-02 | 429, timeout, 401, vacío, errores en envelope y paginación simulados; reintento denegado sin cuota | PASS sintético |
| A01-03 | Manifest StatsBomb con SHA-256, replay idéntico sin red y rechazo de archivos alterados; ledger registra cada intento. Muestra real de StatsBomb validada. API-Football: `bronze.raw_payloads` con SHA-256 y `metadata.ingestion_runs`, aplicado a la base principal con las 21 temporadas reales (6.667 partidos); la segunda importación no duplica. La clave no aparece en el historial de Git | PASS con excepción: lesiones y detalle (23 archivos) siguen como JSON local, sin SHA-256 ni run |
| A01-04 | Límites y desconocidos en [cobertura](../../data/06-coverage.md); lesiones medidas en 2024/25, sin fecha de publicación; latencia en vivo declarada como no medida, según admite el criterio | PASS |
## Implementación y cambios
Control de cuota, cliente API-Football y migración 0002. ADR 010 aceptado. Lector StatsBomb con commit fijo, copia local inmutable y manifest. Comando de ingesta de temporadas y migración 0003. El cliente se usa desde el comando de ingesta; aún no está conectado a la API.
## Pruebas y demo
- Frontend: typecheck, Vitest y build con exit 0.
- Uso real: 51 solicitudes, 49 correctas y 2 rechazadas por plan; máximo 8 en 60 segundos.
- `uv run pytest -q`: 243 passed. `uv run pytest -q -m integration`: 33 passed sobre PostgreSQL 17 en `football_test`.
- Ruff, Black y mypy sin errores. Alembic `0003 (head)`.
- 20 reservas concurrentes con presupuesto 8 conceden exactamente 8. La simulación de cortes no supera 90/24 h ni 8/60 s.
- API real: cabeceras `x-ratelimit-requests-remaining` y `x-ratelimit-remaining` confirmadas. Los rechazos por plan llegan como HTTP 200 con `errors.plan` y sin saldo registrado. Sin comprobar: 429 y cuota diaria agotada reales.
## Documentación y diseño
Términos, ADR 010, DESIGN, BACKLOG, TEST-PLAN y modelo de datos.
## Riesgos, deuda y acciones
- Pendiente del usuario: registro en StatsBomb y revisión de `.env.example`. La cuenta de API-Football se usa sólo en su dashboard, nunca en RapidAPI.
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
- `metadata.coverage` y `bronze.quarantine`, previstas en el diseño, no se crearon. Pasan a S02, junto con la carga de lesiones y detalle en bronze.
- Se medirá en S09 la latencia en vivo y la anticipación de lesiones.
- El workflow de GitHub Actions no se ha ejecutado.
- Una interrupción forzada entre la escritura de un archivo y su manifest deja un huérfano que se debe borrar a mano.
## Aceptación
Aceptado por el usuario el 2026-12-22 con los pendientes anteriores. Inicio de Sprint 02 autorizado.
