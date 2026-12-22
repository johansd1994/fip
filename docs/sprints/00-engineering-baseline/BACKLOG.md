# Sprint 00 — Backlog
T00-01 a T00-04 ejecutadas; T00-05 aceptada. Evidencia en [REVIEW](REVIEW.md). Cada fila es una unidad revisable; estimación inicial S/M/L a ajustar con hardware y datos.
| ID | Tarea | Depende de | Est. | Estado |
|---|---|---|---|---|
| T00-01 | Revisar template, alcance, ADR y hardware; seleccionar rama y convenciones sin push. | Ninguna | M | DONE |
| T00-02 | Verificar herramientas, resolver versiones estables, crear uv.lock/package-lock.json, registrar versiones. | T00-01 | L | DONE |
| T00-03 | Configurar .env local y Compose; ejecutar migración y comprobar readiness/health. | T00-02 | L | DONE |
| T00-04 | Ejecutar Ruff, Black, pytest, typecheck, Vitest y build; corregir errores; revisar secretos ignorados. | T00-03 | L | DONE |
| T00-05 | Demo de entorno, actualizar docs y recopilar aprobación. | T00-04 | M | DONE |
## Secuencia de trabajo
Una tarea a la vez; rama propuesta feat/sXX-tema, revisar diff y criterios; tests y documentación en el mismo cambio. Si bloqueo de licencia, entorno, cuota o dataset, documentar y pedir decisión antes de continuar. No hacer push automático. Vincular commit/PR local únicamente si existe.
