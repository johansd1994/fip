# Sprint 01 — Data Source Integration

Estado: en curso desde 2026-12-22; términos, control de cuota, lector StatsBomb y primeras descargas reales autorizadas por el usuario.
## Objetivo
Demostrar acceso autorizado y cobertura de una cohorte piloto.
## Dependencias
S00. Confirmar Definition of Ready y gates con el usuario.
## Alcance
API-Football y StatsBomb, sin producción masiva. Cuotas, rate limit, manifests, fixtures sintéticos y términos.
## Entregables
Adaptadores, manifest de datos, coverage report, metadata/bronze inicial, fixtures de contrato, permisos.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A01-01 | Permisos, fuente, commit y cohorte documentados | Revisión manual terms + coverage; si no autorizado sólo sintético y estado blocked. |
| A01-02 | Cuotas y errores controlados | Mock 429, timeout, 401, empty, envelope errors, pagination. Ninguna retry fuera de budget. |
| A01-03 | Manifest y raw rastreable sin secretos | Replay hash igual, ledger observa todos intentos; comparar sample real autorizado y schema. |
| A01-04 | Límites de lesiones/live explícitos | Coverage matrix con unknown; informe de latencia observada o no medida. |

## Riesgos y mitigación
Plan gratuito puede no cubrir seasons; no ampliar por cuenta propia.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
