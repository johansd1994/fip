# Sprint 10 — Plan de pruebas
Pruebas previstas, no ejecutadas. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A10-01 | Grafo reproducible | Toy A→B=2/B→C=3/A→C=1 densidad .5; idempotencia snapshot/hash. | PENDING |
| A10-02 | Métricas correctas | Prueba directed weights, inverse distance, isolated/empty, seed y missing. | PENDING |
| A10-03 | Escenario transparente | Remove B deja 1/6 volumen y 2 nodes, original intacto; threshold visual no altera métricas base. | PENDING |
| A10-04 | Graph Lab operativo | API/UI historical labels, keyboard/table/unknown coverage; no feed live. | PENDING |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
