# Sprint 03 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
Notebooks reproducibles + src/analytics queries. Gold team_match_metrics (goles regulación, tiros, xG separado por provider). Denominadores por stat/fixture y minutes. Export charts only authorized derived. Cohort manifest y hash de SQL.
## Diseño UX / criterio visual
Dashboard y Team/Player Analytics: calendario/datos, tendencias/series y comparación. Diseñar filtros y empty states; tablas accesibles.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Sparse/missing data y sesgo por competiciones; no asumir extrapolación.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S02, pruebas y cobertura.
