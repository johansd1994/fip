# Sprint 10 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
StatsBomb eventos y lineups as-of; graph snapshots/nodes/edges en PostgreSQL. NetworkX metrics, undirected projection sólo para Louvain/clustering. Distancia 1/weight. Sensitivity remove-node no causal, no cambios persistentes en original. GET graphs and scenario POST.
## Diseño UX / criterio visual
Graph Lab: pitch, aristas con peso/dirección, selector fixture/temporada, thresholds visual, metrics table, eliminar jugador y comparar volumen/componente. Histórico, sin pase live.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Node/receiver missing, posiciones no disponibles; etiquetar cobertura.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S02,S03,S08, pruebas y cobertura.
