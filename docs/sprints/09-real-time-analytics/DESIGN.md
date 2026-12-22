# Sprint 09 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
Scheduler aparte con advisory lock/metadata jobs; persist cursor, lease, budget. Pull live agregado según quota; reconcile corrections; materializar state snapshot observed_at, inferencia si cambio relevante. WebSocket sequence invalidation, reconnect/refetch. Si sin histórica granular, usar baseline time-remaining o no modelo. No '15s garantizados'.
## Diseño UX / criterio visual
Live Center: watchlist, score/minute/last obs, timeline, probabilities over time, conexión stale/paused/ quota, fallback. Nunca mostrar passing graph live.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Plan free restringido; aumentar intervalo/reducir scope. No contratar pago sin autorización.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S01,S07,S08, pruebas y cobertura.
