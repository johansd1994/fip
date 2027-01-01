# Sprint 09 — Plan de pruebas
Entrega 2 ejecutada; el resto, previsto. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A09-01 | No llamadas fuera de cuota ni jobs duplicados | Simular dos workers, timeout, 429 y budget exhausted; detener sin perder cursor. | PASS con proveedor simulado (2026-12-27); real PENDING |
| A09-02 | Recalculo condicionado coherente | Replay gol/VAR/expulsión; timestamps, revision y final 90 válida, no future. | Estados y recálculo PASS con repetición sintética (2026-12-31, `test_live_predictions.py`); real PENDING |
| A09-03 | WS y fallback | Simular gap, reconnect, stale, DB/provider down; REST refetch. | PENDING |
| A09-04 | Runbook y latencia medidas | p95, timestamps observados, prueba restore local; latencia lesiones desconocida si no observada. | PENDING |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
