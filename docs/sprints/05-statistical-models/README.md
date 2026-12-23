# Sprint 05 — Statistical Models

Estado: en curso desde 2026-12-23; inicio autorizado por el usuario.
## Objetivo
Establecer baselines probabilísticos explicables y fiables.
## Dependencias
S04. Confirmar Definition of Ready y gates con el usuario.
## Alcance
Frecuencias, Elo, Poisson, Dixon-Coles, Logistic Regression. Goles, 1X2 y marcador.
## Entregables
Baselines, reporte backtest, model cards y predicción derivada.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A05-01 | Probabilidades finitas y coherentes | Sum H/D/A≈1, grid+tail≈1, nonnegative; lambda>=0; test extremo. |
| A05-02 | Validación temporal real | Mismo split y calibration no test; resultados vs naive. |
| A05-03 | Artefacto reproducible y fallback | Repetir fit, seed/meta, cargar hash; cold-start/ausencia feature no inventa. |
| A05-04 | Model card por modelo | Metrics, n, provenance y limitaciones; resultados negativos aceptables. |

## Riesgos y mitigación
Dixon-Coles mala convergencia o sample escaso; conservar naive.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
