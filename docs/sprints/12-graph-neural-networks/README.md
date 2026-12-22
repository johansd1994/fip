# Sprint 12 — Graph Neural Networks

Estado: planificado, no aceptado.
## Objetivo
Evaluar GNN de forma experimental, cerrar plataforma y documentar aprendizaje.
## Dependencias
S06,S11. Confirmar Definition of Ready y gates con el usuario.
## Alcance
PyTorch/PyG CPU, GCN/GAT y GraphSAGE opcional; temporal GNN sólo viabilidad, final benchmark/hardening.
## Entregables
Experimental GNN, final ablation report, model cards, dossier final y release candidate si pasa.
## Criterios de aceptación
| ID | Criterio | Evidencia esperada |
|---|---|---|
| A12-01 | Entorno experimental y dataset válidos | CPU smoke, graph batching shape, test future/fixture split; blocked si deps no resuelven. |
| A12-02 | Comparación justa y reproducible | Same cohort/split, seed/versions, CI, runtime and memory; GNN no obligado a ganar. |
| A12-03 | Modelo utilizable o rechazo documentado | Checkpoint hash and parity, promotion/fallback si adecuado; sin predicción inventada. |
| A12-04 | Cierre integral | E2E, docs/RF, licencias, backup/restore, reporte final y decisión siguiente fase. |

## Riesgos y mitigación
CPU/RAM y sample limitado; aprobado detener GNN sin bloquear MVP, documentar resultado.
## Documentación obligatoria
Actualizar [diseño](DESIGN.md), [backlog](BACKLOG.md), [plan de pruebas](TEST-PLAN.md), [review](REVIEW.md), [estado](../../03-project-status.md), [trazabilidad](../../quality/traceability.md), changelog, ADR, contratos y diccionario si cambian.
## Gate de salida
Todos los criterios evaluados y evidencia registrada. No iniciar siguiente sprint sin aceptación del usuario.
