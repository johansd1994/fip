# Sprint 05 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
ModelPort fit/predict_proba/predict_score_distribution. NumPy/SciPy/sklearn; version local; goal matrix con tail conservado, H/D/A derivado, smoothing y calibración temporal. Persistir predicciones/métricas con registry preliminar.
## Diseño UX / criterio visual
Prediction Center wireframe: H/D/A, expected goals, heatmap marcador, tail, confidence/coverage. Model Lab baseline score table.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Dixon-Coles mala convergencia o sample escaso; conservar naive.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S04, pruebas y cobertura.
