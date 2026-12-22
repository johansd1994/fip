# Sprint 01 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
Puertos ProviderClient y DatasetManifest; adaptador HTTPX timeout, envelope, paging y quota ledger. Crear migración metadata.ingestion_runs/quota/coverage y bronze.raw_payloads/quarantine mínimas (coordinar S02). Runner CLI "ingest discover" propuesto, dry-run default, cuenta real opt-in. StatsBomb reader por commit hash.
Flujo: cliente → reserva cuota → GET → parse → raw autorizado + manifest → coverage.
## Diseño UX / criterio visual
Data Center wireframe: coverage por liga/capability, plan y restante, estado de última ingesta. En este sprint entregar CLI/report; UI final S08.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Plan gratuito puede no cubrir seasons; no ampliar por cuenta propia.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S00, pruebas y cobertura.
