# Sprint 08 — Plan de pruebas
Pruebas previstas, no ejecutadas. Usar fixtures sintéticos y test DB separada; ninguna llamada real sin autorización.
| Caso | Tipo de comprobación | Pasos / evidencia | Resultado |
|---|---|---|---|
| A08-01 | Flujos de negocio consumen backend | Filtro calendario→prediction; team/player, model & data, no llamadas externas browser. | PENDING |
| A08-02 | Gráficas y probabilidades verificables | Grid/labels/tail y leyendas/fuente/as_of, tabla coincide payload. | PENDING |
| A08-03 | Responsive y tema funcional | Capturas tamaños/teclado, contrast target y todos estados. | PENDING |
| A08-04 | Build y e2e pasan | Vitest/typecheck/build/Playwright con fixtures, no secrets. | PENDING |
## Checks transversales
- Ruff, Black, pytest (unit), integration cuando aplique y tests API/contratos.
- Si cambia frontend: npm run typecheck, npm test, npm run build y capturas/e2e cuando esté disponible.
- Si cambia DB: backup/restore y migración en DB de prueba; no acceder a datos personales.
- Si cambia ML: run_id, manifest, cutoff, seed, métricas con n, cobertura y CI; sin números fabricados.
- Si cambia grafos: snapshots, directed/edge weights, cutoff, graph coverage y casos toy.
- Registrar comando, fecha/entorno, resultado real y salida/resumen. Si no se puede ejecutar, marcar BLOCKED con motivo.
