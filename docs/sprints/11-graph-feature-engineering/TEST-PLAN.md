# Sprint 11 — Plan de pruebas
Pruebas previstas, no ejecutadas. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A11-01 | As-of graph features sin leakage | Añadir future graph no cambia snapshot; joins ambiguous bloqueados. | PENDING |
| A11-02 | Embeddings reproducibles y fallback OOV | Seed/hashes/shapes; nodos nuevos sin usar test graph. | PENDING |
| A11-03 | Ablación justa | Misma muestra, splits, features core y budgets; CI y coverage. | PENDING |
| A11-04 | Resultado y decisión auditados | Model card y comparador; resultado negativo válido; no ocultar experimento bloqueado. | PENDING |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
