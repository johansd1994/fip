# Sprint 03 — Exploratory Data Analysis

Estado: aceptado por el usuario el 2026-12-23. Resultado en [REVIEW](REVIEW.md) y [reporte](../../../reports/s03-eda/report.md).
## Objetivo
Comprender calidad y distribución antes de definir features.
## Dependencias
S02. Confirmar Definition of Ready y gates con el usuario.
## Alcance
EDA por league/season, goals, sample size, xG disponibilidad, localía, rendimiento y reporte.
## Entregables
Notebook EDA, reporte de calidad/cohorte, gold marts iniciales, bocetos de KPIs.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A03-01 | EDA reproducible con manifest/SQL | Reejecución same hashes y outputs dentro tolerancia. |
| A03-02 | KPIs con unidades y denominadores | Manual fixture toy: per90, goals y sample; null no 0; ET excluido. |
| A03-03 | Cohorte/split propuesto antes de entrenar | Cronología, cobertura y n documentados; no target leakage. |
| A03-04 | Reporte con provenance | Visuales y tablas, fecha, fuente, permisos y limitaciones. |

## Riesgos y mitigación
Sparse/missing data y sesgo por competiciones; no asumir extrapolación.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
