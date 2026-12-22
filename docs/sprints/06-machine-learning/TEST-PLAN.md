# Sprint 06 — Plan de pruebas
Pruebas previstas, no ejecutadas. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A06-01 | Comparación justa con baseline | Mismo fixture/split, no ajuste test, tabla con métricas/CI. | PENDING |
| A06-02 | Registry auditable | Candidate/champion/retired, sólo un champion por contexto, rollback probado. | PENDING |
| A06-03 | Artefactos reproducibles | MLflow run/hash/manifest y prediction parity, no unsafe load. | PENDING |
| A06-04 | Model promotion justificada o rechazada | Gate definido antes de test, razón documentada; no requiere mejora artificial. | PENDING |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
