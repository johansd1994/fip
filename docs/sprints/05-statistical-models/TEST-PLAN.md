# Sprint 05 — Plan de pruebas
Pruebas previstas, no ejecutadas. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A05-01 | Probabilidades finitas y coherentes | Sum H/D/A≈1, grid+tail≈1, nonnegative; lambda>=0; test extremo. | PENDING |
| A05-02 | Validación temporal real | Mismo split y calibration no test; resultados vs naive. | PENDING |
| A05-03 | Artefacto reproducible y fallback | Repetir fit, seed/meta, cargar hash; cold-start/ausencia feature no inventa. | PENDING |
| A05-04 | Model card por modelo | Metrics, n, provenance y limitaciones; resultados negativos aceptables. | PENDING |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
