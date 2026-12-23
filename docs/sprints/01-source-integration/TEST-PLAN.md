# Sprint 01 — Plan de pruebas
Estado parcial al 2026-12-22; detalle en [REVIEW](REVIEW.md). Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A01-01 | Permisos, fuente, commit y cohorte documentados | Revisión manual terms + coverage; si no autorizado sólo sintético y estado blocked. | PARCIAL |
| A01-02 | Cuotas y errores controlados | Mock 429, timeout, 401, empty, envelope errors, pagination. Ninguna retry fuera de budget. | PASS sintético |
| A01-03 | Manifest y raw rastreable sin secretos | Replay hash igual, ledger observa todos intentos; comparar sample real autorizado y schema. | PARCIAL: StatsBomb validado con muestra real; raw de API-Football con SHA-256 y run en PostgreSQL de pruebas |
| A01-04 | Límites de lesiones/live explícitos | Coverage matrix con unknown; informe de latencia observada o no medida. | PARCIAL |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
