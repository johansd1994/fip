# Sprint 09 — Real-Time Analytics

Estado: en curso desde el 2026-12-27; [diseño](DESIGN.md) aprobado por el usuario.
## Objetivo
Actualización best-effort de fixtures vivos y predicción condicionada al estado.
## Dependencias
S01,S07,S08. Confirmar Definition of Ready y gates con el usuario.
## Alcance
Worker en vivo único con planificador propio ([ADR 012](../../adr/012-live-worker.md)), cuota/watchlist, polling agregado, revisions/VAR, live model baseline, WS.
## Entregables
Worker, live APIs/UI, replay test, runbook y latencia/coverage report.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A09-01 | No llamadas fuera de cuota ni jobs duplicados | Simular dos workers, timeout, 429 y budget exhausted; detener sin perder cursor. |
| A09-02 | Recalculo condicionado coherente | Replay gol/VAR/expulsión; timestamps, revision y final 90 válida, no future. |
| A09-03 | WS y fallback | Simular gap, reconnect, stale, DB/provider down; REST refetch. |
| A09-04 | Runbook y latencia medidas | p95, timestamps observados, prueba restore local; latencia lesiones desconocida si no observada. |

## Riesgos y mitigación
Plan free restringido; aumentar intervalo/reducir scope. No contratar pago sin autorización.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
