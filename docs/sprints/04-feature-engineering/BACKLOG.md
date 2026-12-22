# Sprint 04 — Backlog
Estado inicial: todas las tareas pendientes. Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T04-01 | Definir schema machine-readable (dtype, nullable, source, window, expected range, availability). | S02,S03 | M | TODO |
| T04-02 | Implementar features rolling lag, localía, rest días y Elo; labels regulación por separado. | T04-01 | L | TODO |
| T04-03 | Implementar injury/lineup features sólo con timestamp verificado; flags para unknown. | T04-02 | L | TODO |
| T04-04 | Crear temporal dataset builder con manifest/split, train-only transformations y hashes. | T04-03 | L | TODO |
| T04-05 | Testear futuro, mismo fixture, corrections, missing, cold start y parity offline/inference. | T04-04 | M | TODO |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
