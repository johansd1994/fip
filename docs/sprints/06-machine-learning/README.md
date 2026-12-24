# Sprint 06 — Machine Learning + MLOps

Estado: en curso desde 2026-12-23; diseño aprobado por el usuario.
## Objetivo
Comparar boosting contra baseline y formalizar registro/promoción.
## Dependencias
S04,S05. Confirmar Definition of Ready y gates con el usuario.
## Alcance
XGBoost, LightGBM, calibration, tracking MLflow local, ablations y registry.
## Entregables
Training/eval, MLflow runs, model registry, model cards y benchmark.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A06-01 | Comparación justa con baseline | Mismo fixture/split, no ajuste test, tabla con métricas/CI. |
| A06-02 | Registry auditable | Candidate/champion/retired, sólo un champion por contexto, rollback probado. |
| A06-03 | Artefactos reproducibles | MLflow run/hash/manifest y prediction parity, no unsafe load. |
| A06-04 | Model promotion justificada o rechazada | Gate definido antes de test, razón documentada; no requiere mejora artificial. |

## Riesgos y mitigación
Overfitting/recursos; usar smaller search o baseline; no prometer mejora.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
