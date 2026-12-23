# Sprint 04 — Feature Engineering

Estado: aceptado por el usuario el 2026-12-23. Resultado en [REVIEW](REVIEW.md).
## Objetivo
Crear snapshots point-in-time reproducibles para training e inference.
## Dependencias
S02,S03. Confirmar Definition of Ready y gates con el usuario.
## Alcance
Elo, rolling stats, descanso, contexto, lesiones y alineación si as-of disponible; catalog/splits.
## Entregables
Feature builder, schema catalog, dataset manifests, split plan, leakage report.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A04-01 | Zero leakage tests | Fixture futuro canary altera label pero no features previas; lineup futura excluida. |
| A04-02 | Offline/inference parity | Mismo fixture/cutoff y versión produce mismos valores/hash. |
| A04-03 | Schema feature/labels versionados | Validación dtype/null, targets regulación, split fixture disjunto. |
| A04-04 | Datasets suficientes o exploratorios | Reportar n y coverage vs umbral sin inventar métricas. |

## Riesgos y mitigación
Disponibilidad histórica desconocida; excluir feature o etiquetar exploratoria.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
