# Sprint 07 — Backlog
Entregas 1 (base común, ligas, partidos y equipos) y 2 (predicciones y modelos) implementadas, sin aceptar. Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T07-01 | Definir OpenAPI y DTOs, validar de acuerdo contrato y ejemplos. | S02,S03,S05,S06 | M | PARCIAL: rutas de las entregas 1 y 2 |
| T07-02 | Implementar fixtures/teams/players/metrics/injuries y paginación estable. | T07-01 | L | PARCIAL: fixtures, teams y métricas de equipo; faltan players e injuries |
| T07-03 | Implementar predictions/models/runs/coverage/quota, freshness/unknown y fallback model. | T07-02 | L | PARCIAL: predictions, models, migración 0012 y publicación; faltan runs, coverage y quota |
| T07-04 | Implementar POST jobs opt-in y job lookup, error mapper y protección local. | T07-03 | L | TODO |
| T07-05 | Contract/integration tests, benchmark queries/EXPLAIN y actualizar docs/API. | T07-04 | M | PARCIAL: pruebas, medición y docs de las entregas 1 y 2 |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
