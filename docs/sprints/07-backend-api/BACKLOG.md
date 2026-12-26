# Sprint 07 — Backlog
Entregas 1 (base común, ligas, partidos y equipos), 2 (predicciones y modelos), 3 (detalle, jugadores y datos) y 4 (trabajos y cierre) implementadas. Aceptado por el usuario el 2026-12-26. Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T07-01 | Definir OpenAPI y DTOs, validar de acuerdo contrato y ejemplos. | S02,S03,S05,S06 | M | Implementada, aceptada |
| T07-02 | Implementar fixtures/teams/players/metrics/injuries y paginación estable. | T07-01 | L | Implementada (entregas 1 y 3), aceptada |
| T07-03 | Implementar predictions/models/runs/coverage/quota, freshness/unknown y fallback model. | T07-02 | L | Implementada (entregas 2 y 3), aceptada |
| T07-04 | Implementar POST jobs opt-in y job lookup, error mapper y protección local. | T07-03 | L | Implementada (entrega 4), aceptada |
| T07-05 | Contract/integration tests, benchmark queries/EXPLAIN y actualizar docs/API. | T07-04 | M | Implementada, aceptada |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
