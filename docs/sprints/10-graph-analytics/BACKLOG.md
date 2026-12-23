# Sprint 10 — Backlog
Estado inicial: todas las tareas pendientes. Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T10-00 | Mapping de equipos y jugadores entre API-Football y StatsBomb: reglas candidatas, revisión manual y versionado; no match automático incierto. Trasladada de T02-03. | S02 | L | TODO |
| T10-01 | Implementar GrafoBuilder y persistencia graph snapshot/as_of/source/hash; test directed edges. | S02,S03,S08 | M | TODO |
| T10-02 | Calcular degree/strength/PageRank/betweenness/density/clustering/Louvain con definiciones versionadas. | T10-01 | L | TODO |
| T10-03 | Implementar robustness sensitivity y comparaciones sin inferencia causal. | T10-02 | L | TODO |
| T10-04 | Exponer API graph, integrar ECharts/visual pitch y tabla alternativa. | T10-03 | L | TODO |
| T10-05 | Validar toy graph, sample histórico autorizado y publish attribution; documentar algoritmo y cobertura. | T10-04 | M | TODO |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
