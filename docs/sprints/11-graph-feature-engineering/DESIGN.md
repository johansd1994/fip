# Sprint 11 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
Aggregate trailing windows de snapshots estrictamente previos; features gold + graph.feature table. Node2Vec fit graph train-only, version vector shape y seed; OOV fallback, no transductive leakage. Compatibilidad NumPy/gensim/igraph aislada si necesario. Modelo tabular same cohorts.
## Diseño UX / criterio visual
Graph Lab player similarity con scope/fecha y cobertura; Model Lab ablación base/+metrics/+embeddings, n, CI, costo.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Poco overlap API/StatsBomb y node2vec dependency; limitar research cohort.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S04,S06,S10, pruebas y cobertura.
