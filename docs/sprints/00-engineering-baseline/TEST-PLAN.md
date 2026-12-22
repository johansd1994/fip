# Sprint 00 — Plan de pruebas
Ejecutadas el 2026-12-22; detalle en [REVIEW](REVIEW.md). Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A00-01 | Versiones y locks reproducibles | Instalar clean desde lock; confirmar Python 3.12, Node compatible y sin prereleases. | PASS con excepción |
| A00-02 | Postgres y Alembic 0001 funcionales | compose up, pg_isready, alembic current; probar /ready 200 y 503 con DB detenida (DB de prueba). | PASS |
| A00-03 | Backend y frontend compilan y tests pasan | curl health, prueba unit, npm test/build/typecheck, capturas de UI. | PASS |
| A00-04 | No secretos, ni fuentes habilitadas por defecto | Revisar git status/ignore, config, bind localhost y documentación. | PASS parcial |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
