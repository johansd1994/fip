# Sprint 11 — Graph Feature Engineering

Estado: planificado, no aceptado.
## Objetivo
Medir valor predictivo marginal de métricas y embeddings históricos.
## Dependencias
S04,S06,S10. Confirmar Definition of Ready y gates con el usuario.
## Alcance
Graph features as-of, Node2Vec experimental, OOV y comparación ablation.
## Entregables
Graph features/embeddings, ablation report, model cards, similarity si viable.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A11-01 | As-of graph features sin leakage | Añadir future graph no cambia snapshot; joins ambiguous bloqueados. |
| A11-02 | Embeddings reproducibles y fallback OOV | Seed/hashes/shapes; nodos nuevos sin usar test graph. |
| A11-03 | Ablación justa | Misma muestra, splits, features core y budgets; CI y coverage. |
| A11-04 | Resultado y decisión auditados | Model card y comparador; resultado negativo válido; no ocultar experimento bloqueado. |

## Riesgos y mitigación
Poco overlap API/StatsBomb y node2vec dependency; limitar research cohort.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
