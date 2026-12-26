# Sprint 07 — Backend API

Estado: en curso desde 2026-12-26; diseño aprobado por el usuario.
## Objetivo
Exponer lecturas y trabajos locales mediante contratos v1 tipados.
## Dependencias
S02,S03,S05,S06. Confirmar Definition of Ready y gates con el usuario.
## Alcance
Endpoints de negocio, paginación, validación, freshness, OpenAPI, job state.
## Entregables
API routers, OpenAPI snapshot, API test report y ejemplos reales/sintéticos etiquetados.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A07-01 | Endpoints conforman OpenAPI | Pruebas valid/404/422/503/pagination/freshness/nullable. |
| A07-02 | Predicciones versionadas | Inputs cutoff/filter correctos, fallback/no model explícitos. |
| A07-03 | Job idempotente y seguro | Mismo key no duplica, tipo no autorizado rechazado; sin URLs/paths arbitrarios. |
| A07-04 | Performance medida y secrets no expuestos | p95 y hardware, CORS/SQL injection test, response redaction. |

## Riesgos y mitigación
SQL de agregación pesada; índices/materialización justificados.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
