# Sprint 02 — Data Engineering

Estado: listo para aceptación del usuario; iniciado el 2026-12-22. Resultado en [REVIEW](REVIEW.md).
## Objetivo
Construir almacenamiento medallion, integración canónica y calidad.
## Dependencias
S01. Confirmar Definition of Ready y gates con el usuario.
## Alcance
Bronze/Silver/Gold skeleton, graph/ml metadata, DQ, IDs, revisions, SQL migrations.
## Entregables
DDL/migrations, ORM, pipelines, DQ report, data dictionary físico y muestra autorizada.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A02-01 | Esquemas y FKs consistentes | Upgrade en DB prueba y consultas FK/uniques, downgrade seguro o estrategia explícita. |
| A02-02 | Replay idempotente sin pérdida de historia | Procesar fixtures dos veces: canonical counts estables, observaciones registradas; VAR correction nueva revisión. |
| A02-03 | Mappings ambiguos bloqueados | Colisiones same name y source ids distintos no se fusionan; audit mapping. |
| A02-04 | DQ y cuarentena verificables | Inyectar payload inválido, nulos, tipos erróneos y comprobar no publicación silver. |

## Riesgos y mitigación
Datos incompatibles entre fuentes, no igualar códigos xG o IDs; ajustar coverage.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
