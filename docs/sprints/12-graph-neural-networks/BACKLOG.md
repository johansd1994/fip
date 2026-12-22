# Sprint 12 — Backlog
Estado inicial: todas las tareas pendientes. Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T12-01 | Spike CPU PyTorch/PyG versiones y wheel compatible; medir memoria, fijar env opcional. | S06,S11 | M | TODO |
| T12-02 | Implementar dataset graph temporal y pruebas batch/node/edge/cutoff/OOV. | T12-01 | L | TODO |
| T12-03 | Entrenar GCN/GAT bajo presupuesto, calibrar y evaluar; GraphSAGE/TGN sólo si datos y recursos. | T12-02 | L | TODO |
| T12-04 | Comparar final ablation, CI/cost; promotion gate, hash/fallback rollback. | T12-03 | L | TODO |
| T12-05 | Hardening final: revisión seguridad/data terms, full tests, benchmark, documentación y reporte final reproducible. | T12-04 | M | TODO |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
