# Sprint 07 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
FastAPI routers por feature, DTOs Pydantic, ports/query services, read-only queries parametrizadas, exception handlers. POST jobs allowlist + idempotency en metadata; worker CLI, no training en request. GET models/predictions/coverage/runs; CORS/origin y status codes. No provider calls desde requests.
## Diseño UX / criterio visual
Contrato frontend: estados loading/empty/error/stale, sample DTOs. Swagger + mock API contract para S08.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
SQL de agregación pesada; índices/materialización justificados.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de S02,S03,S05,S06, pruebas y cobertura.
