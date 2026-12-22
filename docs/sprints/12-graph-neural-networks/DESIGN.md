# Sprint 12 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
Dataset fixture con dos grafos de ventanas previas, input features/nodes/edge weight; temporal group split. GCN/GAT encoders, pool team and concat context, classifier softmax; model checkpoints state_dict local + config/hash. TGN/spatiotemporal sólo spike con datos compatibles. Matched ablation same fixtures.
## Diseño UX / criterio visual
Model Lab GNN vs baselines/graph features (calibration/cost/coverage) y Graph Lab explainable diagnostics; no afirmar causal attention.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
CPU/RAM y sample limitado; aprobado detener GNN sin bloquear MVP, documentar resultado.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S06,S11, pruebas y cobertura.
