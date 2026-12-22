# Sprint 04 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
FeatureBuilder recibe fixture_id, cutoff, feature_version, phase; repositories as_of. Gold.match_features + team_ratings; hash y schema JSON. Labels separados. Walk-forward split por fixture. Fit imputación en train. Orden de availability antes de partido; versiones futuras rechazadas.
## Diseño UX / criterio visual
Ficha técnica de Prediction Center: features visibles, coverage/fallback y fecha cutoff. Model Lab dataset preview con n y split.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Disponibilidad histórica desconocida; excluir feature o etiquetar exploratoria.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S02,S03, pruebas y cobertura.
