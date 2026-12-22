# Sprint 06 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
Train CLI con experiment config; pipelines train-only transforms; MLflow local con artifacts en disco, registry DB ml.model_versions + metrics + champion. Promotion manual transaccional por target/phase; inference carga artefacto verificado y fallback. Plan RF/CatBoost sólo si justificado.
## Diseño UX / criterio visual
Model Lab: tabla comparativa LogLoss/Brier/MAE, calibration curve, cohort/split, runtime, model detail y promoción explícita.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Overfitting/recursos; usar smaller search o baseline; no prometer mejora.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S04,S05, pruebas y cobertura.
