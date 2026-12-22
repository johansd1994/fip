# Sprint 02 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
ORM models/repos y UoW. Crear schema silver/gold/ml/graph y ampliar metadata/bronze según diccionario. Upsert references sin sobrescribir observaciones, unique payload hash + observation lineage; version event corrections. Typed mapping tables o canonical resolver con revisión. Checkpoint post commit.
Flujo: raw → parser/version → DQ → silver → gold, errors → quarantine.
## Diseño UX / criterio visual
Data Center run detail: raw count, validated, quarantined, mapping candidates y timestamps; estado con reporte CLI hasta S08.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Datos incompatibles entre fuentes, no igualar códigos xG o IDs; ajustar coverage.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S01, pruebas y cobertura.
