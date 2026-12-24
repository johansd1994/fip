# Sprint 05 — Backlog
Estado al 2026-12-23: implementado y evaluado con datos reales de 2022/23 y 2023/24; pendiente de aceptación. Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T05-01 | Implementar frecuencia por liga y Elo baseline, parámetros y cold start. | S04 | M | IN REVIEW |
| T05-02 | Implementar Poisson ataque/defensa y Dixon-Coles ajuste low-score con restricciones. | T05-01 | L | IN REVIEW |
| T05-03 | Implementar Logistic Regression multiclase y calibración anterior a test. | T05-02 | L | IN REVIEW |
| T05-04 | Evaluar walk-forward n, LogLoss/Brier y goals MAE/RMSE, matrix tail; seleccionar baseline documentado. | T05-03 | L | IN REVIEW |
| T05-05 | Persistir model cards, artefactos con hashes y predicciones sample; revisar reproducibilidad. | T05-04 | M | IN REVIEW |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
