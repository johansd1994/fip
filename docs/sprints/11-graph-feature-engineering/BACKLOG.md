# Sprint 11 — Backlog
Estado inicial: todas las tareas pendientes. Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T11-01 | Construir catalog graph features, windows y missing flags; join por canonical IDs. | S04,S06,S10 | M | TODO |
| T11-02 | Implementar metrics aggregation e injury centrality sólo as-of disponible. | T11-01 | L | TODO |
| T11-03 | Spike Node2Vec deps y OOV; embeddings train-only con reproducibilidad, si falla documentar. | T11-02 | L | TODO |
| T11-04 | Entrenar ablation matched cohort y comparar validación/test respecto baseline, CI/coverage. | T11-03 | L | TODO |
| T11-05 | Agregar similarity API/UI si compatible; documentar limitaciones, promotion sólo si gate. | T11-04 | M | TODO |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
