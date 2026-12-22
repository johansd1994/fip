# Sprint 00 — Diseño técnico y visual
Estado: especificación inicial; antes de código revisar con estado existente y registrar modificaciones.

## Diseño técnico
Compose PostgreSQL bind localhost, Alembic 0001, health sin DB y readiness con SELECT 1; dependency override para tests. Resolver lock en Python 3.12/Node 22. Versionar diseño y ADR. Registrar hardware.
Flujo: usuario → Vite proxy → FastAPI → Postgres (ready).
## Diseño UX / criterio visual
Pantalla técnica: estado API, cambio claro/oscuro, sin datos ficticios de negocio. Prototipo offline aparte.
## Integración
- Revisar [arquitectura](../../architecture/01-system.md), [módulos](../../architecture/03-modules.md), [modelo data](../../data/02-data-model.md), [contrato API](../../api/01-contract.md), [UX/UI](../../design/01-ux-ui.md) y ADR relevantes.
- Fuente/versión/cutoff explícitos, errores visibles, no datos inventados. Cambios de esquema con migración, cambios de features con versión y cambios de contrato con pruebas.
- Diseño visual base: [prototipo](../../design/prototype.html). Cuando aplique UI, actualizar pantallas y capturas; si sprint no tiene UI, entregar esquema CLI/reporte y no fingir dashboard listo.

## Riesgos
Docker/WSL o puertos ocupados; red/dependencias inaccesibles. Bloquear si entorno no validado.
## Validación del diseño
Registrar cambios respecto a esta propuesta, diagramas/decisiones y ejemplos de contratos antes de implementar. Revisar dependencias de Ninguna, pruebas y cobertura.
