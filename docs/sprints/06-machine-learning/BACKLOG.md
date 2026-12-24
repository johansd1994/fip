# Sprint 06 — Backlog
Entrega 1 (boosting y ablación) implementada y evaluada con 2023/24. Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T06-01 | Instalar deps ML compatibles, configurar MLflow local y persistencia metadata. | S04,S05 | M | EN CURSO: grupo `ml` suficiente, sin cambios en `uv.lock`; MLflow y metadata en la entrega 2 |
| T06-02 | Entrenar XGBoost y LightGBM same splits, presupuestar tuning en validación. | T06-01 | L | IN REVIEW: evaluado con 2023/24, se mantiene M1 |
| T06-03 | Calibrar y evaluar final test sellado; bootstrap CI, segmentos/coverage. | T06-02 | L | TODO |
| T06-04 | Implementar registry, promotion/rollback y verificaciones hash/schema; fallback. | T06-03 | L | TODO |
| T06-05 | Documentar ablation y model cards, reproducir run, medir RAM/CPU. | T06-04 | M | TODO |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
