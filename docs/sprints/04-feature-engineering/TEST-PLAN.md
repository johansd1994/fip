# Sprint 04 — Plan de pruebas
Pruebas previstas, no ejecutadas. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A04-01 | Zero leakage tests | Fixture futuro canary altera label pero no features previas; lineup futura excluida. | PENDING |
| A04-02 | Offline/inference parity | Mismo fixture/cutoff y versión produce mismos valores/hash. | PENDING |
| A04-03 | Schema feature/labels versionados | Validación dtype/null, targets regulación, split fixture disjunto. | PENDING |
| A04-04 | Datasets suficientes o exploratorios | Reportar n y coverage vs umbral sin inventar métricas. | PENDING |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
