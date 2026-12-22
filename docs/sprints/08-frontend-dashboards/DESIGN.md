# Sprint 08 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
React feature modules, route/page, TanStack Query caché por query keys/cutoff, ECharts configs con tabla accesible, error boundaries. Use typed API client; Vite proxy. Router, tokens y filtros; tests Vitest/Playwright. Tailwind opcional tras decisión, mantener CSS tokens.
## Diseño UX / criterio visual
Ver prototype.html: dashboard 12-col, fixtures list, probabilities/heatmap; Model Lab comparison; Data Center runs; Teams/Players comparisons. Live/Graph pueden mostrar 'pendiente Sprint 09/10' hasta integración.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Contratos incompletos; levantar issue, no ocultar errors con demo.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S07, pruebas y cobertura.
